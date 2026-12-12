import { STATUS_META } from '../format.js'

export default function StatusChip({ status }) {
  const meta = STATUS_META[status] || { label: status, tone: 'gray' }
  return <span className={`chip tone-${meta.tone}`}>{meta.label}</span>
}
