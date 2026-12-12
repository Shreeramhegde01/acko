"""verify_spec.py — full Level 1 + Level 2 spec compliance audit.

Run against the LIVE backend:

    python verify_spec.py http://localhost:8000

Every rule in 02-rules is checked against the running system. Expected
values are computed from the SPEC formulas and the kit data files — never
from the engine's own code — so this is an independent audit, not a
tautology. Leaves the database in clean seed state when it finishes.

Coverage:
  Part A  M-1 claim types        M-2 IDV cap       M-3 deductible
          M-4 depreciation      M-5 zero-dep      M-6 exclusions
          M-7 policy active     M-8 cashless      M-9 NCB at stake
  Part B  B1 required docs      B2 all flags      B3 triage R1-R8 + ordering
          B4 notifications      B5 SLA job S1-S3
  Part C  the three contract endpoints, exact response shapes, IST timestamps
  Level 1 apps reachable, proxies wired, re-triage, decline/re-open flow,
          reset restores the exact seed
"""
import json
import pathlib
import sys
import urllib.request
import urllib.error

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000"
DATA = pathlib.Path(__file__).parent / "data"
CUSTOMER = BASE.replace("8000", "3000")
OPS = BASE.replace("8000", "3001")

PASS, FAIL = 0, 0
GOOD_DECL = {"driver_had_valid_licence": True, "alcohol_involved": False,
             "commercial_use": False, "cause": "collision"}


