"""B5 SLA job: reminders, auto-close and SLA breach alerts.

Runs on a schedule (backend background thread) and on demand via
POST /api/admin/run-sla with a given "now".

  S1  DOCS_PENDING, fewer than 3 reminders sent, and at least 72h since
      the last reminder (or since status_updated_at if none was sent)
      -> send REMINDER, increase reminders_sent
  S2  DOCS_PENDING, 3 reminders already sent, and at least 15 days since
      status_updated_at -> AUTO_CLOSED
  S3  MANUAL_REVIEW or SENIOR_REVIEW, and more than 48h since
      status_updated_at -> SLA_BREACH to the ops lead
"""
from datetime import datetime

from . import flags
from . import notifications
from .policy_math import parse_ts

REMINDER_INTERVAL_HOURS = 72
AUTO_CLOSE_DAYS = 15
REVIEW_BREACH_HOURS = 48
MAX_REMINDERS = 3


def _hours_between(later: datetime, earlier: datetime) -> float:
    return (later - earlier).total_seconds() / 3600.0


def _days_between(later: datetime, earlier: datetime) -> float:
    return (later - earlier).total_seconds() / 86400.0


def evaluate_claim(claim: dict, now: datetime) -> dict:
    """Evaluate one claim against S1-S3. Returns an action dict or None."""
    status = claim.get("status")
    updated = parse_ts(claim.get("status_updated_at"))

    if status == "DOCS_PENDING":
        reminders = int(claim.get("reminders_sent") or 0)
        since = parse_ts(claim.get("last_reminder_at")) or updated
        if since is None:
            return None

        if reminders < MAX_REMINDERS and _hours_between(now, since) >= REMINDER_INTERVAL_HOURS:
            return {"action": "REMINDER_SENT", "rule": "S1"}

        if reminders >= MAX_REMINDERS and updated is not None \
                and _days_between(now, updated) >= AUTO_CLOSE_DAYS:
            return {"action": "AUTO_CLOSED", "rule": "S2"}

    elif status in ("MANUAL_REVIEW", "SENIOR_REVIEW"):
        if updated is not None and _hours_between(now, updated) > REVIEW_BREACH_HOURS:
            return {"action": "SLA_BREACH", "rule": "S3"}

    return None


def collect_updates(claim: dict, result: dict, now: datetime):
    """State changes + outbox row for one SLA action."""
    action = result["action"]
    if action == "REMINDER_SENT":
        count = int(claim.get("reminders_sent") or 0) + 1
        return {
            "updates": {"reminders_sent": count, "last_reminder_at": now.isoformat()},
            "outbox": notifications.reminder(
                claim, count, missing=flags.missing_documents(claim)),
        }
    if action == "AUTO_CLOSED":
        return {
            "updates": {"status": "AUTO_CLOSED", "status_updated_at": now.isoformat()},
            "outbox": notifications.auto_closed(claim),
        }
    if action == "SLA_BREACH":
        hours = int(_hours_between(now, parse_ts(claim.get("status_updated_at"))))
        return {"updates": {}, "outbox": notifications.sla_breach(claim, hours)}
    return {"updates": {}, "outbox": None}


def run_sla(claims, now) -> list:
    """Evaluate every claim in claim_id order. `claims` is a list of claim
    dicts (from the DB); returns [{claim_id, action, updates, outbox}].
    SLA_BREACH re-fires on every run while the condition holds (it is an
    alert) — assumption, logged."""
    if isinstance(now, str):
        now = parse_ts(now)
    actions = []
    for claim in sorted(claims, key=lambda c: c.get("claim_id") or ""):
        result = evaluate_claim(claim, now)
        if not result:
            continue
        extra = collect_updates(claim, result, now)
        actions.append({
            "claim_id": claim.get("claim_id"),
            "action": result["action"],
            "rule": result["rule"],
            **extra,
        })
    return actions
