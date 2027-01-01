export function LoadingState({ label = 'Loading…' }) {
  return (
    <div className="d-flex align-items-center gap-2 py-4 text-secondary" role="status">
      <span className="spinner-border spinner-border-sm" aria-hidden="true" />
      <span>{label}</span>
    </div>
  )
}
