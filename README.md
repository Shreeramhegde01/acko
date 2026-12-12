# ClaimDesk

A car-insurance claims product for **SureDrive** — a customer app, an ops app,
and a deterministic rules engine that triages claims, computes payouts, raises
flags, and runs SLA jobs. Built for the ACKO AI-led Buildathon (Levels 1 + 2).

- **Customer app** → http://localhost:3000 — find a policy by policy **or** registration
  number, file a claim in a 5-step wizard (the garage writes the estimate, the customer
  types it in line by line), see the exact payout math, and attach the real files for
  any required document (photo or PDF) at any point — missing, received or already
  approved; the garage's written estimate above all, so ops can verify against it —
  and decide on the NCB advisory.
- **Ops app** → http://localhost:3001 — live filterable queue with SLA risk, claim
  detail with the engine's decision and reasoning, document/photo handling,
  status changes with a confirm-before-reject modal, full audit trail and outbox.
- **Backend API** → http://localhost:8000 — FastAPI + SQLite. All triage, payout,
  flag and SLA logic is plain, testable Python. **No LLM calls anywhere.**

## Run it (3 commands)

```bash
pip install fastapi uvicorn python-multipart
npm install
npm run start        # backend :8000 + customer :3000 + ops :3001
```

(On Windows, `start` runs `run.bat`; elsewhere `npm run start` starts the same
three processes. The apps stay up — press nothing.)

## Architecture

```mermaid
flowchart LR
    subgraph Level 1 [Level 1 — apps]
        C["Customer app<br/>React · :3000"]
        O["Ops app<br/>React · :3001"]
    end

    subgraph Backend [Backend — FastAPI · :8000]
        API["REST API<br/>/api/claims, /api/admin/*"]
        DB[("SQLite<br/>claimdesk.db")]
    end

    subgraph Level 2 [Level 2 — rules engine, pure Python]
        T["triage.py<br/>R1–R8, first-match-wins"]
        P["payout.py<br/>depreciation · zero-dep<br/>NCB · deductible · IDV"]
        F["flags.py<br/>B2 flags · required docs"]
        N["notifications.py<br/>B4 outbox templates"]
        S["sla.py<br/>S1 reminder · S2 auto-close<br/>S3 SLA breach"]
    end

    C -->|file claim · upload docs/photos| API
    O -->|queue · status changes · run SLA| API
    API --> DB
    API --> T --> P
    T --> F
    T --> N --> DB
    S --> DB
    T -->|triage result| DB
```

**Design rule:** the engine decides, the UI displays. Every status a customer or
ops user sees came out of `triage.py` (or a deliberate human action, which is
always audit-logged). Ops can override the engine, but the engine's decision and
its reason are always visible.

## Level 2 — how the engine works

**Triage (B3, evaluated in order, first match wins):**

| Rule | If | Then |
|------|-----------|---------|
| R1 | Policy not active on the incident date (M-7) | `REJECT_RECOMMENDED` · flag POLICY_INACTIVE · payout ₹0 |
| R2 | Any exclusion applies (M-6) | `REJECT_RECOMMENDED` · flag EXCLUSION · payout ₹0 |
| R3 | Any required document missing | `DOCS_PENDING`, listing exactly which |
| R4 | Theft, or TOTAL_LOSS_CANDIDATE, or HIGH_VALUE | `SENIOR_REVIEW` |
| R5 | EARLY_CLAIM, LATE_INTIMATION or DUPLICATE_SUSPECTED | `MANUAL_REVIEW` |
| R6 | Payout < NCB at stake (and NCB > 0) | `CUSTOMER_CONFIRMATION_PENDING` · the customer decides |
| R7 | Payout ≤ ₹25,000 and the garage is in the network | `FAST_TRACK_APPROVED` |
| R8 | Anything else | `MANUAL_REVIEW` |

Even when R1/R2 fires, the B2 flags are still computed and shown (e.g. an expired
policy claim can also be HIGH_VALUE) — the rejection doesn't hide the signals.

**Payout:** per-line depreciation by part type and car age (day-anchored months),
zero-dep add-on (2 paid claims per policy year exhaust it), ₹1,000 deductible,
capped at IDV. Theft pays IDV − the ₹1,000 deductible (M-2). HIGH_VALUE is
computed from the raw estimate before rule R1/R2 zeroes it. Payouts are computed
even for `DOCS_PENDING` claims so the customer always sees the math.

**Flags (B2):** EARLY_CLAIM, LATE_INTIMATION, DUPLICATE_SUSPECTED, TOTAL_LOSS_CANDIDATE,
HIGH_VALUE, ZERO_DEP_EXHAUSTED, NCB_ADVISORY, POLICY_INACTIVE, EXCLUSION.

**Notifications (B4):** written to an outbox, never actually sent. `ACK` is always
first. `REJECTED` is only ever written by a confirmed human ops action — the
engine can recommend a rejection, never send one.

