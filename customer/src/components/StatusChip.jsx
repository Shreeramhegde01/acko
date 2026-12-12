import { STATUS_META } from '../format.js'

export const WITHDRAWN_META = {
  label: 'Withdrawn',
  tone: 'gray',
  customer:
    'You withdrew this claim and kept your no-claim bonus — nothing was paid, nothing was denied. ' +
    'Changed your mind? Upload a document or photo anytime and we pick it right back up.',
}

/** A customer withdrawal closes softly (AUTO_CLOSED) — never REJECTED — so it
 *  reads as their own choice, not a denial on their record. */
export default function StatusChip({ status, withdrawn }) {
  if (withdrawn && (status === 'REJECTED' || status === 'AUTO_CLOSED')) {
    return <span className={`chip tone-${WITHDRAWN_META.tone}`}>{WITHDRAWN_META.label}</span>
  }
  const meta = STATUS_META[status] || { label: status, tone: 'gray' }
  return <span className={`chip tone-${meta.tone}`}>{meta.label}</span>
}
