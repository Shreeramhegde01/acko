import { STATUS_META } from '../format.js'

/** A customer withdrawal lands in REJECTED by design (NCB kept, nothing paid),
 *  but ops should see it for what it is — a customer choice, not a rejection. */
export default function StatusChip({ status, withdrawn }) {
  if (status === 'REJECTED' && withdrawn) {
    return <span className="chip tone-gray">withdrawn by customer</span>
  }
  const meta = STATUS_META[status] || { label: status, tone: 'gray' }
  return <span className={`chip tone-${meta.tone}`}>{meta.label}</span>
}
