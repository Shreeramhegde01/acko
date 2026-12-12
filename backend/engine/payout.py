"""Payout estimate — Part A: M-2 IDV, M-3 deductible, M-4 depreciation,
M-5 zero-dep add-on, and the "Payout estimate" paragraph.

The payout estimate: add up each line after depreciation, subtract the
 compulsory deductible, keep the result between INR 0 and the IDV,
 round to the nearest rupee. For theft the payout is IDV - deductible.
"""
from .policy_math import (
    COMPULSORY_DEDUCTIBLE,
    full_months_between,
    parse_date,
    part_dep_rate,
)

# Statuses that count as "approved" for the zero-dep limit (M-5).
APPROVED_STATUSES = {"FAST_TRACK_APPROVED", "APPROVED", "SETTLED"}

FAST_TRACK_THRESHOLD = 25000  # R7 fast-track ceiling (B3)
HIGH_VALUE_THRESHOLD = 100000  # B2 HIGH_VALUE flag


def is_theft(claim: dict) -> bool:
    return (claim.get("claim_type") or "").strip().lower() == "theft"


def policy_is_active(policy: dict, incident_date) -> bool:
    """M-7: the incident date must fall between start and end, inclusive."""
    if not policy:
        return False
    start = parse_date(policy.get("start_date"))
    end = parse_date(policy.get("end_date"))
    if incident_date is None or start is None or end is None:
        return False
    return start <= incident_date <= end


def approved_claims_this_year(policy: dict, other_claims) -> int:
    """M-5: claims on this policy with an approved status whose incident
    date falls inside the current policy year."""
    start = parse_date(policy.get("start_date"))
    end = parse_date(policy.get("end_date"))
    count = 0
    for other in other_claims:
        if other.get("policy_no") != policy.get("policy_no"):
            continue
        if other.get("status") not in APPROVED_STATUSES:
            continue
        inc = parse_date(other.get("incident_date"))
        if inc is not None and start is not None and end is not None and start <= inc <= end:
            count += 1
    return count


def zero_dep_active(policy: dict, other_claims) -> bool:
    """M-5: zero-dep applies only when the add-on exists AND fewer than
    2 approved claims exist this policy year."""
    if not policy or not policy.get("zero_dep_addon"):
        return False
    return approved_claims_this_year(policy, other_claims) < 2


def ncb_at_stake(policy: dict) -> int:
    """M-9: ncb_percent x base_od_premium, rounded to the nearest rupee."""
    if not policy:
        return 0
    percent = float(policy.get("ncb_percent") or 0)
    premium = float(policy.get("base_od_premium_inr") or 0)
    return round(percent / 100.0 * premium)


def compute_payout(claim: dict, policy: dict, other_claims) -> dict:
    """Full payout breakdown. Also used for flag computation (B2), so it
    never zeroes the payout for R1/R2 — that is the triage layer's job."""
    idv = int(policy.get("idv_inr") or 0) if policy else 0

    if is_theft(claim):
        # M-2: for theft or total loss the payout is the IDV minus the
        # deductible; estimate lines are ignored.
        payable = max(0, idv - COMPULSORY_DEDUCTIBLE)
        return {
            "theft": True,
            "idv_inr": idv,
            "deductible_inr": COMPULSORY_DEDUCTIBLE,
            "gross_inr": 0,
            "subtotal_inr": idv,
            "payable_inr": payable,
            "lines": [],
            "zero_dep_applied": False,
        }

    reg = parse_date((policy or {}).get("vehicle", {}).get("first_registration_date")) \
        if policy else None
    incident = parse_date(claim.get("incident_date"))
    age_months = full_months_between(reg, incident) if (reg and incident) else 0

    apply_zero_dep = zero_dep_active(policy, other_claims)

    lines = []
    gross = 0.0
    subtotal = 0.0
    for line in claim.get("estimate") or []:
        amount = float(line.get("amount_inr") or 0)
        gross += amount
        if apply_zero_dep:
            rate = 0.0
        else:
            rate = part_dep_rate(line.get("part_type"), age_months)
        payable_line = amount * (1.0 - rate)
        subtotal += payable_line
        lines.append({
            "item": line.get("item") or "",
            "part_type": (line.get("part_type") or "").lower(),
            "amount_inr": round(amount),
            "dep_rate": rate,
            "dep_inr": round(amount * rate),
            "payable_inr": round(payable_line),
        })

    raw = subtotal - COMPULSORY_DEDUCTIBLE
    payable = int(round(min(max(raw, 0), idv)))

    return {
        "theft": False,
        "idv_inr": idv,
        "car_age_months": age_months,
        "deductible_inr": COMPULSORY_DEDUCTIBLE,
        "gross_inr": round(gross),
        "subtotal_inr": round(subtotal),
        "payable_inr": payable,
        "lines": lines,
        "zero_dep_applied": apply_zero_dep,
    }
