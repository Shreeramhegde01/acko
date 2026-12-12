export const inr = (n) =>
  n == null ? '—' : `₹${Number(n).toLocaleString('en-IN')}`

export const dateFmt = (iso) => {
  if (!iso) return '—'
  const d = new Date(iso.length <= 10 ? iso + 'T00:00:00' : iso.replace(' ', 'T'))
  if (isNaN(d)) return iso
  return d.toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' })
}

export const dateTimeFmt = (iso) => {
  if (!iso) return '—'
  const d = new Date(iso.replace(' ', 'T'))
  if (isNaN(d)) return iso
  return d.toLocaleString('en-IN', { day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' })
}

export const STATUS_META = {
  FAST_TRACK_APPROVED: { label: 'Approved', tone: 'green', customer: "You're all set — cashless repair can start at the garage." },
  APPROVED: { label: 'Approved', tone: 'green', customer: 'Your claim is approved.' },
  SETTLED: { label: 'Settled', tone: 'green', customer: 'Payment complete. This claim is closed.' },
  DOCS_PENDING: { label: 'Docs needed', tone: 'amber', customer: 'We need a few documents from you before we can go further.' },
  MANUAL_REVIEW: { label: 'In review', tone: 'blue', customer: 'A claims officer is reviewing your claim. No action needed from you right now.' },
  SENIOR_REVIEW: { label: 'Senior review', tone: 'violet', customer: 'A senior claims officer is looking at this one — it needs extra care.' },
  CUSTOMER_CONFIRMATION_PENDING: { label: 'Your call', tone: 'blue', customer: 'This claim may cost you more in lost no-claim bonus than it pays. Your call — see below.' },
  REJECT_RECOMMENDED: { label: 'Under review', tone: 'red', customer: "We're checking whether this is covered. A claims officer will confirm before anything is decided." },
  REJECTED: { label: 'Not covered', tone: 'red', customer: 'This claim was not covered. Check the reason in your claim history.' },
  AUTO_CLOSED: { label: 'Closed', tone: 'gray', customer: 'We closed this claim automatically because documents were missing. You can still send them.' },
}

export const CLAIM_TYPES = [
  { id: 'accident', label: 'Accident', emoji: '🚗', hint: 'A collision, scrape or bump' },
  { id: 'glass', label: 'Glass', emoji: '🪟', hint: 'Cracked windshield or windows' },
  { id: 'flood', label: 'Flood', emoji: '🌊', hint: 'Water damage from rain or flooding' },
  { id: 'theft', label: 'Theft', emoji: '🔐', hint: 'The car was stolen' },
]

export const DOC_LABELS = {
  RC: 'Registration certificate (RC)',
  DRIVING_LICENCE: 'Driving licence',
  REPAIR_ESTIMATE: "Garage's repair estimate",
  PHOTOS: 'Photos of the damage',
  FIR: 'Police FIR',
  BOTH_KEYS: 'Both car keys',
}

export const PART_TYPES = ['metal', 'plastic', 'glass', 'paint', 'rubber', 'fibreglass', 'labour']

export const CAUSES = [
  { id: 'collision', label: 'A collision or impact' },
  { id: 'fire', label: 'Fire' },
  { id: 'flood', label: 'Flood or natural calamity' },
  { id: 'stone', label: 'A stone or falling object hit the car' },
  { id: 'mechanical_breakdown', label: 'Mechanical or electrical breakdown' },
  { id: 'wear_and_tear', label: 'Wear and tear' },
]

export const EXCLUDED_CAUSES = new Set(['mechanical_breakdown', 'wear_and_tear'])