**SLA job (`POST /api/admin/run-sla` with a caller-supplied `now`):**
S1 sends a REMINDER on a `DOCS_PENDING` claim when fewer than 3 reminders were
sent and ≥72h have passed since the last reminder (or since it entered
`DOCS_PENDING`); S2 auto-closes a `DOCS_PENDING` claim once 3 reminders were
sent and ≥15 days have passed since `status_updated_at`; S3 files an
`SLA_BREACH` to the **ops lead** for `MANUAL_REVIEW`/`SENIOR_REVIEW` claims
more than 48h old, re-firing on every run while the condition holds (the PO
confirmed this reading). The scheduler is **off by default** — set
`ENABLE_SLA_SCHEDULE=1` to tick every 10 minutes. Default-off is deliberate: a
background tick using real clock time could mutate state between a judge's
`reset` and their `run-sla` call and change the expected answers. On-demand
`run-sla` satisfies the brief.

**Events that re-triage automatically:** document upload, photo upload (photos
count as the PHOTOS document), NCB "claim it anyway" (re-runs with `skip_ncb`).
Re-triage never duplicates the ACK notification and never auto-notifies on a
rejection recommendation. Uploading documents to a `DOCS_PENDING` or
`AUTO_CLOSED` claim re-triages — which is how a customer re-opens a closed
claim, exactly as the AUTO_CLOSED message promises.

**NCB decline flow (PO-confirmed, 12 Dec):** when a customer decides claiming
isn't worth losing their no-claim bonus, the claim closes softly as
`AUTO_CLOSED` — never `REJECTED`, which would read as a denial on their
record. The customer keeps their NCB, nothing is paid, and they can re-open
the claim anytime by uploading a document or photo (it re-triages). The
engine never pays a claim with missing or invalid documents — R3 gates every
re-triage.

## Who verifies the claimed amount?

The repair estimate is **self-reported by the customer** — the engine treats it as an
input and its output is labelled an *estimate* everywhere. No money moves on an
estimate. Verification is layered:

1. **The engine routes risky amounts to humans.** Small claims at network garages
   (≤ ₹25,000) fast-track — bounded exposure, and cashless means the money goes to the
   garage, not the customer. Anything high-value, a theft, a total-loss candidate, late,
   early, duplicate or non-network goes to MANUAL_REVIEW / SENIOR_REVIEW — a claims
   officer looks at it before approval.
2. **The ops officer is the verifier — with the actual documents in front of them.**
   Customers upload the real files (photo or PDF) for every required document, above
   all the **garage's written, itemised estimate**; ops sees the customer's estimate
   lines flagged as *self-reported* beside the uploaded estimate document and the
   damage photos (the surveyor evidence), with a warning when a repair estimate has no
   file attached. The officer checks the quote against the invoice and photos, then
   approves — optionally setting a **final approved amount** that overrides the
   engine's estimate, but **never above the claim's maximum payable**: the backend
   caps approvals to the lesser of the claimed estimate and the engine's maximum,
   and records the capping in the audit trail, so no officer can pay more than
   the claim is worth.
3. **Network garages bill us directly.** For cashless repairs the garage's own invoice
   is the source of truth — the customer's typed estimate can't inflate a payment it
   never receives. For reimbursement (non-network), the uploaded garage estimate and
   invoice are what the officer verifies against before paying.

So: the customer provides the estimate, the engine estimates from it, the claims
officer verifies it against garage evidence and sets the final number, and every step
is in the audit trail.

## API reference

All request/response bodies are JSON. Money is integer INR. Timestamps are
ISO-8601 strings. The three contract endpoints below are exactly as specified
in the buildathon rules — field names are never renamed.

### Contract endpoints

#### `POST /api/admin/reset`
Wipes all claims, events, outbox rows, photos and uploaded documents; restores the seed claims from
`data/seed_claims.json`. Judges call this before each test claim.
```json
{ "ok": true }
```

#### `POST /api/claims`
File a claim. Required: `policy_no`, `claim_type`, `incident_date`,
`garage_id`, `declarations`. Optional: `description`, `documents_submitted`,
`estimate` (list of `{item, part_type, amount_inr}`).
```json
{
  "policy_no": "MP-1006",
  "claim_type": "accident",
  "incident_date": "2026-12-10",
  "description": "Scraped against a pillar",
  "garage_id": "G-01",
  "declarations": {
    "driver_had_valid_licence": true,
    "alcohol_involved": false,
    "commercial_use": false,
    "cause": "collision"
  },
  "documents_submitted": ["RC", "DRIVING_LICENCE", "REPAIR_ESTIMATE"],
  "estimate": [
    { "item": "Right rear door", "part_type": "metal", "amount_inr": 15000 },
    { "item": "Paint", "part_type": "paint", "amount_inr": 4000 }
  ]
}
```
Response (exact contract fields):
```json
{
  "claim_id": "CL-0117",
  "status": "DOCS_PENDING",
  "flags": ["HIGH_VALUE"],
  "estimated_payable_inr": 14000,
  "missing_documents": ["PHOTOS"],
  "notifications": ["ACK", "DOCS_MISSING"]
}
```

