# Product note: ClaimDesk (one page)

**Name:** Shreeram Hegde

## 1. Who I'm building for

**The customer:** Neha, whose parked Baleno was reversed into a pole an hour ago. She's filing from the side of the road on her phone. It's a bad day; she doesn't know what an "RC" or "repair estimate" is, and her two real questions are *how much will I actually get?* and *what do I need to do next?* A long silent form is the enemy.

**The ops person:** a claims exec working claim #200 of the day. She needs to see in three seconds which claims need a human, what's missing on each, and what the engine already decided — with the reason — so she only touches the claims where her judgment matters.

## 2. My bet

**The claim triages itself — and shows its math.** A typical claim form collects fields and goes silent; the customer finds out the payout weeks later, smaller than expected. ClaimDesk files the claim, instantly returns a payout estimate the customer can actually *understand* (per-part depreciation, the ₹1,000 deductible, the IDV cap — in plain lines), plus exactly which documents are still needed. The ops side gets the same transparency: every claim carries the engine's decision and the exact rule that fired, e.g. *"R7: payout ₹6,750 ≤ ₹25,000, network garage → fast track."*

You'll see it: (1) on the customer's confirmation screen right after filing, and (2) as the decision banner at the top of every ops claim.

## 3. My two screens

Customer — file & track. The single most important thing: the payout estimate + "what's needed from you".

```
+-----------------------------------------------+
| SureDrive ClaimDesk            Neha · MP-1006 |
+-----------------------------------------------+
| Your estimate            ₹6,750   [why?]      |
|  Rear bumper  ₹7,000  −50%  → ₹3,500         |
|  Paint         ₹3,000  −25%  → ₹2,250         |
|  Labour        ₹2,000   −0%  → ₹2,000         |
|  Your share (deductible)        −₹1,000        |
| Everything else: we pay the garage directly.  |
+-----------------------------------------------+
| Timeline                                      |
|  ● Filed            1 Dec, 8:02 PM            |
|  ● Fast-tracked     ✓ no action needed         |
|  ○ Repair at Silk Board Motors (cashless)     |
+-----------------------------------------------+
```

Ops — queue & decide. The single most important thing: the engine's decision + reason on every claim, so humans only handle exceptions.

```
+----------------------------------------------------------------+
| Claims queue        [DOCS_PENDING ▾]  [flag: SLA ▾]  sort: age |
+----------------------------------------------------------------+
| CL-0112  glass   DOCS_PENDING  ⚠2 docs missing · reminded 1×    |
| CL-0115  accid.  MANUAL_REVIEW  ⚠ 33h in review (48h SLA)     |
| PC-1     accid.  FAST_TRACK ✓ R7: ₹6,750 ≤ ₹25k, network      |
+----------------------------------------------------------------+
| Claim detail: [R7: payout ₹6,750 ≤ ₹25,000, network garage     |
| → fast track]  photos · estimate math · audit trail · [note]  |
+----------------------------------------------------------------+
```

## 4. My assumptions — since confirmed by the PO (12 Dec)

1. **"Within 3 days" (duplicate flag) means ≤ 3 days, inclusive.**
2. **All B2 flags are computed even when R1/R2 (reject) fires** — an excluded claim reported late returns both `EXCLUSION` and `LATE_INTIMATION`.
3. **When a customer uploads previously-missing documents, the engine re-runs triage** and notifies on the new status (no duplicate ACK).
4. **S3 (SLA breach) re-fires on every run** while a review claim is past 48h.
5. **R6 fires even at ₹0 payout** — if the NCB at stake exceeds a ₹0 payout, the customer still gets the advisory.
6. **NCB decline closes softly as AUTO_CLOSED** — never REJECTED, which would read as a denial on the customer's record; the claim re-opens if they upload a document later.

The full clarification thread (duplicate window, flags-on-rejects, SLA-breach
repetition, exclusion cause values, the ₹0-payout/R6 edge case, and the NCB
decline) is logged with timestamps and reasoning in `DECISION_LOG.md`.

## 5. Plan and cuts

Build order: backend + Level 2 rules engine first (validated 7/7 against `check_practice.py` and hand-computed expectations), then the customer app, then the ops app, then polish. **Cut: Level 3 (the agent) entirely** — a polished, working Level 1 + a correct Level 2 with visible reasoning beats a rushed attempt at all three.
