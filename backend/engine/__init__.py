"""ClaimDesk Level 2 rules engine — pure Python, no LLM calls.

Implements 02-rules Parts A and B:
  policy_math  — car age, depreciation (M-4)
  payout       — payout estimate (M-2, M-3, M-5, Part A "Payout estimate")
  flags        — B2 flags + B1 document requirements
  triage       — B3 rules R1-R8, first match wins
  notifications— B4 outbox events
  sla          — B5 SLA job S1-S3
"""