#### `POST /api/admin/run-sla`
```json
{ "now": "2026-12-12T18:00:00" }
```
Response — the actions the job took at that instant:
```json
{
  "actions": [
    { "claim_id": "CL-0111", "action": "REMINDER_SENT" },
    { "claim_id": "CL-0113", "action": "AUTO_CLOSED" },
    { "claim_id": "CL-0115", "action": "SLA_BREACH" }
  ]
}
```

### App endpoints (used by the two frontends)

| Method & path | Purpose |
|---|---|
| `GET /api/health` | Liveness + claim count |
| `GET /api/policies?policy_no=MP-1006` (or `?reg_no=KA-03-LM-4321`) | Policy lookup for the customer app — by policy number **or** registration number. One match returns the policy object; several matches return `{"policies": [...]}` so the customer picks |
| `GET /api/garages` | Garage list with network/cashless flag |
| `GET /api/claims` | All claims (queue). Filters: `status`, `policy_no`, `flag` |
| `GET /api/claims/{claim_id}` | Full claim view: claim + triage + policy + garage + events + outbox + photos |
| `POST /api/claims/{claim_id}/documents` | `{ "documents": ["FIR"] }` — marks received, re-triages |
| `POST /api/claims/{claim_id}/document-files` | Multipart `doc_type` + `files` — stores the actual document (photo/PDF) under `uploads/`, marks it received, re-triages; ops sees the files |
| `POST /api/claims/{claim_id}/photos` | Multipart `files` — stores under `uploads/`, counts as PHOTOS doc, re-triages |
| `POST /api/claims/{claim_id}/ncb-decision` | `{ "proceed": true\|false }` — continue claiming, or withdraw and keep NCB |
| `POST /api/claims/{claim_id}/status` | Ops status change: `{ status, note, actor, approved_amount_inr?, confirm? }`. `confirm: true` is required for `REJECTED`. `approved_amount_inr` is capped to the lesser of the claimed estimate and the engine's maximum payable (the capping is recorded in the audit trail) |
| `GET /api/admin/outbox` | The notification outbox (`?claim_id=` to filter) |

Photos are served from `/uploads/{claim_id}/{file}`.

## Suggested 5-minute demo

1. **Customer** (http://localhost:3000): look up policy `MP-1006` → file an
   accident claim at garage `G-01` with a ₹8,000 bumper → see the payout math
   and the "is it worth it?" NCB comparison → claim it anyway.
2. **Ops** (http://localhost:3001): the claim appears in the queue with the
   engine's reason (R7). Open it while the customer attaches the garage's
   written estimate in the other window — it lands live on the ops screen.
3. **Docs loop**: file a second claim unticking documents → the customer sees
   exactly which are missing, in plain words → attach one, watch the claim
   re-triage itself instantly.
4. **SLA**: in ops, run the SLA job for `2026-12-12T18:00:00` → CL-0111 gets a
   reminder, CL-0113 auto-closes, CL-0115 breaches its 48h review SLA.

## Verification

```bash
python backend/test_engine.py      # engine self-test: 7/7 practice claims + SLA
python check_practice.py http://localhost:8000   # official checker, 7/7 PASS
python verify_spec.py http://localhost:8000      # 75-check audit of every spec rule
python verify_product.py http://localhost:8000   # 4 product E2E scenarios (below)
```

`verify_spec.py` checks every Part A (M-1…M-9), Part B (B1–B5) and Part C rule
against the **live** server, computing expected values from the spec formulas and
kit data — not from the engine's code — so it's an independent audit. It files
dozens of claims, resets to seed, and leaves the database clean when it finishes.

`verify_product.py` exercises the product flows a judge would click through:
(1) missing-document messages that name the documents in plain words and
per-document sends that re-triage, (2) real photo/PDF uploads that ops can open
as verification evidence, (3) the approval cap — ops can never approve more
than min(claimed, maximum payable) — and (4) attaching files to an already
approved claim. Each scenario resets the database first and last, so the
database is always left at the seed data.

## Repo layout

```
backend/
  main.py             FastAPI app — contract + app endpoints
  db.py               SQLite schema, seed/reset, claim helpers
  engine/
    triage.py         R1–R8 first-match-wins
    payout.py         depreciation / zero-dep / NCB / deductible / IDV
    flags.py          B2 flags + B1 required docs per claim type
    notifications.py  B4 outbox templates
    sla.py            S1–S3 SLA job
    policy_math.py    day-anchored car age, metal depreciation table
  test_engine.py      engine self-test against practice_expected.json
customer/             customer app (React + Vite, port 3000)
ops/                  ops app (React + Vite, port 3001)
data/                 buildathon kit: policies, garages, seed + practice claims
check_practice.py     official practice checker
verify_spec.py        75-check audit of every Part A/B/C rule, against the live server
verify_product.py     product E2E: uploads, message wording, approval cap, attach-anytime
PRODUCT_NOTE.md       product decisions
DECISION_LOG.md       timed build decisions
```

Assumptions and edge-case readings are logged in `DECISION_LOG.md` with the
reasoning, so a judge can see not just *what* the engine does but *why*.
