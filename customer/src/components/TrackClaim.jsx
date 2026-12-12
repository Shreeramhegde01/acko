import { useCallback, useEffect, useState } from 'react'
import { api } from '../api.js'
import { inr, dateFmt, dateTimeFmt, STATUS_META, DOC_LABELS, CLAIM_TYPES } from '../format.js'
import StatusChip, { WITHDRAWN_META } from './StatusChip.jsx'
import PayoutBreakdown from './PayoutBreakdown.jsx'

const NEXT_STEP = {
  FAST_TRACK_APPROVED: 'Take the car to the garage — cashless repair starts right away.',
  DOCS_PENDING: 'Open "Your documents" below — attach the amber ones and your claim re-checks itself instantly.',
  MANUAL_REVIEW: 'A claims officer will be in touch within 48 hours.',
  SENIOR_REVIEW: 'A senior officer reviews high-value claims like this within 48 hours.',
  CUSTOMER_CONFIRMATION_PENDING: 'Decide below whether claiming is worth it for you.',
  REJECT_RECOMMENDED: 'A claims officer will confirm the decision. Nothing is final yet.',
}

export default function TrackClaim({ claimId, onBack, refreshKey }) {
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)
  const [uploading, setUploading] = useState(false)
  const [marking, setMarking] = useState(null)

  const load = useCallback(() => {
    api.claim(claimId).then(setData).catch((e) => setError(e.message))
  }, [claimId])

  useEffect(() => { load() }, [load, refreshKey])

  // Live: ops decisions and SLA events appear here within seconds.
  useEffect(() => {
    const t = setInterval(
      () => api.claim(claimId).then(setData).catch(() => {}),
      5000,
    )
    return () => clearInterval(t)
  }, [claimId])

  if (error) {
    return (
      <div className="card">
        <div className="error-box">Couldn't load {claimId}: {error}</div>
        <button className="back-link" onClick={onBack}>← Back to my policy</button>
      </div>
    )
  }
  if (!data) return <div className="card"><div className="empty">Loading your claim…</div></div>

  const { claim, policy, garage, events, outbox } = data
  const withdrew = claim.withdrawn || (events || []).some((e) => e.action === 'customer_withdrew')
  const meta = withdrew && (claim.status === 'REJECTED' || claim.status === 'AUTO_CLOSED')
    ? WITHDRAWN_META
    : STATUS_META[claim.status] || { customer: '' }
  const t = claim.triage || {}
  const missing = claim.missing_documents || []
  const ncbStake = t.ncb_at_stake_inr || 0
  const photos = claim.photos || []
  const docFiles = claim.document_files || []
  // B1: what this claim type requires — mirror of the engine's list.
  const EXPECTED_DOCS = {
    accident: ['RC', 'DRIVING_LICENCE', 'REPAIR_ESTIMATE', 'PHOTOS'],
    theft: ['RC', 'DRIVING_LICENCE', 'FIR', 'BOTH_KEYS'],
    flood: ['RC', 'PHOTOS', 'REPAIR_ESTIMATE'],
    glass: ['RC', 'PHOTOS', 'REPAIR_ESTIMATE'],
  }
  const expectedDocs = EXPECTED_DOCS[claim.claim_type] || ['RC', 'PHOTOS', 'REPAIR_ESTIMATE']

  const uploadPhotos = async (files) => {
    if (!files.length) return
    setUploading(true)
    try {
      await api.uploadPhotos(claim.claim_id, files)
      load()
    } catch (e) {
      setError(e.message)
    } finally {
      setUploading(false)
    }
  }

  const markDoc = async (doc) => {
    setMarking(doc)
    try {
      await api.addDocuments(claim.claim_id, [doc])
      load()
    } catch (e) {
      setError(e.message)
    } finally {
      setMarking(null)
    }
  }

  const uploadDoc = async (doc, files) => {
    if (!files.length) return
    setMarking(doc)
    try {
      await api.uploadDocument(claim.claim_id, doc, files)
      load()
    } catch (e) {
      setError(e.message)
    } finally {
      setMarking(null)
    }
  }

  const ncbDecide = async (proceed) => {
    try {
      await api.ncbDecision(claim.claim_id, proceed)
      load()
    } catch (e) {
      setError(e.message)
    }
  }

  return (
    <>
      <button className="back-link" onClick={onBack}>← Back to my policy</button>

      <div className="card">
        <div style={{ display: 'flex', gap: 12, alignItems: 'center', flexWrap: 'wrap' }}>
          <StatusChip status={claim.status} withdrawn={withdrew} />
          <div style={{ fontWeight: 750, fontSize: 15 }}>
            {claim.claim_id}
            <span className="muted" style={{ fontWeight: 400, marginLeft: 8 }}>
              {(CLAIM_TYPES.find((c) => c.id === claim.claim_type) || {}).label || claim.claim_type}
              {' '}on {dateFmt(claim.incident_date)}
            </span>
          </div>
        </div>
        <p style={{ fontSize: 15.5, margin: '10px 0 0' }}>{meta.customer}</p>
        <div className="muted" style={{ marginTop: 6 }}>{NEXT_STEP[claim.status] || ''}</div>
      </div>

      {/* Payout estimate */}
      {t.estimated_payable_inr != null && claim.status !== 'REJECTED' && claim.status !== 'AUTO_CLOSED' && (
        <div className="card">
          <h2>Your payout estimate</h2>
          <p className="sub">The exact math, nothing hidden.</p>
          <div className="payout-hero">
            <div className="amount">{inr(t.estimated_payable_inr)}</div>
            <span className="muted">estimated</span>
          </div>
          <PayoutBreakdown payout={claim} />
        </div>
      )}

      {/* NCB decision */}
      {claim.status === 'CUSTOMER_CONFIRMATION_PENDING' && ncbStake > 0 && (
        <div className="card ncb-card">
          <h2>Is this claim worth it?</h2>
          <p className="sub">
            Any paid claim resets your no-claim bonus to 0% at renewal. Here's the honest comparison.
          </p>
          <div className="ncb-compare">
            <div className="ncb-side win">
              <div className="big">{inr(t.estimated_payable_inr)}</div>
              <div className="cap">this claim pays you</div>
            </div>
            <div className="ncb-side lose">
              <div className="big">{inr(ncbStake)}</div>
              <div className="cap">NCB you'd lose at renewal</div>
            </div>
          </div>
          <div className="btn-row">
            <button className="btn btn-primary" onClick={() => ncbDecide(true)}>Claim it anyway</button>
            <button className="btn btn-quiet" onClick={() => ncbDecide(false)}>Withdraw, keep my NCB</button>
          </div>
        </div>
      )}

      {/* Re-open a withdrawn claim — the promise the AUTO_CLOSED message makes */}
      {withdrew && claim.status === 'AUTO_CLOSED' && (
        <div className="card ncb-card">
          <h2>Changed your mind?</h2>
          <p className="sub">
            Your no-claim bonus is safe. If you'd rather go ahead with this claim after
            all, upload a document or a fresh photo and we'll pick it right back up.
          </p>
          <label className={`photo-drop ${uploading ? 'has' : ''}`}>
            <input type="file" accept="image/*" multiple style={{ display: 'none' }}
              onChange={(e) => uploadPhotos([...e.target.files])} />
            {uploading ? 'Uploading your photo…' : (
              <><span className="drop-icon">📸</span>
                Upload a photo to re-open this claim</>
            )}
          </label>
        </div>
      )}

      {/* Documents — always a place to attach the real files, received or not */}
      {claim.status !== 'REJECTED' && (
        <div className="card">
          <h2>Your documents</h2>
          {missing.length > 0 ? (
            <p className="sub">
              We're still waiting for the <strong>amber</strong> ones — your claim re-checks
              itself the moment they arrive. Attach the real files (photo or PDF): a claims
              officer checks the garage's written estimate against your payout.
            </p>
          ) : (
            <p className="sub">
              Attach the real files (photo or PDF) for anything you ticked at filing —
              especially the garage's written estimate; a claims officer checks it against
              your payout.
            </p>
          )}
          <div className="checklist">
            {expectedDocs.map((d) => {
              const files = docFiles.filter((f) => f.doc_type === d)
              const isMissing = missing.includes(d)
              return (
                <div key={d} className={`doc-need ${isMissing ? 'need' : ''}`}>
                  <span className="doc-icon">{isMissing ? '⚠️' : '📄'}</span>
                  <span className="doc-name">
                    {DOC_LABELS[d] || d}
                    {files.length > 0 && (
                      <span className="doc-files">
                        {files.map((f) => (
                          <a key={f.id} href={f.url} target="_blank" rel="noreferrer">
                            📎 {f.filename}
                          </a>
                        ))}
                      </span>
                    )}
                    {!isMissing && files.length === 0 && d !== 'PHOTOS' && (claim.documents_submitted || []).includes(d) && (
                      <span className="doc-note">marked received — attach the file when you have it</span>
                    )}
                  </span>
                  {d === 'PHOTOS' ? (
                    <span className="done-note">
                      {photos.length ? `${photos.length} photo${photos.length > 1 ? 's' : ''} in — add below 👇` : 'add below 👇'}
                    </span>
                  ) : (
                    <>
                      <label className={`btn btn-ghost ${marking === d ? 'muted' : ''}`}
                        style={{ cursor: 'pointer', margin: 0 }}>
                        <input type="file" accept="image/*,.pdf" multiple style={{ display: 'none' }}
                          onChange={(e) => uploadDoc(d, [...e.target.files])} />
                        {marking === d ? 'Uploading…' : files.length ? '📎 Attach another' : '📎 Attach file'}
                      </label>
                      {isMissing && (
                        <button type="button" className="btn btn-quiet" style={{ margin: 0 }}
                          disabled={marking === d} onClick={() => markDoc(d)}
                          title="For documents handed over physically or sent another way">
                          handed over already
                        </button>
                      )}
                    </>
                  )}
                </div>
              )
            })}
          </div>
          {expectedDocs.includes('PHOTOS') && (
            <label className={`photo-drop ${uploading ? 'has' : ''}`}>
              <input type="file" accept="image/*" multiple style={{ display: 'none' }}
                onChange={(e) => uploadPhotos([...e.target.files])} />
              {uploading ? 'Uploading…' : (
                <><span className="drop-icon">📸</span>
                  Tap to add photos of the damage — your claim re-checks itself the moment they land</>
              )}
            </label>
          )}
          {missing.length > 0 && (
            <div className="muted" style={{ marginTop: 10 }}>
              Don't have something yet? Attach it whenever you do — we'll remind you before the claim closes.
            </div>
          )}
        </div>
      )}

      {/* Photos */}
      {photos.length > 0 && (
        <div className="card">
          <h2>Damage photos</h2>
          <div className="photo-previews" style={{ marginTop: 10 }}>
            {photos.map((p) => (
              <img key={p.filename} src={p.url} alt={p.filename} />
            ))}
          </div>
        </div>
      )}

      {/* Timeline */}
      <div className="card">
        <h2>What's happened so far</h2>
        <div className="timeline" style={{ marginTop: 12 }}>
          {events.map((e) => (
            <div className="tl-item" key={e.id}>
              <div className="tl-dot" />
              <div className="tl-body">
                <div className="t">
                  {e.action === 'filed' && 'Claim filed'}
                  {e.action === 'status_changed' && `Moved to ${e.to_status}`}
                  {e.action === 're-triaged' && 'Automatically re-checked'}
                  {e.action === 'documents_added' && 'Documents received'}
                  {e.action === 'document_uploaded' && 'Document uploaded'}
                  {e.action === 'photos_uploaded' && 'Photos received'}
                  {e.action === 'sla' && 'Scheduled check ran'}
                  {e.action === 'customer_withdrew' && 'You withdrew the claim'}
                  {e.action === 'customer_chose_to_claim' && 'You chose to continue'}
                  {e.from_status && e.to_status && e.action === 're-triaged' && ` → ${e.to_status}`}
                </div>
                <div className="d">{dateTimeFmt(e.ts)} · {e.actor === 'engine' ? 'ClaimDesk' : e.actor}</div>
                {e.note && <div className="n">{e.note}</div>}
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* Messages we've sent you */}
      <div className="card">
        <h2>Messages from us</h2>
        {outbox.length === 0 ? (
          <div className="empty">No messages yet.</div>
        ) : (
          <div className="timeline" style={{ marginTop: 10 }}>
            {outbox.map((m) => (
              <div className="tl-item" key={m.id}>
                <div className="tl-dot" />
                <div className="tl-body">
                  <div className="t">{m.template}</div>
                  <div className="d">{dateTimeFmt(m.ts)}</div>
                  <div className="n">{m.message}</div>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Policy recap */}
      <div className="card">
        <h2>The essentials</h2>
        <div className="kv">
          <span className="k">Car</span><span className="v">{policy?.vehicle?.make_model} · {policy?.vehicle?.reg_no}</span>
          <span className="k">Garage</span>
          <span className="v">{garage?.name} {garage?.network ? '(cashless)' : '(reimbursement)'}</span>
          <span className="k">Insured value (IDV)</span><span className="v">{inr(policy?.idv_inr)}</span>
          {claim.approved_amount_inr != null && <>
            <span className="k">Approved amount</span><span className="v">{inr(claim.approved_amount_inr)}</span>
          </>}
        </div>
      </div>
    </>
  )
}
