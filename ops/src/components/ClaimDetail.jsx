import { useEffect, useState } from 'react'
import { api } from '../api.js'
import {
  inr, dateFmt, dateTimeFmt, OPS_STATUSES, STATUS_META, FLAG_LABELS,
} from '../format.js'
import StatusChip from './StatusChip.jsx'
import PayoutCard from './PayoutCard.jsx'

const DOC_LABELS = {
  RC: 'RC (registration certificate)',
  DRIVING_LICENCE: 'Driving licence',
  REPAIR_ESTIMATE: 'Repair estimate',
  PHOTOS: 'Damage photos',
  FIR: 'FIR',
  BOTH_KEYS: 'Both keys',
}

export default function ClaimDetail({ claimId, onBack, onChanged }) {
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)
  const [newStatus, setNewStatus] = useState('')
  const [note, setNote] = useState('')
  const [amount, setAmount] = useState('')
  const [confirmReject, setConfirmReject] = useState(false)
  const [addDoc, setAddDoc] = useState('')
  const [busy, setBusy] = useState(false)

  const load = (resetForm = true) => api.claim(claimId).then((d) => {
    setData(d)
    if (resetForm) {
      setNewStatus('')
      setNote('')
      setAmount('')
      setConfirmReject(false)
    }
  }).catch((e) => setError(e.message))

  // Initial load + live refresh: a customer uploading documents or photos
  // shows up here within seconds, without the officer reloading anything.
  // The silent poll never wipes a half-typed form.
  useEffect(() => {
    load()
    const t = setInterval(
      () => api.claim(claimId).then(setData).catch(() => {}),
      5000,
    )
    return () => clearInterval(t)
  }, [claimId])

  if (error) return <div className="card"><div className="error-box">{error}</div></div>
  if (!data) return <div className="card"><div className="empty">Loading…</div></div>

  const { claim, policy, garage, events, outbox } = data
  const t = claim.triage || {}
  const missing = claim.missing_documents || []
  const submitted = claim.documents_submitted || []
  const docFiles = claim.document_files || []
  const allDocs = [...new Set([...submitted, ...missing,
    ...({ accident: ['RC', 'DRIVING_LICENCE', 'REPAIR_ESTIMATE', 'PHOTOS'],
          theft: ['RC', 'DRIVING_LICENCE', 'FIR', 'BOTH_KEYS'],
          flood: ['RC', 'PHOTOS', 'REPAIR_ESTIMATE'],
          glass: ['RC', 'PHOTOS', 'REPAIR_ESTIMATE'] }[claim.claim_type] || [])])]
  const addable = [...new Set([...(Object.keys(DOC_LABELS))])].filter((d) => !submitted.includes(d))

  const submitStatus = async () => {
    if (!newStatus) return
    setBusy(true); setError(null)
    try {
      const body = { status: newStatus, note: note || null, actor: 'ops' }
      if (amount) body.approved_amount_inr = Number(amount)
      if (newStatus === 'REJECTED') body.confirm = true
      await api.changeStatus(claim.claim_id, body)
      onChanged(); load()
    } catch (e) { setError(e.message) } finally { setBusy(false) }
  }

  const submitDocs = async () => {
    if (!addDoc) return
    setBusy(true); setError(null)
    try {
      await api.addDocuments(claim.claim_id, [addDoc])
      setAddDoc('')
      onChanged(); load()
    } catch (e) { setError(e.message) } finally { setBusy(false) }
  }

  return (
    <>
      <button className="back-link" onClick={onBack}>← Back to the queue</button>

      <div className="card" style={{ marginTop: 8 }}>
        <div style={{ display: 'flex', gap: 12, alignItems: 'center', flexWrap: 'wrap' }}>
          <StatusChip status={claim.status} withdrawn={claim.withdrew} />
          <span className="q-id">{claim.claim_id}</span>
          <span className="sub2">
            {claim.claim_type} · incident {dateFmt(claim.incident_date)} · reported {dateTimeFmt(claim.reported_at)}
          </span>
          <span style={{ marginLeft: 'auto', display: 'flex', gap: 5, flexWrap: 'wrap' }}>
            {(claim.flags || []).map((f) => (
              <span key={f} className={`flag-chip ${['HIGH_VALUE', 'EXCLUSION', 'POLICY_INACTIVE', 'DUPLICATE_SUSPECTED'].includes(f) ? 'hot' : ''}`}>
                {FLAG_LABELS[f] || f}
              </span>
            ))}
          </span>
        </div>
        {claim.description && (
          <div style={{ marginTop: 10, fontSize: 14, color: 'var(--ink-soft)' }}>
            “{claim.description}”
          </div>
        )}
      </div>

      {/* The engine's decision, in plain sight */}
      <div className="engine-banner">
        <span className="rule-badge">{t.rule || '—'}</span>
        <div className="why">
          <b>ENGINE DECISION</b>
          {t.reason || 'Not triaged yet.'}
        </div>
      </div>

      <div className="detail-grid">
        <div>
          <PayoutCard claim={claim} />

          <div className="card">
            <h2>Policy & vehicle</h2>
            <div className="kv" style={{ marginTop: 8 }}>
              <span className="k">Holder</span>
              <span className="v">{policy?.holder_first_name} · {policy?.city}</span>
              <span className="k">Policy</span>
              <span className="v">{policy?.policy_no} ({dateFmt(policy?.start_date)} → {dateFmt(policy?.end_date)})</span>
              <span className="k">Vehicle</span>
              <span className="v">{policy?.vehicle?.make_model} · {policy?.vehicle?.reg_no}</span>
              <span className="k">IDV</span>
              <span className="v">{inr(policy?.idv_inr)}</span>
              <span className="k">Zero-dep</span>
              <span className="v">{policy?.zero_dep_addon ? 'yes' : 'no'} · NCB {policy?.ncb_percent}%</span>
              <span className="k">Garage</span>
              <span className="v">
                {garage?.name || '—'} {garage?.network ? '(network, cashless)' : '(non-network)'}
              </span>
            </div>
          </div>

          <div className="card">
            <h2>Customer's estimate <span className="muted" style={{ fontWeight: 400 }}>(self-reported)</span></h2>
            {claim.estimate?.length ? (
              <>
                <div className="kv" style={{ marginTop: 8 }}>
                  {claim.estimate.map((l, i) => (
                    <span key={i} style={{ display: 'contents' }}>
                      <span className="k">{l.item}</span>
                      <span className="v">{inr(l.amount_inr)} <span className="muted">({l.part_type})</span></span>
                    </span>
                  ))}
                  <span className="k" style={{ fontWeight: 700 }}>Total quoted</span>
                  <span className="v" style={{ fontWeight: 700 }}>
                    {inr(claim.estimate.reduce((s, l) => s + (Number(l.amount_inr) || 0), 0))}
                  </span>
                </div>
                <div className="sub" style={{ marginTop: 10 }}>
                  The engine's payout estimate trusts these lines exactly as the customer typed
                  them. Verify against the garage's quote/invoice and the damage photos before
                  approving — the engine only estimates, the final amount is yours.
                  {garage?.network
                    ? ' This is a network garage: repair is cashless, so we pay the garage directly against its own invoice.'
                    : ' Non-network garage: the customer pays and is reimbursed, so check the invoice carefully.'}
                </div>
              </>
            ) : (
              <div className="empty" style={{ padding: 14 }}>
                No estimate yet — the customer can file without one. Ask the garage for the
                itemised quote before approving; nothing is payable on an empty estimate.
              </div>
            )}
          </div>
        </div>

        <div>
          <div className="card">
            <h2>Documents</h2>
            <div className="docs-list">
              {allDocs.length === 0 && <div className="empty" style={{ padding: 12 }}>None expected for this claim type.</div>}
              {allDocs.map((d) => {
                const miss = missing.includes(d)
                const files = docFiles.filter((f) => f.doc_type === d)
                return (
                  <div key={d}>
                    <div className={`doc-row ${miss ? 'missing' : ''}`}>
                      <span>{miss ? '⚠️' : '✓'}</span> {DOC_LABELS[d] || d}
                      <span className="st">
                        {miss ? 'MISSING'
                          : files.length ? `${files.length} file${files.length > 1 ? 's' : ''} uploaded`
                          : 'received — no file attached'}
                      </span>
                    </div>
                    {files.map((f) => (
                      <a key={f.id} className="doc-file-link" href={f.url} target="_blank" rel="noreferrer">
                        📎 {f.filename}
                      </a>
                    ))}
                    {!miss && d === 'REPAIR_ESTIMATE' && files.length === 0 && (
                      <div className="doc-file-link" style={{ opacity: 0.75 }}>
                        ⚠ no written estimate on file — ask the customer to upload the garage's
                        itemised quote before approving a reimbursement.
                      </div>
                    )}
                  </div>
                )
              })}
            </div>
            {addable.length > 0 && (
              <div className="doc-add">
                <select value={addDoc} onChange={(e) => setAddDoc(e.target.value)}>
                  <option value="">+ mark a document received…</option>
                  {addable.map((d) => <option key={d} value={d}>{DOC_LABELS[d] || d}</option>)}
                </select>
                <button className="btn btn-ghost btn-sm" onClick={submitDocs} disabled={busy || !addDoc}>Mark received</button>
              </div>
            )}
          </div>

          <div className="card">
            <h2>Damage photos ({(claim.photos || []).length}) — verification evidence</h2>
            {(claim.photos || []).length ? (
              <div className="photo-grid">
                {claim.photos.map((p) => (
                  <a key={p.filename} href={p.url} target="_blank" rel="noreferrer">
                    <img src={p.url} alt={p.filename} />
                  </a>
                ))}
              </div>
            ) : (
              <div className="empty" style={{ padding: 14 }}>No photos uploaded by the customer yet.</div>
            )}
          </div>

          <div className="card">
            <h2>Take action</h2>
            <div className="sub">every change lands in the audit trail; rejections are never sent without you confirming here</div>
            <div className="status-form">
              <select value={newStatus} onChange={(e) => setNewStatus(e.target.value)}>
                <option value="">Change status to…</option>
                {OPS_STATUSES.map((s) => (
                  <option key={s} value={s}>{(STATUS_META[s] || {}).label || s}{s === claim.status ? ' (current)' : ''}</option>
                ))}
              </select>
              {['APPROVED', 'SETTLED'].includes(newStatus) && (
                <input type="number" placeholder="approved ₹" value={amount} max={t.estimated_payable_inr ?? 0}
                  onChange={(e) => setAmount(e.target.value)} style={{ maxWidth: 130 }} />
              )}
              <button className={`btn ${newStatus === 'REJECTED' ? 'btn-danger' : 'btn-primary'} btn-sm`}
                onClick={() => newStatus === 'REJECTED' ? setConfirmReject(true) : submitStatus()}
                disabled={busy || !newStatus}>
                Apply
              </button>
            </div>
            {['APPROVED', 'SETTLED'].includes(newStatus) && (
              <div className="sub" style={{ marginTop: 6 }}>
                Engine estimate: {inr(t.estimated_payable_inr ?? 0)} — the most this claim can
                pay. Enter the verified final amount after checking the garage's invoice
                (higher amounts are capped to the maximum payable), or leave blank to pay the
                engine's number.
              </div>
            )}
            <textarea placeholder="Note for the audit trail (why this decision)…" value={note}
              onChange={(e) => setNote(e.target.value)} style={{ marginTop: 8 }} />
            {error && <div className="error-box">{error}</div>}
          </div>

          <div className="card">
            <h2>Customer messages (outbox)</h2>
            <div className="sub">what the system has told the customer, in order</div>
            {outbox.length === 0 ? <div className="empty" style={{ padding: 14 }}>Nothing sent yet.</div> : outbox.map((m) => (
              <div className="outbox-msg" key={m.id}>
                <div>
                  <span className="to">{m.to_role === 'ops_lead' ? 'ops lead' : m.to_role}</span>{' '}
                  <span className="tpl">{m.template}</span>{' '}
                  <span className="muted">{dateTimeFmt(m.ts)}</span>
                </div>
                <div className="body">{m.message}</div>
              </div>
            ))}
          </div>
        </div>
      </div>

      <div className="card">
        <h2>Audit trail</h2>
        <div className="events">
          {events.map((e) => (
            <div className="ev" key={e.id}>
              <div className="dot" />
              <div>
                <span className="what">
                  {e.action.replace(/_/g, ' ')}
                  {e.to_status && e.to_status !== e.from_status && ` → ${e.to_status}`}
                </span>{' '}
                <span className="when">{dateTimeFmt(e.ts)} · {e.actor}</span>
                {e.note && <div className="note">{e.note}</div>}
              </div>
            </div>
          ))}
        </div>
      </div>

      {confirmReject && (
        <div className="modal-back" onClick={() => setConfirmReject(false)}>
          <div className="modal" onClick={(e) => e.stopPropagation()}>
            <h3>Confirm the rejection</h3>
            <p>
              Rejections are never sent to the customer automatically. Confirming will
              set {claim.claim_id} to REJECTED{note ? ` with the note “${note}”` : ''} and send the
              customer a rejection message.
            </p>
            <div className="btn-row">
              <button className="btn btn-quiet" onClick={() => setConfirmReject(false)}>Cancel</button>
              <button className="btn btn-danger" onClick={submitStatus} disabled={busy}>Confirm rejection</button>
            </div>
          </div>
        </div>
      )}
    </>
  )
}
