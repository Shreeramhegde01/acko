"""B1 required documents and B2 flags, computed on every new claim."""
from .payout import approved_claims_this_year, compute_payout, is_theft
from .policy_math import parse_date

# B1: documents required by claim type
REQUIRED_DOCUMENTS = {
    "accident": ["RC", "DRIVING_LICENCE", "REPAIR_ESTIMATE", "PHOTOS"],
    "theft": ["RC", "DRIVING_LICENCE", "FIR", "BOTH_KEYS"],
    "flood": ["RC", "PHOTOS", "REPAIR_ESTIMATE"],
    "glass": ["RC", "PHOTOS", "REPAIR_ESTIMATE"],
}

# B2 thresholds
EARLY_CLAIM_DAYS = 15        # incident less than 15 days after policy start
LATE_INTIMATION_DAYS = 7    # reported more than 7 days after incident
DUPLICATE_WINDOW_DAYS = 3   # assumption: "within 3 days" is inclusive (<= 3)
TOTAL_LOSS_RATIO = 0.75     # gross estimate more than 75% of IDV

# Excluded from the duplicate check (B2)
DUPLICATE_EXCLUDED_STATUSES = {"REJECTED", "AUTO_CLOSED"}


def required_documents(claim_type: str):
    return REQUIRED_DOCUMENTS.get((claim_type or "").strip().lower(), [])


def missing_documents(claim: dict):
    """B1: exactly which required documents have not been submitted."""
    submitted = set(claim.get("documents_submitted") or [])
    return [doc for doc in required_documents(claim.get("claim_type"))
            if doc not in submitted]


def _diff_days(later, earlier):
    return (later - earlier).days


def compute_flags(claim: dict, policy: dict, other_claims) -> dict:
    """All B2 flags. NCB_ADVISORY is NOT here: B2 says it is set by rule R6,
    so the triage layer adds it only when R6 actually fires."""
    flags = []
    reasons = {}

    incident = parse_date(claim.get("incident_date"))
    reported = parse_date(claim.get("reported_at"))

    # EARLY_CLAIM: incident less than 15 days after the policy start date.
    # (An incident before the start date is not "after" it; R1 handles that.)
    start = parse_date((policy or {}).get("start_date"))
    if policy and incident and start:
        gap = _diff_days(incident, start)
        if 0 <= gap < EARLY_CLAIM_DAYS:
            flags.append("EARLY_CLAIM")
            reasons["EARLY_CLAIM"] = f"incident is {gap} day(s) after the policy started"

    # LATE_INTIMATION: the reported_at DATE is more than 7 days after the
    # incident date (dates, not hours).
    if incident and reported and _diff_days(reported, incident) > LATE_INTIMATION_DAYS:
        flags.append("LATE_INTIMATION")
        reasons["LATE_INTIMATION"] = (
            f"reported {_diff_days(reported, incident)} days after the incident"
        )

    # DUPLICATE_SUSPECTED: another claim on the same policy (not REJECTED
    # or AUTO_CLOSED) with an incident date within 3 days. Assumption: <= 3.
    if policy and incident:
        for other in other_claims:
            if other.get("policy_no") != policy.get("policy_no"):
                continue
            if other.get("claim_id") == claim.get("claim_id"):
                continue
            if other.get("status") in DUPLICATE_EXCLUDED_STATUSES:
                continue
            other_incident = parse_date(other.get("incident_date"))
            if other_incident and abs(_diff_days(incident, other_incident)) <= DUPLICATE_WINDOW_DAYS:
                flags.append("DUPLICATE_SUSPECTED")
                reasons["DUPLICATE_SUSPECTED"] = (
                    f"overlaps {other.get('claim_id')} "
                    f"(incident {other.get('incident_date')})"
                )
                break

    payout = compute_payout(claim, policy, other_claims)
    idv = int((policy or {}).get("idv_inr") or 0)

    # TOTAL_LOSS_CANDIDATE: not theft, gross estimate > 75% of IDV.
    if not is_theft(claim) and idv and payout["gross_inr"] > TOTAL_LOSS_RATIO * idv:
        flags.append("TOTAL_LOSS_CANDIDATE")
        reasons["TOTAL_LOSS_CANDIDATE"] = (
            f"gross estimate \u20b9{payout['gross_inr']:,} is more than 75% of IDV \u20b9{idv:,}"
        )

    # HIGH_VALUE: estimated payout more than INR 1,00,000. Computed from the
    # raw estimate (before R1/R2 zero the payout) — assumption, logged.
    if payout["payable_inr"] > 100000:
        flags.append("HIGH_VALUE")
        reasons["HIGH_VALUE"] = f"estimated payout \u20b9{payout['payable_inr']:,} exceeds \u20b91,00,000"

    # ZERO_DEP_EXHAUSTED: policy has the add-on but 2 approved claims
    # already exist this policy year (M-5).
    if policy and policy.get("zero_dep_addon") \
            and approved_claims_this_year(policy, other_claims) >= 2:
        flags.append("ZERO_DEP_EXHAUSTED")
        reasons["ZERO_DEP_EXHAUSTED"] = "2 approved claims already this policy year"

    return {"flags": flags, "reasons": reasons, "payout": payout}
