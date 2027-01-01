export function EmptyState({ title, description, action }) {
  return (
    <div className="text-center py-4 px-3 border rounded-3 bg-white">
      <h2 className="h6 fw-semibold mb-1">{title}</h2>
      {description && <p className="small text-secondary mb-3">{description}</p>}
      {action}
    </div>
  )
}
