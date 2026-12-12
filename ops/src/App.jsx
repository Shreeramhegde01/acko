import { useCallback, useEffect, useMemo, useState } from 'react'
import { api } from './api.js'
import { inr, dateFmt, ALL_FLAGS, FLAG_LABELS, slaRisk } from './format.js'
import StatusChip from './components/StatusChip.jsx'
import ClaimDetail from './components/ClaimDetail.jsx'

const SORTS = [
  { id: 'newest', label: 'Newest' },
  { id: 'oldest', label: 'Oldest' },
  { id: 'payout_desc', label: 'Highest payout' },
]

export default function App() {
  const [claims, setClaims] = useState(null)
  const [selected, setSelected] = useState(null)
  const [status, setStatus] = useState('')
  const [flag, setFlag] = useState('')
  const [sort, setSort] = useState('newest')
  const [search, setSearch] = useState('')
  const [toast, setToast] = useState(null)
  const [confirmReset, setConfirmReset] = useState(false)
  const [error, setError] = useState(null)

  const refresh = useCallback(() => {
    api.claims().then((c) => { setClaims(c); setError(null) })
      .catch((e) => setError(e.message))
  }, [])

  useEffect(() => {
    const t = setInterval(refresh, 10000) // the queue stays live
    refresh()
    return () => clearInterval(t)
  }, [refresh])

  const showToast = (msg) => { setToast(msg); setTimeout(() => setToast(null), 4000) }

  const visible = useMemo(() => {
    if (!claims) return []
    return claims.filter((c) => {
      if (status && c.status !== status) return false
      if (flag && !(c.flags || []).includes(flag)) return false
      if (search) {
        const q = search.toLowerCase()
        if (!(c.claim_id?.toLowerCase().includes(q) || c.policy_no?.toLowerCase().includes(q))) return false
      }
      return true
    })
  }, [claims, status, flag, search])

  const stats = useMemo(() => {
    const list = claims || []
    const now = new Date()
    return {
      total: list.length,
      docs: list.filter((c) => c.status === 'DOCS_PENDING').length,
      review: list.filter((c) => ['MANUAL_REVIEW', 'SENIOR_REVIEW'].includes(c.status)).length,
      breach: list.filter((c) => {
        const r = slaRisk(c, now)
        return r?.tone === 'red'
      }).length,
    }
  }, [claims])

  const runSla = async () => {
    try {
      const res = await api.runSla(new Date().toISOString().slice(0, 19))
      refresh()
      showToast(res.actions.length
        ? `SLA job ran: ${res.actions.map((a) => `${a.claim_id} ${a.action}`).join(', ')}`
        : 'SLA job ran: nothing due')
    } catch (e) { showToast(`SLA run failed: ${e.message}`) }
  }

  const reset = async () => {
    try {
      await api.reset()
      setSelected(null)
      refresh()
      showToast('Database reset to the seed claims.')
    } catch (e) { showToast(`Reset failed: ${e.message}`) }
    setConfirmReset(false)
  }

  return (
    <div className="app">
      <header className="topbar">
        <div className="brand" onClick={() => setSelected(null)}>
          Claim<span>Desk</span> <small>ops · {claims ? `${claims.length} claims` : '…'}</small>
        </div>
        <div className="topbar-actions">
          <button className="btn btn-ghost btn-sm" onClick={runSla}>Run SLA job now</button>
          <button className="btn btn-quiet btn-sm" onClick={() => setConfirmReset(true)}>Reset to seed</button>
        </div>
      </header>

      {selected ? (
        <ClaimDetail claimId={selected} onBack={() => setSelected(null)} onChanged={refresh} />
      ) : (
        <>
          <div className="stat-row">
            <div className="stat"><div className="k">All claims</div><div className="v">{stats.total}</div></div>
            <div className="stat"><div className="k">Docs pending</div><div className="v warn">{stats.docs}</div></div>
            <div className="stat"><div className="k">In review</div><div className="v">{stats.review}</div></div>
            <div className="stat"><div className="k">SLA breached</div><div className="v bad">{stats.breach}</div></div>
          </div>

          <div className="filters">
            <input type="text" className="grow" placeholder="Search claim id or policy…"
              value={search} onChange={(e) => setSearch(e.target.value)} />
            <select value={status} onChange={(e) => setStatus(e.target.value)}>
              <option value="">All statuses</option>
              {[...new Set((claims || []).map((c) => c.status))].sort().map((s) => (
                <option key={s} value={s}>{s}</option>
              ))}
            </select>
            <select value={flag} onChange={(e) => setFlag(e.target.value)}>
              <option value="">All flags</option>
              {ALL_FLAGS.map((f) => <option key={f} value={f}>{FLAG_LABELS[f] || f}</option>)}
            </select>
            <select value={sort} onChange={(e) => setSort(e.target.value)}>
              {SORTS.map((s) => <option key={s.id} value={s.id}>Sort: {s.label}</option>)}
            </select>
          </div>

          {error && <div className="card"><div className="error-box">{error}</div></div>}

          <div className="card" style={{ padding: 6 }}>
            {claims == null ? (
              <div className="empty">Loading the queue…</div>
            ) : visible.length === 0 ? (
              <div className="empty">
                <div className="e">🗂️</div>
                No claims match these filters. {claims.length === 0 && 'Try a reset to load the seed data.'}
              </div>
            ) : (
              <table className="queue-table">
                <thead>
                  <tr>
                    <th>Claim</th><th>Status</th><th>Flags</th><th>Docs</th>
                    <th>Payout</th><th>Updated</th><th>SLA</th>
                  </tr>
                </thead>
                <tbody>
                  {visible.map((c) => {
                    const risk = slaRisk(c)
                    const rule = c.triage?.rule
                    return (
                      <tr key={c.claim_id} className="rowlink" onClick={() => setSelected(c.claim_id)}>
                        <td>
                          <div className="q-id">{c.claim_id}</div>
                          <div className="sub2">{c.policy_no} · {c.claim_type} · {dateFmt(c.incident_date)}</div>
                        </td>
                        <td><StatusChip status={c.status} withdrawn={c.withdrew} />
                          {rule && <div className="muted" style={{ marginTop: 3 }}>{rule}</div>}
                        </td>
                        <td>
                          <div className="q-flags">
                            {(c.flags || []).length === 0
                              ? <span className="muted">—</span>
                              : c.flags.map((f) => (
                                <span key={f} className={`flag-chip ${['HIGH_VALUE', 'EXCLUSION', 'POLICY_INACTIVE', 'DUPLICATE_SUSPECTED'].includes(f) ? 'hot' : ''}`}>
                                  {FLAG_LABELS[f] || f}
                                </span>
                              ))}
                          </div>
                        </td>
                        <td>
                          {(c.missing_documents || []).length === 0
                            ? <span className="muted">✓</span>
                            : <span className="chip tone-amber">{c.missing_documents.length} missing</span>}
                        </td>
                        <td className={`q-amt ${c.estimated_payable_inr ? '' : 'muted'}`}>
                          {inr(c.estimated_payable_inr)}
                        </td>
                        <td className="sub2">{dateFmt(c.status_updated_at)}</td>
                        <td>
                          {risk?.tone ? <span className={`chip tone-${risk.tone}`}>{risk.label}</span>
                            : <span className="muted">ok</span>}
                        </td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            )}
          </div>
        </>
      )}

      {toast && <div className="toast">{toast}</div>}

      {confirmReset && (
        <div className="modal-back" onClick={() => setConfirmReset(false)}>
          <div className="modal" onClick={(e) => e.stopPropagation()}>
            <h3>Reset the database?</h3>
            <p>
              This wipes every claim, photo and message, and restores the exact seed
              data from <code>seed_claims.json</code>. The judges use this same button's
              endpoint before each test claim.
            </p>
            <div className="btn-row">
              <button className="btn btn-quiet" onClick={() => setConfirmReset(false)}>Cancel</button>
              <button className="btn btn-danger" onClick={reset}>Yes, reset</button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
