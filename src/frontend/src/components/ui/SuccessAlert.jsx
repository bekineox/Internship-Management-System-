export function SuccessAlert({ message, onDismiss }) {
  if (!message) return null
  return (
    <div
      className="alert alert-success d-flex align-items-center justify-content-between gap-2"
      role="status"
      aria-live="polite"
    >
      <span>{message}</span>
      {onDismiss && (
        <button type="button" className="btn-close" aria-label="Dismiss" onClick={onDismiss} />
      )}
    </div>
  )
}
