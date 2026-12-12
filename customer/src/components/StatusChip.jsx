import { STATUS_META } from '../format.js'

export const WITHDRAWN_META = {
  label: 'Withdrawn',
  tone: 'gray',
  customer: 'You withdrew this claim and kept your no-claim bonus. Nothing was paid.',
}

export default function StatusChip({ status, withdrawn }) {
  if (status === 'REJECTED' && withdrawn) {
    return <span className={`chip tone-${WITHDRAWN_META.tone}`}>{WITHDRAWN_META.label}</span>
  }
  const meta = STATUS_META[status] || { label: status, tone: 'gray' }
  return <span className={`chip tone-${meta.tone}`}>{meta.label}</span>
}
