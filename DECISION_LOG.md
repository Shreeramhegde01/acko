# Decision log — ClaimDesk (12 Dec 2026)

Each line: time, the choice, and why. Added as I go, including course changes.

- 12:10 — Chose FastAPI + SQLite backend with two React (Vite) frontends over a single Next.js app: the brief demands two separate apps on separate ports sharing one backend/DB, and Python keeps the Level 2 rules engine pure, testable and free of LLM calls.
- 12:12 — Ports: customer 3000, ops 3001, backend 8000 (the brief's own examples; least surprise for judges).
- 12:14 — Building the Level 2 engine *before* the UI, validated against hand-computed expectations for all 7 practice claims: correctness on hidden claims is 30 points and the UI only ever displays what the engine decides.
- 12:15 — Skipping Level 3 entirely: "a polished Level 1 plus a correct Level 2 beats a rushed attempt at all three levels" is the brief's own advice.
- 12:16 — Assumptions logged (duplicate ≤3 days inclusive; all B2 flags computed even on rejected claims; re-triage on doc upload) and emailed the PO for confirmation — asking is explicitly never a penalty.
- 12:18 — Product note pushed late (past the 11:30 deadline — materials reached me ~11:53): pushing a complete note immediately beats a perfect one never sent.
