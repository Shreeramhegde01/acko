import { STATUS_META } from '../format.js'

/** A customer withdrawal closes softly as AUTO_CLOSED (NCB kept, nothing paid)
 *  but ops should see it for what it is — a customer choice, never a denial. */
export default function StatusChip({ status, withdrawn }) {
  if (withdrawn && (status === 'REJECTED' || status === 'AUTO_CLOSED')) {
    return <span className="chip tone-gray">withdrawn by customer</span>
  }
  const meta = STATUS_META[status] || { label: status, tone: 'gray' }
  return <span className={`chip tone-${meta.tone}`}>{meta.label}</span>
}
