import { inr } from '../format.js'

export default function PayoutCard({ claim }) {
  const t = claim.triage || {}
  const p = t.payout || {}
  return (
    <div className="card payout-box">
      <h2>Payout estimate</h2>
      <div className="sub">what the engine computed, line by line</div>
      <div className="big">{inr(t.estimated_payable_inr)}</div>
      {claim.approved_amount_inr != null && claim.approved_amount_inr !== t.estimated_payable_inr && (
        <div className="payout-line" style={{ marginBottom: 8 }}>
          <span className="lbl">Approved by ops (verified against garage invoice)</span>
          <span>{inr(claim.approved_amount_inr)}</span>
        </div>
      )}
      <div className="payout-lines">
        {p.theft ? (
          <>
            <div className="payout-line"><span className="lbl">Theft: IDV − deductible</span><span>{inr(p.idv_inr)} − {inr(p.deductible_inr)}</span></div>
          </>
        ) : (
          <>
            {(p.lines || []).map((l, i) => (
              <div className="payout-line" key={i}>
                <span className="lbl">
                  {l.item} <span className="muted">({l.part_type}{l.dep_rate > 0 ? `, −${Math.round(l.dep_rate * 100)}%` : ''})</span>
                </span>
                <span>{inr(l.payable_inr)}</span>
              </div>
            ))}
            {(p.lines || []).some((l) => l.dep_rate > 0) && (
              <div className="payout-line">
                <span className="lbl">Depreciation borne by customer</span>
                <span className="neg">− {inr(p.gross_inr - p.subtotal_inr)}</span>
              </div>
            )}
            <div className="payout-line">
              <span className="lbl">Deductible</span>
              <span className="neg">− {inr(p.deductible_inr)}</span>
            </div>
            {p.zero_dep_applied && (
              <div className="payout-line"><span className="lbl">Zero-dep add-on applied</span><span>no depreciation</span></div>
            )}
            {p.car_age_months != null && (
              <div className="payout-line"><span className="lbl">Car age at incident</span><span>{p.car_age_months} months</span></div>
            )}
            <div className="payout-line"><span className="lbl">IDV cap</span><span>{inr(p.idv_inr)}</span></div>
          </>
        )}
        {t.ncb_at_stake_inr > 0 && (
          <div className="payout-line"><span className="lbl">NCB at stake</span><span>{inr(t.ncb_at_stake_inr)}</span></div>
        )}
      </div>
    </div>
  )
}
