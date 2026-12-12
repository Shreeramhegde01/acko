"""B4 notifications: an outbox, no real messages are sent.

Templates (exact names from 02-rules):
  ACK               -> customer, on any new claim
  DOCS_MISSING      -> customer, lists the missing documents
  APPROVED          -> customer, fast-track amount
  NCB_ADVISORY      -> customer, payout vs NCB at stake
  REMINDER          -> customer, docs still missing (S1)
  AUTO_CLOSED       -> customer, claim auto-closed (S2)
  SLA_BREACH        -> ops lead, review overdue (S3)
  REJECTED          -> customer, ONLY ever written by a human action,
                       never by the triage engine (B4).
"""


def ack(claim):
    return {
        "to": "customer",
        "template": "ACK",
        "message": (f"We've received your claim {claim.get('claim_id')}. "
                    "We're on it and will keep you updated."),
    }


DOC_LABELS = {
    "RC": "registration certificate (RC)",
    "DRIVING_LICENCE": "driving licence",
    "REPAIR_ESTIMATE": "garage's repair estimate",
    "PHOTOS": "photos of the damage",
    "FIR": "police FIR",
    "BOTH_KEYS": "both car keys",
}


def _humanize(codes):
    return ", ".join(DOC_LABELS.get(c, c) for c in codes)


def docs_missing(claim, missing):
    return {
        "to": "customer",
        "template": "DOCS_MISSING",
        "message": (f"To move your claim {claim.get('claim_id')} forward we still "
                    f"need: {_humanize(missing)}. Send them from your claim page — "
                    "we re-check your claim the moment they arrive."),
    }


def approved(claim, amount):
    return {
        "to": "customer",
        "template": "APPROVED",
        "message": (f"Good news: your claim {claim.get('claim_id')} is approved "
                    f"for \u20b9{amount:,}. Cashless repair can start at the garage."),
    }


def ncb_advisory(claim, payout, ncb):
    return {
        "to": "customer",
        "template": "NCB_ADVISORY",
        "message": (f"Heads up: this claim would pay about \u20b9{payout:,}, but "
                    f"claiming costs you your no-claim bonus worth \u20b9{ncb:,} "
                    f"at renewal. Your call \u2014 continue or withdraw."),
    }


def reminder(claim, count, missing=None):
    what = f"the {_humanize(missing)}" if missing else "your documents"
    return {
        "to": "customer",
        "template": "REMINDER",
        "message": (f"Reminder {count}/3 on claim {claim.get('claim_id')}: we're "
                    f"still waiting for {what}. Send them from your claim page "
                    "and we'll pick the claim right back up."),
    }


def auto_closed(claim):
    return {
        "to": "customer",
        "template": "AUTO_CLOSED",
        "message": (f"We haven't received the documents for claim "
                    f"{claim.get('claim_id')}, so we've closed it. Reply or "
                    "re-open anytime with the documents."),
    }


def sla_breach(claim, hours):
    return {
        "to": "ops_lead",
        "template": "SLA_BREACH",
        "message": (f"SLA breach: {claim.get('claim_id')} has been in "
                    f"{claim.get('status')} for {hours} hours."),
    }


def rejected(claim, note=""):
    """Only called from a human ops action, never from the engine."""
    return {
        "to": "customer",
        "template": "REJECTED",
        "message": (f"Your claim {claim.get('claim_id')} was rejected. "
                    f"{note}").strip(),
    }


def for_triage(claim, triage_result):
    """Map a triage result to outbox rows. The order matches the
    notification names the API contract returns (ACK first)."""
    rows = []
    for name in triage_result["notifications"]:
        if name == "ACK":
            rows.append(ack(claim))
        elif name == "DOCS_MISSING":
            rows.append(docs_missing(claim, triage_result["missing_documents"]))
        elif name == "APPROVED":
            rows.append(approved(claim, triage_result["estimated_payable_inr"]))
        elif name == "NCB_ADVISORY":
            rows.append(ncb_advisory(claim, triage_result["estimated_payable_inr"],
                                    triage_result["ncb_at_stake_inr"]))
    return rows
