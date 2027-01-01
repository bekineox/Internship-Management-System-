import { STATUS_TONES } from '../../utils/constants.js'
import { humanizeCode } from '../../utils/format.js'

export function StatusBadge({ status, label, tone }) {
  const resolvedTone = tone || STATUS_TONES[status] || 'neutral'
  return (
    <span className={`status-pill status-pill--${resolvedTone}`}>
      {label || humanizeCode(status)}
    </span>
  )
}
