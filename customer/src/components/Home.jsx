import { useEffect, useState } from 'react'
import { api } from '../api.js'
import { inr, dateFmt, CLAIM_TYPES, DOC_LABELS } from '../format.js'
import StatusChip from './StatusChip.jsx'

export default function Home({ policy, setPolicy, onFile, onTrack, onResetPolicy }) {
  const [query, setQuery] = useState('')
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)
  const [claims, setClaims] = useState(null)
  const [choices, setChoices] = useState(null)

  useEffect(() => {
    if (!policy) { setClaims(null); return }
    api.claimsForPolicy(policy.policy_no).then(setClaims).catch(() => setClaims([]))
  }, [policy])

  const accept = (result) => {
    if (result && Array.isArray(result.policies)) {
      setChoices(result.policies)   // several policies — let the customer pick
      return
    }
    setChoices(null)
    setPolicy(result)
  }

  const lookup = async (e) => {
    e.preventDefault()
    setError(null)
    setChoices(null)
    setBusy(true)
    const q = query.trim()
    try {
      // Policy number first; if that finds nothing, try it as a registration number.
      try {
        accept(await api.findPolicy(q, ''))
      } catch (err1) {
        if (!String(err1.message).includes('No policy')) throw err1
        accept(await api.findPolicy('', q))
      }
    } catch (err) {
      setError(
        String(err.message).includes('No policy')
          ? "We couldn't find that. Try a policy number (e.g. MP-1006) or a registration number (e.g. KA-03-LM-4321)."
          : `Something went wrong: ${err.message}`,
      )
    } finally {
      setBusy(false)
    }
  }

  if (policy) {
    const v = policy.vehicle || {}
    return (
      <>
        <div className="card">
          <div className="policy-card">
            <div className="policy-identity">
              <div className="name">{policy.holder_first_name}'s {v.make_model}</div>
              <div className="vehicle">{v.reg_no} · policy {policy.policy_no}</div>
              <div className="policy-facts">
                <div className="fact"><div className="k">Insured value</div><div className="v">{inr(policy.idv_inr)}</div></div>
                <div className="fact"><div className="k">Valid till</div><div className="v">{dateFmt(policy.end_date)}</div></div>
                <div className="fact"><div className="k">Zero-dep</div><div className="v">{policy.zero_dep_addon ? 'Yes' : 'No'}</div></div>
                <div className="fact"><div className="k">NCB</div><div className="v">{policy.ncb_percent}%</div></div>
              </div>
            </div>
            <button className="btn btn-ghost" onClick={onResetPolicy}>Change policy</button>
          </div>
        </div>

        <div className="card">
          <h2>Your claims</h2>
          <p className="sub">Everything you've filed on this policy, in one place.</p>
          {claims == null ? (
            <div className="empty">Loading your claims…</div>
          ) : claims.length === 0 ? (
            <div className="empty">
              <div className="e">🛣️</div>
              No claims yet. Hope it stays that way — but if something happens, we're quick.
            </div>
          ) : (
            <div className="claim-list">
              {claims.map((c) => (
                <button className="claim-row" key={c.claim_id} onClick={() => onTrack(c.claim_id)}>
                  <div>
                    <div className="cid">{c.claim_id}</div>
                    <div className="meta">
                      {(CLAIM_TYPES.find((t) => t.id === c.claim_type) || {}).label || c.claim_type}
                      {' '}on {dateFmt(c.incident_date)}
                      {c.missing_documents?.length > 0 && (
                        <> · needs {(DOC_LABELS[c.missing_documents[0]] || c.missing_documents[0])}
                          {c.missing_documents.length > 1 && ` +${c.missing_documents.length - 1} more`}</>
                      )}
                    </div>
                  </div>
                  <div className="right">
                    <StatusChip status={c.status} withdrawn={c.withdrew} />
                    <div className="amt" style={{ marginTop: 4 }}>{inr(c.estimated_payable_inr)}</div>
                  </div>
                </button>
              ))}
            </div>
          )}
          <div className="btn-row">
            <button className="btn btn-primary" onClick={onFile}>File a new claim</button>
          </div>
        </div>
      </>
    )
  }

  return (
    <>
      <div className="hero">
        <h1>Bad day? <em>Let's get it sorted.</em></h1>
        <p>
          File a car-damage claim in minutes, see exactly what you'll get paid
          and what we need from you — no phone calls, no guessing.
        </p>
      </div>
      <form className="card" onSubmit={lookup}>
        <h2>Find your policy</h2>
        <p className="sub">One detail and we know who you are — policy number or registration number.</p>
        <div className="field">
          <label>Policy number or registration number</label>
          <input type="text" value={query} onChange={(e) => setQuery(e.target.value)}
            placeholder="e.g. MP-1006 or KA-03-LM-4321" autoFocus />
        </div>
        {choices && (
          <div className="callout info" style={{ marginTop: 4 }}>
            <div style={{ marginBottom: 8 }}>Several policies match — pick yours:</div>
            <div className="claim-list">
              {choices.map((p) => (
                <button type="button" className="claim-row" key={p.policy_no}
                  onClick={() => accept(p)}>
                  <div>
                    <div className="cid">{p.vehicle.make_model}</div>
                    <div className="meta">
                      {p.holder_first_name} · {p.vehicle.reg_no} · policy {p.policy_no}
                    </div>
                  </div>
                  <div className="right">
                    <div className="amt">{inr(p.idv_inr)}</div>
                  </div>
                </button>
              ))}
            </div>
          </div>
        )}
        {error && <div className="error-box">{error}</div>}
        <div className="btn-row">
          <button className="btn btn-primary" disabled={busy || !query.trim()}>
            {busy ? 'Looking…' : 'Continue'}
          </button>
        </div>
      </form>
    </>
  )
}
