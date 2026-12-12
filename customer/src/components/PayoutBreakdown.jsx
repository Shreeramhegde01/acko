import { inr } from '../format.js'

/**
 * The payout estimate a customer can actually understand: every line,
 * its depreciation, the deductible, the IDV cap — in plain language.
 */
export default function PayoutBreakdown({ payout, compact = false }) {
  if (!payout) return null
  const t = payout.triage || {}
  const p = t.payout || {}

  if (p.theft) {
    return (
      <div className="payout-lines">
        <div className="payout-line">
          <span className="lbl">Your car's insured value (IDV)</span>
          <span>{inr(p.idv_inr)}</span>
        </div>
        <div className="payout-line">
          <span className="lbl">Your share (deductible)</span>
          <span className="neg">− {inr(p.deductible_inr)}</span>
        </div>
        <div className="payout-line total">
          <span>We pay for the stolen car</span>
          <span>{inr(t.estimated_payable_inr)}</span>
        </div>
      </div>
    )
  }

  return (
    <div className="payout-lines">
      {(p.lines || []).map((l, i) => (
        <div className="payout-line" key={i}>
          <span className="lbl">
            {l.item || l.part_type}
            {l.dep_rate > 0 && (
              <span className="dep"> · {Math.round(l.dep_rate * 100)}% depreciation on {l.part_type}</span>
            )}
            {l.dep_rate === 0 && !compact && (
              <span className="dep"> · {l.part_type}, no depreciation</span>
            )}
          </span>
          <span>{inr(l.payable_inr)}</span>
        </div>
      ))}
      {!p.zero_dep_applied && (p.lines || []).some((l) => l.dep_rate > 0) && (
        <div className="payout-line">
          <span className="lbl">Parts lose value with age — that part is on you</span>
          <span className="neg">− {inr(p.gross_inr - p.subtotal_inr)}</span>
        </div>
      )}
      <div className="payout-line">
        <span className="lbl">Your share (every claim has a ₹1,000 deductible)</span>
        <span className="neg">− {inr(p.deductible_inr)}</span>
      </div>
      {p.zero_dep_applied && (
        <div className="payout-line">
          <span className="lbl dep">Zero-dep add-on applied — no depreciation charged</span>
          <span />
        </div>
      )}
      <div className="payout-line total">
        <span>Estimated payout</span>
        <span>{inr(t.estimated_payable_inr)}</span>
      </div>
      {!compact && (
        <div className="muted" style={{ marginTop: 8 }}>
          {p.car_age_months != null && ` Car is ${p.car_age_months} months old · `}
          capped at your IDV of {inr(p.idv_inr)} · final amount confirmed after inspection.
        </div>
      )}
    </div>
  )
}
