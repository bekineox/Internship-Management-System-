import { Link } from 'react-router-dom'

export function StatCard({ label, value, helper, to, tone }) {
  const content = (
    <div className="card stat-card shadow-sm">
      <div className="card-body p-3">
        <div className="small text-secondary mb-1">{label}</div>
        <div
          className={`stat-value ${tone === 'danger' ? 'text-danger' : ''} ${
            tone === 'warn' ? 'text-warning-emphasis' : ''
          }`}
        >
          {value}
        </div>
        {helper && <div className="small text-secondary mt-1">{helper}</div>}
      </div>
    </div>
  )

  if (to) {
    return (
      <Link to={to} className="text-decoration-none text-reset d-block h-100">
        {content}
      </Link>
    )
  }
  return content
}