def check(name, cond, info=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  PASS  {name}")
    else:
        FAIL += 1
        print(f"  FAIL  {name}  {info}")


def req(method, url, body=None):
    data = json.dumps(body).encode() if body is not None else None
    r = urllib.request.Request(url, method=method, data=data,
                               headers={"Content-Type": "application/json"})
    try:
        return json.loads(urllib.request.urlopen(r).read())
    except urllib.error.HTTPError as e:
        return {"__status__": e.code, **(json.loads(e.read() or b"{}"))}


def post(path, body=None):
    return req("POST", BASE + path, body)


def get(path):
    return req("GET", BASE + path)


def file_claim(policy, ctype, incident, docs, estimate=None, garage="G-01",
               decls=None, reported=None, description=""):
    body = {"policy_no": policy, "claim_type": ctype, "incident_date": incident,
            "description": description or f"{ctype} on {incident}",
            "garage_id": garage,
            "declarations": dict(GOOD_DECL, **(decls or {})),
            "documents_submitted": docs}
    if estimate is not None:
        body["estimate"] = estimate
    if reported:
        body["reported_at"] = reported
    return post("/api/claims", body)


def line(item, part, amount):
    return {"item": item, "part_type": part, "amount_inr": amount}


POLICIES = {p["policy_no"]: p for p in
            json.loads((DATA / "policies.json").read_text(encoding="utf-8"))["policies"]}
SEED = json.loads((DATA / "seed_claims.json").read_text(encoding="utf-8"))
SEED_CLAIMS = SEED["claims"] if isinstance(SEED, dict) else SEED


def ncb_at_stake(policy_no):
    p = POLICIES[policy_no]
    return round(p["ncb_percent"] * p["base_od_premium_inr"] / 100)


def flags_of(res):
    return set(res.get("flags") or [])


print("=" * 72)
print("ClaimDesk spec compliance audit —", BASE)
print("=" * 72)

# ---------------------------------------------------------------- Part C
print("\nPart C: API contract")
post("/api/admin/reset")
seed_now = {c["claim_id"]: c["status"] for c in get("/api/claims")}
check("reset restores the exact seed claims and statuses",
      seed_now == {c["claim_id"]: c["status"] for c in SEED_CLAIMS})

r = file_claim("MP-1012", "accident", "2026-12-05",
               ["RC", "DRIVING_LICENCE", "REPAIR_ESTIMATE", "PHOTOS"],
               [line("Bumper", "metal", 8000)])
check("POST /api/claims returns exactly the six contract fields",
      set(r.keys()) == {"claim_id", "status", "flags", "estimated_payable_inr",
                        "missing_documents", "notifications"}, r.keys())
d = get(f"/api/claims/{r['claim_id']}")["claim"]
check("timestamps are IST without timezone suffix",
      "T" in d["reported_at"] and not d["reported_at"].endswith("Z")
      and "+" not in d["reported_at"], d["reported_at"])

# ---------------------------------------------------------------- Part A
print("\nPart A: policy rules")

# M-1 every claim type is accepted and triaged
post("/api/admin/reset")
for ct, docs in [("accident", ["RC", "DRIVING_LICENCE", "REPAIR_ESTIMATE", "PHOTOS"]),
                 ("glass", ["RC", "PHOTOS", "REPAIR_ESTIMATE"]),
                 ("flood", ["RC", "PHOTOS", "REPAIR_ESTIMATE"]),
                 ("theft", ["RC", "DRIVING_LICENCE", "FIR", "BOTH_KEYS"])]:
    res = file_claim("MP-1012", ct, "2026-12-05", docs, [line("Part", "labour", 5000)])
    check(f"M-1 claim type {ct} accepted", "claim_id" in res and res["status"], res)

# M-2 theft pays IDV - 1000 (MP-1003, no approved claims, zero-dep)
res = file_claim("MP-1003", "theft", "2026-12-05",
                 ["RC", "DRIVING_LICENCE", "FIR", "BOTH_KEYS"])
check("M-2 theft pays IDV - 1000 deductible",
      res["estimated_payable_inr"] == 1150000 - 1000, res)

# M-2 payout capped at IDV (MP-1009: IDV 180000, labour has no depreciation)
res = file_claim("MP-1009", "accident", "2026-12-05",
                 ["RC", "DRIVING_LICENCE", "REPAIR_ESTIMATE", "PHOTOS"],
                 [line("Full rebuild", "labour", 200000)])
check("M-2 payout clamped to IDV",
      res["estimated_payable_inr"] == 180000, res)
check("M-2 over-75%-of-IDV non-theft claim is a total-loss candidate",
      "TOTAL_LOSS_CANDIDATE" in flags_of(res), res)
check("M-2/HIGH_VALUE: payout over 1,00,000 flagged HIGH_VALUE",
      "HIGH_VALUE" in flags_of(res), res)
check("B3 R4: theft/total-loss/high-value -> SENIOR_REVIEW",
      res["status"] == "SENIOR_REVIEW", res)

# M-3 deductible (MP-1004: no test claims near this date, NCB stake 4000
# does not beat the payout, so nothing masks R7)
res = file_claim("MP-1004", "accident", "2026-12-06",
                 ["RC", "DRIVING_LICENCE", "REPAIR_ESTIMATE", "PHOTOS"],
                 [line("Labour", "labour", 5000)])
check("M-3 1000 deductible on every claim (5000 labour -> 4000)",
      res["estimated_payable_inr"] == 4000 and res["status"] == "FAST_TRACK_APPROVED", res)

# M-4 depreciation per part type (MP-1012, 14-month-old car, no zero-dep)
dep = {"plastic": 0.50, "rubber": 0.50, "fibreglass": 0.30, "glass": 0.0,
       "paint": 0.25, "labour": 0.0, "metal": 0.10}
res = file_claim("MP-1012", "accident", "2026-12-07",
                 ["RC", "DRIVING_LICENCE", "REPAIR_ESTIMATE", "PHOTOS"],
                 [line(f"{k} part", k, 10000) for k in dep])
expected = sum(round(10000 * (1 - v)) for v in dep.values()) - 1000
check(f"M-4 depreciation table ({expected} expected)", res["estimated_payable_inr"] == expected, res)

# M-4 metal bands are day-anchored (MP-1002, registered 2021-03-15):
# 2026-04-14 -> 60 complete months -> 35%; 2026-04-15 -> 61 -> 40%
res35 = file_claim("MP-1002", "accident", "2026-04-14",
                   ["RC", "DRIVING_LICENCE", "REPAIR_ESTIMATE", "PHOTOS"],
                   [line("Panel", "metal", 10000)])
res40 = file_claim("MP-1002", "accident", "2026-04-15",
                   ["RC", "DRIVING_LICENCE", "REPAIR_ESTIMATE", "PHOTOS"],
                   [line("Panel", "metal", 10000)])
check("M-4 day-anchored metal age: 04-14 -> 60 complete months -> 35% (payout 5500)",
      res35["estimated_payable_inr"] == 5500, res35)
check("M-4 day-anchored metal age: 04-15 -> 61 complete months -> 40% (payout 5000)",
      res40["estimated_payable_inr"] == 5000, res40)

# M-5 zero-dep applies (MP-1001: zero-dep, no approved claims this year)
res = file_claim("MP-1001", "accident", "2026-12-05",
                 ["RC", "DRIVING_LICENCE", "REPAIR_ESTIMATE", "PHOTOS"],
                 [line("Plastic bumper", "plastic", 10000)])
det = get(f"/api/claims/{res['claim_id']}")["claim"]
check("M-5 zero-dep waives depreciation (plastic 10000 -> payout 9000)",
      res["estimated_payable_inr"] == 9000
      and det["triage"]["payout"]["zero_dep_applied"] is True, res)

# M-5 zero-dep exhausted (MP-1008: two SETTLED claims this policy year)
res = file_claim("MP-1008", "accident", "2026-12-05",
                 ["RC", "DRIVING_LICENCE", "REPAIR_ESTIMATE", "PHOTOS"],
                 [line("Plastic bumper", "plastic", 10000)])
det = get(f"/api/claims/{res['claim_id']}")["claim"]
check("M-5 3rd claim on a zero-dep policy loses the add-on (flag + normal dep)",
      "ZERO_DEP_EXHAUSTED" in flags_of(res)
      and res["estimated_payable_inr"] == 4000
      and det["triage"]["payout"]["zero_dep_applied"] is False, res)

# M-6 exclusions — five triggers, payout always 0, no auto message beyond ACK
for name, decls, cause in [
        ("no valid licence", {"driver_had_valid_licence": False}, "collision"),
        ("alcohol involved", {"alcohol_involved": True}, "collision"),
        ("commercial use", {"commercial_use": True}, "collision"),
        ("mechanical breakdown", {}, "mechanical_breakdown"),
        ("wear and tear", {}, "wear_and_tear")]:
    res = file_claim("MP-1012", "accident", "2026-11-20",
                     ["RC", "DRIVING_LICENCE", "REPAIR_ESTIMATE", "PHOTOS"],
                     [line("Part", "labour", 10000)],
                     decls={**GOOD_DECL, **decls, "cause": cause},
                     reported="2026-11-21T09:00:00")
    check(f"M-6 exclusion: {name} -> R2, payout 0",
          res["status"] == "REJECT_RECOMMENDED"
          and res["estimated_payable_inr"] == 0, res)
    check(f"M-6 exclusion: {name} sends no automatic customer message",
          res["notifications"] == ["ACK"], res)
res = file_claim("MP-1003", "accident", "2026-11-20", [], None,
                 decls={**GOOD_DECL, "driver_had_valid_licence": False},
                 reported="2026-12-05T09:00:00")
check("B3 first-match-wins: exclusion beats missing docs (R2, not R3)",
      res["status"] == "REJECT_RECOMMENDED", res)
check("B2 flags still computed on a rejected claim (LATE_INTIMATION on top)",
      flags_of(res) == {"EXCLUSION", "LATE_INTIMATION"}, res)

# M-7 policy must be active, inclusive at both ends
res = file_claim("MP-1005", "accident", "2026-12-10",  # policy ended 2026-11-27
                 ["RC", "DRIVING_LICENCE", "REPAIR_ESTIMATE", "PHOTOS"],
                 [line("Part", "labour", 10000)])
check("M-7 expired policy -> R1 POLICY_INACTIVE, payout 0",
      res["status"] == "REJECT_RECOMMENDED"
      and "POLICY_INACTIVE" in flags_of(res)
      and res["estimated_payable_inr"] == 0, res)
res = file_claim("MP-1007", "accident", "2026-11-25",  # starts 2026-11-30
                 ["RC", "DRIVING_LICENCE", "REPAIR_ESTIMATE", "PHOTOS"],
                 [line("Part", "labour", 10000)])
check("M-7 incident before start_date -> R1",
      res["status"] == "REJECT_RECOMMENDED", res)
res = file_claim("MP-1008", "accident", "2026-12-19",  # end_date inclusive
                 ["RC", "DRIVING_LICENCE", "REPAIR_ESTIMATE", "PHOTOS"],
                 [line("Part", "labour", 5000)])
check("M-7 end_date is inclusive (claim on the last day is active)",
      res["status"] != "REJECT_RECOMMENDED", res)
res = file_claim("MP-1007", "accident", "2026-11-30",  # start_date inclusive
                 ["RC", "DRIVING_LICENCE", "REPAIR_ESTIMATE", "PHOTOS"],
                 [line("Part", "labour", 5000)])
check("M-7 start_date is inclusive (claim on day one is active)",
      res["status"] != "REJECT_RECOMMENDED", res)
check("B2 EARLY_CLAIM: incident on day one is less than 15 days after start",
      "EARLY_CLAIM" in flags_of(res), res)
check("B3 R5: early claim -> MANUAL_REVIEW",
      res["status"] == "MANUAL_REVIEW", res)

# M-8 cashless only at network garages (MP-1004 again, but 4 days after the
# M-3 claim — far enough apart that B2 does not flag a duplicate)
res = file_claim("MP-1004", "accident", "2026-12-10",
                 ["RC", "DRIVING_LICENCE", "REPAIR_ESTIMATE", "PHOTOS"],
                 [line("Part", "labour", 5000)], garage="G-01")
check("M-8/B3 R7: small payout at a network garage -> FAST_TRACK_APPROVED",
      res["status"] == "FAST_TRACK_APPROVED", res)
res = file_claim("MP-1003", "accident", "2026-12-09",
                 ["RC", "DRIVING_LICENCE", "REPAIR_ESTIMATE", "PHOTOS"],
                 [line("Part", "labour", 5000)], garage="G-02")
check("M-8/B3 R8: same claim at a non-network garage -> MANUAL_REVIEW",
      res["status"] == "MANUAL_REVIEW", res)

# M-9 NCB advisory + R6
res = file_claim("MP-1006", "glass", "2026-12-10",
                 ["RC", "PHOTOS", "REPAIR_ESTIMATE"],
                 [line("Windshield", "glass", 2000)])
check(f"M-9/B3 R6: payout 1000 < NCB at stake {ncb_at_stake('MP-1006')}"
      " -> CUSTOMER_CONFIRMATION_PENDING",
      res["status"] == "CUSTOMER_CONFIRMATION_PENDING"
      and "NCB_ADVISORY" in flags_of(res), res)
check("B4 NCB_ADVISORY notification sent (after ACK)",
      res["notifications"] == ["ACK", "NCB_ADVISORY"], res)

# ---------------------------------------------------------------- Part B
print("\nPart B: playbook")

# B1 required documents per claim type
b1 = {"accident": {"RC", "DRIVING_LICENCE", "REPAIR_ESTIMATE", "PHOTOS"},
      "glass": {"RC", "PHOTOS", "REPAIR_ESTIMATE"},
      "flood": {"RC", "PHOTOS", "REPAIR_ESTIMATE"},
      "theft": {"RC", "DRIVING_LICENCE", "FIR", "BOTH_KEYS"}}
for ct, required in b1.items():
    res = file_claim("MP-1012", ct, "2026-12-09", [])
    check(f"B1 {ct}: with nothing submitted, exactly {sorted(required)} missing",
          set(res["missing_documents"]) == required
          and res["status"] == "DOCS_PENDING", res)
    check(f"B1/B4 {ct}: DOCS_MISSING notification lists the gap",
          "DOCS_MISSING" in res["notifications"], res)
res = file_claim("MP-1012", "flood", "2026-12-09", ["RC", "PHOTOS", "REPAIR_ESTIMATE"])
check("B1 complete flood docs -> nothing missing, claim proceeds",
      res["missing_documents"] == [] and res["status"] != "DOCS_PENDING", res)

# B2 remaining flags
res = file_claim("MP-1012", "accident", "2026-12-09",  # 10 days to report
                 ["RC", "DRIVING_LICENCE", "REPAIR_ESTIMATE", "PHOTOS"],
                 None, reported="2026-12-09T09:00:00")
check("B2 no false LATE_INTIMATION at 0 days", "LATE_INTIMATION" not in flags_of(res), res)
res = file_claim("MP-1012", "accident", "2026-12-01",
                 ["RC", "DRIVING_LICENCE", "REPAIR_ESTIMATE", "PHOTOS"],
                 None, reported="2026-12-09T09:00:00")
check("B2 LATE_INTIMATION when reported >7 days after incident",
      "LATE_INTIMATION" in flags_of(res)
      and res["status"] == "MANUAL_REVIEW", res)

# B2 DUPLICATE_SUSPECTED — on a clean database, three claims on one policy:
# b is 2 days after a (duplicate), c is 4 days after b (not a duplicate)
post("/api/admin/reset")
a = file_claim("MP-1012", "accident", "2026-12-05",
               ["RC", "DRIVING_LICENCE", "REPAIR_ESTIMATE", "PHOTOS"],
               [line("Part", "labour", 3000)])
b = file_claim("MP-1012", "accident", "2026-12-07",  # 2 days later, same policy
               ["RC", "DRIVING_LICENCE", "REPAIR_ESTIMATE", "PHOTOS"],
               [line("Part", "labour", 3000)])
c = file_claim("MP-1012", "accident", "2026-12-11",  # 4 days after b
               ["RC", "DRIVING_LICENCE", "REPAIR_ESTIMATE", "PHOTOS"],
               [line("Part", "labour", 3000)])
check("B2 DUPLICATE_SUSPECTED within 3 days on the same policy",
      "DUPLICATE_SUSPECTED" in flags_of(b) and b["status"] == "MANUAL_REVIEW", b)
check("B2 no DUPLICATE_SUSPECTED more than 3 days apart",
      "DUPLICATE_SUSPECTED" not in flags_of(c), c)

res = file_claim("MP-1002", "accident", "2026-12-09",  # gross > 75% of 420000
                 ["RC", "DRIVING_LICENCE", "REPAIR_ESTIMATE", "PHOTOS"],
                 [line("Rebuild", "labour", 320000)])
check("B2 TOTAL_LOSS_CANDIDATE when gross estimate > 75% of IDV",
      "TOTAL_LOSS_CANDIDATE" in flags_of(res), res)

# B3 ordering: R1 beats R2 (expired policy AND excluded cause)
res = file_claim("MP-1005", "accident", "2026-12-10",
                 ["RC", "DRIVING_LICENCE", "REPAIR_ESTIMATE", "PHOTOS"],
                 [line("Part", "labour", 10000)],
                 decls={**GOOD_DECL, "alcohol_involved": True})
det = get(f"/api/claims/{res['claim_id']}")["claim"]
check("B3 first-match-wins: R1 (inactive policy) fires before R2 (exclusion)",
      res["status"] == "REJECT_RECOMMENDED"
      and det["triage"]["rule"] == "R1", det["triage"])

# B3 R3 -> re-triage on document upload
res = file_claim("MP-1012", "accident", "2026-12-09", [])
cid = res["claim_id"]
post(f"/api/claims/{cid}/documents", {"documents": ["RC", "PHOTOS"]})
det = get(f"/api/claims/{cid}")["claim"]
check("B3 re-triage after upload: still DOCS_PENDING while anything is missing",
      det["status"] == "DOCS_PENDING"
      and set(det["missing_documents"]) == {"DRIVING_LICENCE", "REPAIR_ESTIMATE"}, det)
post(f"/api/claims/{cid}/documents", {"documents": ["DRIVING_LICENCE", "REPAIR_ESTIMATE"]})
det = get(f"/api/claims/{cid}")["claim"]
check("B3 re-triage after upload: docs complete moves the claim forward",
      det["status"] != "DOCS_PENDING" and det["missing_documents"] == [], det)

# B4 REJECTED is only ever written by a human, after confirmation
res = post(f"/api/claims/{cid}/status", {"status": "REJECTED", "note": "test"})
check("B4 ops rejection without confirm=true is refused (400)",
      res.get("__status__") == 400, res)
res = post(f"/api/claims/{cid}/status",
           {"status": "REJECTED", "note": "not covered", "confirm": True,
            "actor": "ops"})
det = get(f"/api/claims/{cid}")
check("B4 confirmed ops rejection reaches the customer via outbox",
      det["claim"]["status"] == "REJECTED"
      and any(m["template"] == "REJECTED" for m in det["outbox"]), det)

# B4 ACK is always the first notification
res = file_claim("MP-1012", "glass", "2026-12-09", ["RC"])
check("B4 ACK is always first in the notifications list",
      res["notifications"][0] == "ACK", res)

# ---------------------------------------------------------------- B5 SLA
print("\nB5: SLA job")
post("/api/admin/reset")
sla = post("/api/admin/run-sla", {"now": "2026-12-12T18:00:00"})
acts = {(a["claim_id"], a["action"]) for a in sla["actions"]}
check("S1/S2/S3 on the seed at 18:00: exactly the three expected actions",
      acts == {("CL-0111", "REMINDER_SENT"), ("CL-0113", "AUTO_CLOSED"),
               ("CL-0115", "SLA_BREACH")}, acts)
check("run-sla response has exactly the contract shape",
      set(sla.keys()) == {"actions"}
      and all(set(a.keys()) == {"claim_id", "action"} for a in sla["actions"]), sla)
sla2 = post("/api/admin/run-sla", {"now": "2026-12-12T18:05:00"})
acts2 = {(a["claim_id"], a["action"]) for a in sla2["actions"]}
check("S1 does not re-fire before 72h since the last reminder; S2 waits 15 days",
      acts2 == {("CL-0115", "SLA_BREACH")}, acts2)

# S1 threshold, live: a fresh DOCS_PENDING claim 80h old gets its first reminder
fresh = file_claim("MP-1012", "accident", "2026-12-04", [],
                   reported="2026-12-09T10:00:00")
sla3 = post("/api/admin/run-sla", {"now": "2026-12-12T18:05:00"})
check("S1 fresh claim 80h in DOCS_PENDING receives its first reminder",
      (fresh["claim_id"], "REMINDER_SENT")
      in {(a["claim_id"], a["action"]) for a in sla3["actions"]}, sla3)
sla4 = post("/api/admin/run-sla", {"now": "2026-12-12T19:00:00"})
check("S1 respects the 72h interval since the reminder just sent",
      (fresh["claim_id"], "REMINDER_SENT")
      not in {(a["claim_id"], a["action"]) for a in sla4["actions"]}, sla4)
breaches = get("/api/admin/outbox")
det115 = get("/api/claims/CL-0115")
check("S3 SLA_BREACH is addressed to the ops lead",
      any(m.get("to_role") == "ops_lead" and m.get("template") == "SLA_BREACH"
          for m in det115["outbox"]), det115["outbox"])

# ------------------------------------------------- PO-confirmed decline flow
print("\nCustomer decision flow (PO-confirmed)")
post("/api/admin/reset")
res = file_claim("MP-1006", "glass", "2026-12-10",
                 ["RC", "PHOTOS", "REPAIR_ESTIMATE"],
                 [line("Windshield", "glass", 2000)])
cid = res["claim_id"]
post(f"/api/claims/{cid}/ncb-decision", {"proceed": False})
det = get(f"/api/claims/{cid}")
check("declining the NCB advisory closes softly as AUTO_CLOSED, never REJECTED",
      det["claim"]["status"] == "AUTO_CLOSED", det["claim"]["status"])
check("withdrawal message promises NCB kept + re-open",
      any(m["template"] == "WITHDRAWN" for m in det["outbox"]), det["outbox"])
# re-open by uploading a photo
boundary = "----claimdesk-audit"
jpg = b"\xff\xd8\xff\xd8auditjpegdata"
body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"files\"; "
        f"filename=\"d.jpg\"\r\nContent-Type: image/jpeg\r\n\r\n").encode() \
    + jpg + f"\r\n--{boundary}--\r\n".encode()
