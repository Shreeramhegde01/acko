export const inr = (n) => (n == null ? '—' : `₹${Number(n).toLocaleString('en-IN')}`)

export const dateFmt = (iso) => {
  if (!iso) return '—'
  const d = new Date(iso.length <= 10 ? iso + 'T00:00:00' : iso.replace(' ', 'T'))
  return isNaN(d) ? iso : d.toLocaleDateString('en-IN', { day: 'numeric', month: 'short' })
}

export const dateTimeFmt = (iso) => {
  if (!iso) return '—'
  const d = new Date(iso.replace(' ', 'T'))
  return isNaN(d) ? iso : d.toLocaleString('en-IN', { day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' })
}

export const hoursSince = (iso, now = new Date()) => {
  if (!iso) return null
  const d = new Date(iso.replace(' ', 'T'))
  if (isNaN(d)) return null
  return Math.floor((now - d) / 3600000)
}

export const STATUS_META = {
  FAST_TRACK_APPROVED: { label: 'Fast-tracked', tone: 'green' },
  APPROVED: { label: 'Approved', tone: 'green' },
  SETTLED: { label: 'Settled', tone: 'green' },
  DOCS_PENDING: { label: 'Docs pending', tone: 'amber' },
  MANUAL_REVIEW: { label: 'Manual review', tone: 'blue' },
  SENIOR_REVIEW: { label: 'Senior review', tone: 'violet' },
  CUSTOMER_CONFIRMATION_PENDING: { label: 'NCB decision', tone: 'blue' },
  REJECT_RECOMMENDED: { label: 'Reject rec.', tone: 'red' },
  REJECTED: { label: 'Rejected', tone: 'red' },
  AUTO_CLOSED: { label: 'Auto-closed', tone: 'gray' },
}

export const ALL_FLAGS = [
  'EARLY_CLAIM', 'LATE_INTIMATION', 'DUPLICATE_SUSPECTED', 'TOTAL_LOSS_CANDIDATE',
  'HIGH_VALUE', 'ZERO_DEP_EXHAUSTED', 'NCB_ADVISORY', 'POLICY_INACTIVE', 'EXCLUSION',
]

export const FLAG_LABELS = {
  EARLY_CLAIM: 'early claim',
  LATE_INTIMATION: 'late intimation',
  DUPLICATE_SUSPECTED: 'duplicate suspected',
  TOTAL_LOSS_CANDIDATE: 'total-loss candidate',
  HIGH_VALUE: 'high value',
  ZERO_DEP_EXHAUSTED: 'zero-dep exhausted',
  NCB_ADVISORY: 'NCB advisory',
  POLICY_INACTIVE: 'policy inactive',
  EXCLUSION: 'exclusion',
}

export const OPS_STATUSES = [
  'DOCS_PENDING', 'MANUAL_REVIEW', 'SENIOR_REVIEW', 'CUSTOMER_CONFIRMATION_PENDING',
  'REJECT_RECOMMENDED', 'FAST_TRACK_APPROVED', 'APPROVED', 'SETTLED', 'REJECTED', 'AUTO_CLOSED',
]

/** Risk signals an ops person actually scans for, computed client-side. */
export function slaRisk(claim, now = new Date()) {
  const hrs = hoursSince(claim.status_updated_at, now)
  if (hrs == null) return null
  if (claim.status === 'DOCS_PENDING') {
    if ((claim.reminders_sent || 0) >= 3 && hrs > 360) return { tone: 'red', label: 'auto-close due' }
    return { tone: (claim.reminders_sent || 0) > 0 ? 'amber' : null,
             label: `${claim.reminders_sent || 0}/3 reminders` }
  }
  if ((claim.status === 'MANUAL_REVIEW' || claim.status === 'SENIOR_REVIEW')) {
    if (hrs > 48) return { tone: 'red', label: `SLA breached ${hrs - 48}h ago` }
    if (hrs > 36) return { tone: 'amber', label: `${48 - hrs}h to SLA` }
  }
  return null
}
