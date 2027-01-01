export function ErrorAlert({ message, onRetry, onDismiss }) {
  if (!message) return null
  return (
    <div
      className="alert alert-danger d-flex flex-wrap align-items-center justify-content-between gap-2"
      role="alert"
    >
      <span>{message}</span>
      <div className="d-flex gap-2">
        {onRetry && (
          <button type="button" className="btn btn-outline-danger btn-sm" onClick={onRetry}>
            Retry
          </button>
        )}
        {onDismiss && (
          <button type="button" className="btn-close" aria-label="Dismiss" onClick={onDismiss} />
        )}
      </div>
    </div>
  )
}
