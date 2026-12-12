import { useEffect, useMemo, useState } from 'react'
import { api } from '../api.js'
import {
  CLAIM_TYPES, DOC_LABELS, PART_TYPES, CAUSES, EXCLUDED_CAUSES,
  inr, dateFmt,
} from '../format.js'

const DOCS_BY_TYPE = {
  accident: ['RC', 'DRIVING_LICENCE', 'REPAIR_ESTIMATE'],
  glass: ['RC', 'REPAIR_ESTIMATE'],
  flood: ['RC', 'REPAIR_ESTIMATE'],
  theft: ['RC', 'DRIVING_LICENCE', 'FIR', 'BOTH_KEYS'],
}

const STEPS = ['What happened', 'A few questions', 'Garage', "Garage's estimate", 'Documents & photos', 'Done']

export default function FileClaim({ policy, onDone, onCancel }) {
  const [step, setStep] = useState(0)
  const [garages, setGarages] = useState([])
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)

  const [form, setForm] = useState({
    claim_type: '',
    incident_date: '',
    description: '',
    declarations: {
      driver_had_valid_licence: true,
      alcohol_involved: false,
      commercial_use: false,
      cause: 'collision',
    },
    garage_id: '',
    documents: [],
    photos: [],
    estimate: [],
  })

  useEffect(() => { api.garages().then(setGarages).catch(() => {}) }, [])

  const set = (patch) => setForm((f) => ({ ...f, ...patch }))
  const type = CLAIM_TYPES.find((t) => t.id === form.claim_type)
  const isTheft = form.claim_type === 'theft'
  const causeExcluded = EXCLUDED_CAUSES.has(form.declarations.cause)
  const docList = DOCS_BY_TYPE[form.claim_type] || []
  const today = new Date().toISOString().slice(0, 10)

  const estimateTotal = useMemo(
    () => (form.estimate || []).reduce((s, l) => s + (Number(l.amount_inr) || 0), 0), [form.estimate],
  )

  const next = () => { setError(null); setStep((s) => Math.min(s + 1, 4)) }
  const back = () => { setError(null); setStep((s) => Math.max(s - 1, 0)) }

  const canNext = () => {
    if (step === 0) return form.claim_type && form.incident_date
    if (step === 1) return true
    if (step === 2) return form.garage_id
    return true
  }

  const submit = async () => {
    setBusy(true)
    setError(null)
    try {
      const body = {
        policy_no: policy.policy_no,
        claim_type: form.claim_type,
        incident_date: form.incident_date,
        description: form.description,
        garage_id: form.garage_id,
        declarations: form.declarations,
        documents_submitted: form.documents,
        estimate: isTheft ? [] : form.estimate.filter((l) => l.item && Number(l.amount_inr) > 0),
      }
      const res = await api.fileClaim(body)
      // Photos are part of filing: they attach to the claim and count as
      // the PHOTOS document, so upload before showing the result.
      if (form.photos.length > 0) {
        await api.uploadPhotos(res.claim_id, form.photos)
      }
      onDone(res.claim_id)
    } catch (err) {
      setError(`We couldn't file the claim: ${err.message}`)
      setBusy(false)
    }
  }

  const toggleDoc = (d) =>
    set({ documents: form.documents.includes(d)
      ? form.documents.filter((x) => x !== d)
      : [...form.documents, d] })

  const addLine = () =>
    set({ estimate: [...form.estimate, { item: '', part_type: 'metal', amount_inr: '' }] })
  const setLine = (i, patch) =>
    set({ estimate: form.estimate.map((l, j) => (i === j ? { ...l, ...patch } : l)) })
  const delLine = (i) => set({ estimate: form.estimate.filter((_, j) => j !== i) })

  return (
    <>
      <button className="back-link" onClick={onCancel}>← Back to my policy</button>
      <div className="step-dots">
        {STEPS.slice(0, 5).map((_, i) => (
          <div key={i} className={`dot ${i <= step ? 'on' : ''}`} />
        ))}
      </div>

      {/* Step 0 — what happened */}
      {step === 0 && (
        <div className="card">
          <h2>What happened?</h2>
          <p className="sub">Pick the closest match. It decides what we'll need from you.</p>
          <div className="type-grid">
            {CLAIM_TYPES.map((t) => (
              <button key={t.id} type="button"
                className={`type-card ${form.claim_type === t.id ? 'sel' : ''}`}
                onClick={() => set({ claim_type: t.id, documents: [], estimate: [] })}>
                <div className="e">{t.emoji}</div>
                <div className="l">{t.label}</div>
                <div className="h">{t.hint}</div>
              </button>
            ))}
          </div>
          <div className="row">
            <div className="field">
              <label>When did it happen?</label>
              <input type="date" max={today} value={form.incident_date}
                onChange={(e) => set({ incident_date: e.target.value })} />
            </div>
          </div>
          <div className="field">
            <label>Tell us what happened <span className="hint">in your own words — a sentence is plenty</span></label>
            <textarea value={form.description} onChange={(e) => set({ description: e.target.value })}
              placeholder="e.g. Reversed into a pole at the mall, rear bumper cracked." />
          </div>
          <div className="muted" style={{ marginTop: 10 }}>
            Tip: report within 7 days — late reports slow the claim down.
          </div>
        </div>
      )}

      {/* Step 1 — declarations */}
      {step === 1 && (
        <div className="card">
          <h2>A few quick questions</h2>
          <p className="sub">Honest answers keep your claim fast. Wrong ones void it.</p>
          <div className="field">
            <label>Did the driver have a valid licence?</label>
            <div className="radio-row">
              {[true, false].map((v) => (
                <button key={String(v)} type="button"
                  className={`radio-pill ${form.declarations.driver_had_valid_licence === v ? 'sel' : ''}`}
                  onClick={() => set({ declarations: { ...form.declarations, driver_had_valid_licence: v } })}>
                  {v ? 'Yes' : 'No'}
                </button>
              ))}
            </div>
          </div>
          <div className="field">
            <label>Was alcohol or any drug involved?</label>
            <div className="radio-row">
              {[false, true].map((v) => (
                <button key={String(v)} type="button"
                  className={`radio-pill ${form.declarations.alcohol_involved === v ? 'sel' : ''}`}
                  onClick={() => set({ declarations: { ...form.declarations, alcohol_involved: v } })}>
                  {v ? 'Yes' : 'No'}
                </button>
              ))}
            </div>
          </div>
          <div className="field">
            <label>Was the car used commercially (taxi, delivery…)?</label>
            <div className="radio-row">
              {[false, true].map((v) => (
                <button key={String(v)} type="button"
                  className={`radio-pill ${form.declarations.commercial_use === v ? 'sel' : ''}`}
                  onClick={() => set({ declarations: { ...form.declarations, commercial_use: v } })}>
                  {v ? 'Yes' : 'No'}
                </button>
              ))}
            </div>
          </div>
          <div className="field">
            <label>What caused the damage?</label>
            <select value={form.declarations.cause}
              onChange={(e) => set({ declarations: { ...form.declarations, cause: e.target.value } })}>
              {CAUSES.map((c) => <option key={c.id} value={c.id}>{c.label}</option>)}
            </select>
          </div>
          {causeExcluded && (
            <div className="callout">
              Heads up: mechanical/electrical breakdown and wear-and-tear aren't covered by
              your policy. You can still file — a claims officer will look at it — but it's
              likely to be rejected.
            </div>
          )}
        </div>
      )}

      {/* Step 2 — garage */}
      {step === 2 && (
        <div className="card">
          <h2>Where should we repair it?</h2>
          <p className="sub">
            <strong>Network garages</strong> repair cashless — you pay only your share.
            Elsewhere, you pay first and we reimburse.
          </p>
          <div className="garage-list">
            {garages.map((g) => (
              <button key={g.garage_id} type="button"
                className={`garage-card ${form.garage_id === g.garage_id ? 'sel' : ''}`}
                onClick={() => set({ garage_id: g.garage_id })}>
                <div>
                  <div className="g-name">{g.name}</div>
                  <div className="g-city">{g.city}</div>
                </div>
                <div className="g-badge">
                  <span className={`chip tone-${g.network ? 'green' : 'gray'}`}>
                    {g.network ? 'Cashless ✓' : 'Reimburse'}
                  </span>
                </div>
              </button>
            ))}
          </div>
        </div>
      )}

      {/* Step 3 — the garage's estimate */}
      {step === 3 && (
        <div className="card">
          <h2>What did the garage quote?</h2>
          {isTheft ? (
            <p className="sub">
              For theft there's no repair to estimate — we settle your car's insured
              value ({inr(policy.idv_inr)}). The FIR and both keys matter most.
            </p>
          ) : (
            <>
              <p className="sub">
                <strong>The garage writes the estimate, you type it in.</strong> Ask your
                garage for the itemised quote and copy it here, line by line — parts and
                labour separately, with the part type so we can apply depreciation correctly.
              </p>
              {form.estimate.map((l, i) => (
                <div className="est-row" key={i}>
                  <input type="text" placeholder="e.g. Rear bumper" value={l.item}
                    onChange={(e) => setLine(i, { item: e.target.value })} />
                  <select value={l.part_type} onChange={(e) => setLine(i, { part_type: e.target.value })}>
                    {PART_TYPES.map((p) => <option key={p} value={p}>{p}</option>)}
                  </select>
                  <input type="number" min="0" placeholder="₹" value={l.amount_inr}
                    onChange={(e) => setLine(i, { amount_inr: e.target.value })} />
                  <button type="button" className="del" onClick={() => delLine(i)}>✕</button>
                </div>
              ))}
              <button type="button" className="btn btn-ghost" style={{ marginTop: 12 }} onClick={addLine}>
                + Add a line
              </button>
              {estimateTotal > 0 && (
                <div className="muted" style={{ marginTop: 10 }}>
                  Garage's quote so far: {inr(estimateTotal)}. Depreciation and your ₹1,000
                  deductible decide what we pay — you'll see the exact math on the next screen.
                </div>
              )}
              <div className="callout" style={{ marginTop: 16 }}>
                Don't have the quote yet? Continue anyway — file today to start the clock,
                and add the estimate later. We'll still show you where your claim stands.
              </div>
            </>
          )}
        </div>
      )}

      {/* Step 4 — documents + photos */}
      {step === 4 && (
        <div className="card">
          <h2>Documents & photos</h2>
          <p className="sub">
            Tick what you already have. After filing, upload the actual documents (photo or
            PDF) from your claim page — for the repair estimate, ask the garage for its
            written quote; ops checks your payout against it.
          </p>
          <div className="checklist">
            {docList.map((d) => (
              <label key={d} className={`check-item ${form.documents.includes(d) ? 'on' : ''}`}>
                <input type="checkbox" checked={form.documents.includes(d)} onChange={() => toggleDoc(d)} />
                {DOC_LABELS[d]}
                {d === 'REPAIR_ESTIMATE' && !isTheft && (
                  <span className="hint"> — the quote you typed on the previous screen</span>
                )}
              </label>
            ))}
          </div>
          <label className={`photo-drop ${form.photos.length ? 'has' : ''}`}>
            <input type="file" accept="image/*" multiple style={{ display: 'none' }}
              onChange={(e) => set({ photos: [...form.photos, ...e.target.files] })} />
            <div className="success-emoji">📸</div>
            {form.photos.length === 0
              ? <>Add photos of the damage — <strong>required</strong>. Tap to choose.</>
              : <>{form.photos.length} photo{form.photos.length > 1 ? 's' : ''} attached — tap to add more</>}
          </label>
          {form.photos.length > 0 && (
            <div className="photo-previews">
              {form.photos.map((f, i) => (
                <img key={i} src={URL.createObjectURL(f)} alt={f.name} />
              ))}
              <span className="count">These count as your PHOTOS document</span>
            </div>
          )}
          <div className="callout info" style={{ marginTop: 16 }}>
            Ready to file. You'll see your payout estimate and status the moment you submit —
            no waiting to hear back.
          </div>
          {error && <div className="error-box">{error}</div>}
          <div className="btn-row">
            <button className="btn btn-primary" onClick={submit} disabled={busy}>
              {busy ? 'Filing…' : 'File my claim'}
            </button>
          </div>
        </div>
      )}

      {step < 4 && (
        <div className="btn-row">
          {step > 0 && <button className="btn btn-quiet" onClick={back}>← Back</button>}
          <div className="spacer" />
          <button className="btn btn-primary" onClick={next} disabled={!canNext()}>Continue</button>
        </div>
      )}
    </>
  )
}
