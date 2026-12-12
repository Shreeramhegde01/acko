"""Engine self-test: asserts the rules engine against practice_expected.json
(hand-verified expectations) plus the SLA job on seed data.

Run:  python backend/test_engine.py
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from engine.triage import triage  # noqa: E402
from engine.sla import run_sla  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
FAILURES = []


def load(name):
    return json.load(open(ROOT / "data" / name))


def policies_by_no():
    return {p["policy_no"]: p for p in load("policies.json")["policies"]}


def garages_by_id():
    return {g["garage_id"]: g for g in load("garages.json")["garages"]}


def test_practice_claims():
    policies = policies_by_no()
    garages = garages_by_id()
    seed = load("seed_claims.json")["claims"]
    claims = {c["claim_id"]: c for c in load("practice_claims.json")["claims"]}
    expected = {e["claim_id"]: e for e in load("practice_expected.json")["expected"]}

    for cid, exp in expected.items():
        claim = claims[cid]
        policy = policies.get(claim["policy_no"])
        garage = garages.get(claim.get("garage_id"))
        result = triage(claim, policy, garage, seed)

        checks = {
            "status": result["status"] == exp["status"],
            "flags": sorted(result["flags"]) == sorted(exp["flags"]),
            "payout": abs(result["estimated_payable_inr"] - exp["estimated_payable_inr"]) <= 1,
            "missing": sorted(result["missing_documents"]) == sorted(exp["missing_documents"]),
            "notifications": result["notifications"] == exp["notifications"],
        }
        bad = [name for name, ok in checks.items() if not ok]
        if bad:
            FAILURES.append(
                f"{cid}: {'; '.join(bad)} -> got "
                f"status={result['status']} flags={result['flags']} "
                f"pay={result['estimated_payable_inr']} "
                f"missing={result['missing_documents']} notif={result['notifications']} | "
                f"want {exp}"
            )
            print(f"{cid:<6} FAIL   {bad}")
        else:
            print(f"{cid:<6} PASS   {result['rule']}: {result['reason']}")


def test_sla():
    """Hand-computed for now=2026-12-12T18:00:00 on seed data:
      CL-0111 DOCS_PENDING 1 reminder, last 2026-12-09T10:00 (80h)  -> S1 REMINDER_SENT
      CL-0112 DOCS_PENDING 1 reminder, last 2026-12-11T09:00 (33h)  -> none
      CL-0113 DOCS_PENDING 3 reminders, updated 2026-11-20 (22d)   -> S2 AUTO_CLOSED
      CL-0114 DOCS_PENDING 3 reminders, updated 2026-12-01 (11d)   -> none
      CL-0115 MANUAL_REVIEW updated 2026-12-10T09:00 (57h > 48h)   -> S3 SLA_BREACH
      CL-0116 SENIOR_REVIEW updated 2026-12-11T12:00 (30h)         -> none
    """
    seed = load("seed_claims.json")["claims"]
    actions = run_sla(seed, "2026-12-12T18:00:00")
    got = [(a["claim_id"], a["action"]) for a in actions]
    want = [
        ("CL-0111", "REMINDER_SENT"),
        ("CL-0113", "AUTO_CLOSED"),
        ("CL-0115", "SLA_BREACH"),
    ]
    if got != want:
        FAILURES.append(f"run-sla: got {got}, want {want}")
        print(f"run-sla FAIL   got {got}")
    else:
        print(f"run-sla PASS   {got}")


if __name__ == "__main__":
    test_practice_claims()
    test_sla()
    print()
    if FAILURES:
        print(f"ENGINE: {len(FAILURES)} failure(s)")
        sys.exit(1)
    print("ENGINE: all good")