r = urllib.request.Request(f"{BASE}/api/claims/{cid}/photos", method="POST",
                           data=body, headers={
                               "Content-Type":
                               f"multipart/form-data; boundary={boundary}"})
urllib.request.urlopen(r)
det = get(f"/api/claims/{cid}")
check("uploading a photo re-opens the closed claim (re-triage)",
      det["claim"]["status"] == "CUSTOMER_CONFIRMATION_PENDING", det["claim"])
post(f"/api/claims/{cid}/ncb-decision", {"proceed": True})
det = get(f"/api/claims/{cid}")
check("proceeding after the advisory skips R6 and fast-tracks",
      det["claim"]["status"] == "FAST_TRACK_APPROVED"
      and det["claim"]["triage"]["rule"] == "R7", det["claim"]["triage"])

# ---------------------------------------------------------------- Level 1
print("\nLevel 1: apps")
try:
    page = urllib.request.urlopen(CUSTOMER).read().decode()
    check("customer app is up on :3000",
          "ClaimDesk" in page and "SureDrive" in page)
except Exception as e:
    check("customer app is up on :3000", False, str(e))
try:
    page = urllib.request.urlopen(OPS).read().decode()
    check("ops app is up on :3001", "ClaimDesk" in page)
except Exception as e:
    check("ops app is up on :3001", False, str(e))
try:
    g = json.loads(urllib.request.urlopen(CUSTOMER + "/api/garages").read())
    check("customer app's /api proxy reaches the backend",
          isinstance(g, list) and g[0]["garage_id"] == "G-01")
except Exception as e:
    check("customer app's /api proxy reaches the backend", False, str(e))
p = req("POST", CUSTOMER + "/api/admin/reset", {})
check("ops/customer proxies accept POSTs too (reset via the app port)",
      p.get("ok") is True, p)
post("/api/admin/reset")
final = {c["claim_id"]: c["status"] for c in get("/api/claims")}
check("final reset leaves the database at the exact seed",
      final == {c["claim_id"]: c["status"] for c in SEED_CLAIMS})

print("\n" + "=" * 72)
print(f"RESULT: {PASS} passed, {FAIL} failed")
print("=" * 72)
sys.exit(1 if FAIL else 0)
