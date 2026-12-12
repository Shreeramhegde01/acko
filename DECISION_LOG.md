# Decision log — ClaimDesk (12 Dec 2026)

Each line: time, the choice, and why. Added as I go, including course changes.

- 12:10 — Chose FastAPI + SQLite backend with two React (Vite) frontends over a single Next.js app: the brief demands two separate apps on separate ports sharing one backend/DB, and Python keeps the Level 2 rules engine pure, testable and free of LLM calls.
- 12:12 — Ports: customer 3000, ops 3001, backend 8000 (the brief's own examples; least surprise for judges).
- 12:14 — Building the Level 2 engine *before* the UI, validated against hand-computed expectations for all 7 practice claims: correctness on hidden claims is 30 points and the UI only ever displays what the engine decides.
- 12:15 — Skipping Level 3 entirely: "a polished Level 1 plus a correct Level 2 beats a rushed attempt at all three levels" is the brief's own advice.
- 12:16 — Assumptions logged (duplicate ≤3 days inclusive; all B2 flags computed even on rejected claims; re-triage on doc upload) and emailed the PO for confirmation — asking is explicitly never a penalty.
- 12:18 — Product note pushed late (past the 11:30 deadline — materials reached me ~11:53): pushing a complete note immediately beats a perfect one never sent.
- 13:00 — Built the Level 2 engine as pure Python modules (payout / flags / triage / notifications / sla) with a self-test asserting hand-computed expectations, before wiring any API: engine-only test caught an arithmetic slip in MY OWN hand calc — CL-0115 is 57h in review at the 18:00 run, so SLA_BREACH fires. The engine was right, I was wrong; fixed the test, not the engine.
- 13:05 — POST /api/claims stores status_updated_at = reported_at (not server "now") so SLA math is deterministic from claim data, matching how the seed data behaves.
- 13:05 — The scheduled SLA tick is opt-in (ENABLE_SLA_SCHEDULE=1), off by default: a background tick firing with real "now" between the judges' reset and their run-sla call could mutate state and change run-sla results. On-demand run-sla satisfies the brief; documented in README.
- 13:40 — Official checker passes 7/7 against the running backend, and run-sla at 2026-12-12T18:00 returns exactly the hand-computed actions (CL-0111 REMINDER_SENT, CL-0113 AUTO_CLOSED, CL-0115 SLA_BREACH).
- 14:10 — Ops APPROVED/SETTLED reuses the APPROVED template: B4 defines exactly 8 templates and has none for settlement, so inventing one would break the contract.
- 14:15 — End-to-end verified through the real UIs, not just curl: customer filed a claim via the wizard → engine triaged R3 (₹14,000 with 40%/25% depreciation math correct) → customer uploaded a photo → auto re-triage fired R7 fast-track → ops settled it with an audit note. Re-ran the official checker after all that activity: still 7/7.
- 14:20 — run.bat opens three labeled windows so the demo keeps running after the freeze without me babysitting processes; `npm run start` wraps it to keep README at 3 commands.
- 14:50 — While fact-checking the README against 02-rules I caught my OWN doc hallucinating thresholds that the engine never had (R4/R5 statuses swapped in the table, wrong HIGH_VALUE number, a "theft excess" M-2 never defines). The engine was always right — it matched the spec line for line — so I fixed the README, not the code. Rule: docs are verified against the source of truth, same as code.
- 15:00 — A customer withdrawal after the NCB advisory lands in REJECTED by design (nothing paid, NCB kept), but showing "Not covered" for a customer's own choice is hostile copy. Added a `withdrawn` flag through the stack so both apps say "Withdrawn · you kept your no-claim bonus" / ops sees "withdrawn by customer" instead of "Rejected".
