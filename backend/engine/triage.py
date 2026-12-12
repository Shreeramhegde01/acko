"""B3 triage: rules R1-R8, first match wins.

Every status carries a human-readable reason, so ops can always see WHY
the engine decided what it did (e.g. "R7: payout INR 6,750 <= INR 25,000,
network garage -> fast track").
"""
from .flags import compute_flags, missing_documents
from .payout import (
    FAST_TRACK_THRESHOLD,
    HIGH_VALUE_THRESHOLD,
    compute_payout,
    is_theft,
    ncb_at_stake,
    policy_is_active,
)
from .policy_math import parse_date

# M-6 exclusions. Assumption: an exclusion fires on the three declarations
# or a cause that indicates mechanical/electrical breakdown or wear and tear.
_EXCLUSION_CAUSES = {
    "mechanical_breakdown", "electrical_breakdown",
    "wear_and_tear", "wear_tear", "wear_and_tear breakdown",
}


def exclusion_reason(claim: dict):
    """Returns a human-readable exclusion reason, or None if covered."""
    decl = claim.get("declarations") or {}
    if decl.get("driver_had_valid_licence") is False:
        return "driver had no valid licence (M-6)"
    if decl.get("alcohol_involved") is True:
        return "alcohol or drugs involved (M-6)"
    if decl.get("commercial_use") is True:
        return "private car used commercially (M-6)"
    cause = (decl.get("cause") or "").strip().lower()
    if cause in _EXCLUSION_CAUSES or "breakdown" in cause or "wear" in cause:
        return f"cause was \u201c{cause}\u201d: mechanical/electrical breakdown or wear and tear (M-6)"
    return None


def rupee(amount):
    return f"\u20b9{amount:,}".replace(",", ",")


def triage(claim: dict, policy: dict, garage: dict, other_claims,
           skip_ncb: bool = False) -> dict:
    """Triage a claim (newly filed, or re-triaged after documents arrive).

    skip_ncb: once the customer has confirmed they want to claim despite
    the NCB advisory, R6 no longer fires for this claim.

    Returns status, flags, payable, missing documents, notifications
    (template names), the rule that fired and a reason a human can read.
    """
    incident = parse_date(claim.get("incident_date"))
    missing = missing_documents(claim)
    computed = compute_flags(claim, policy, other_claims)
    payout = computed["payout"]
    flags = list(computed["flags"])
    reasons = dict(computed["reasons"])
    payable = payout["payable_inr"]
    notifications = ["ACK"]
    ncb = ncb_at_stake(policy) if policy else 0

    rule = None
    status = None
    reason = None

    # R1: policy not active on the incident date (M-7)
    if not policy_is_active(policy, incident):
        rule, status = "R1", "REJECT_RECOMMENDED"
        flags.append("POLICY_INACTIVE")
        payable = 0
        span = f"{policy['start_date']} to {policy['end_date']}" if policy else "unknown policy"
        reason = f"R1: policy not active on {claim.get('incident_date')} (runs {span}) \u2192 reject recommended"

    # R2: any exclusion applies (M-6)
    elif exclusion_reason(claim):
        rule, status = "R2", "REJECT_RECOMMENDED"
        flags.append("EXCLUSION")
        payable = 0
        reason = f"R2: {exclusion_reason(claim)} \u2192 reject recommended"

    # R3: any required document is missing
    elif missing:
        rule, status = "R3", "DOCS_PENDING"
        notifications.append("DOCS_MISSING")
        reason = f"R3: missing {', '.join(missing)} \u2192 docs pending"

    # R4: theft, total-loss candidate or high value
    elif is_theft(claim) or "TOTAL_LOSS_CANDIDATE" in flags or "HIGH_VALUE" in flags:
        rule, status = "R4", "SENIOR_REVIEW"
        why = []
        if is_theft(claim):
            why.append("theft")
        if "TOTAL_LOSS_CANDIDATE" in flags:
            why.append("total-loss candidate")
        if "HIGH_VALUE" in flags:
            why.append(f"payout {rupee(payable)} > {rupee(HIGH_VALUE_THRESHOLD)}")
        reason = f"R4: {' / '.join(why)} \u2192 senior review"

    # R5: early claim, late intimation or suspected duplicate
    elif any(f in flags for f in ("EARLY_CLAIM", "LATE_INTIMATION", "DUPLICATE_SUSPECTED")):
        rule, status = "R5", "MANUAL_REVIEW"
        why = [f"{f}: {reasons[f]}" for f in ("EARLY_CLAIM", "LATE_INTIMATION", "DUPLICATE_SUSPECTED") if f in flags]
        reason = f"R5: {'; '.join(why)} \u2192 manual review"

    # R6: NCB at stake is more than 0 and the payout is less than the NCB
    elif not skip_ncb and ncb > 0 and payable < ncb:
        rule, status = "R6", "CUSTOMER_CONFIRMATION_PENDING"
        flags.append("NCB_ADVISORY")
        notifications.append("NCB_ADVISORY")
        reason = (f"R6: payout {rupee(payable)} < NCB at stake {rupee(ncb)} "
                  f"\u2192 let the customer decide")

    # R7: payout <= INR 25,000 at a network garage
    elif payable <= FAST_TRACK_THRESHOLD and garage and garage.get("network"):
        rule, status = "R7", "FAST_TRACK_APPROVED"
        notifications.append("APPROVED")
        reason = (f"R7: payout {rupee(payable)} \u2264 {rupee(FAST_TRACK_THRESHOLD)}, "
                  f"network garage \u2192 fast track")

    # R8: anything else
    else:
        rule, status = "R8", "MANUAL_REVIEW"
        not_network = "" if (garage and garage.get("network")) else " (non-network garage)" \
            if garage else ""
        reason = f"R8: no other rule matched{not_network} \u2192 manual review"

    return {
        "status": status,
        "rule": rule,
        "reason": reason,
        "flags": flags,
        "estimated_payable_inr": payable,
        "missing_documents": missing,
        "notifications": notifications,           # template names, ACK first
        "payout": payout,                          # full breakdown
        "ncb_at_stake_inr": ncb,
        "flag_reasons": reasons,
    }
