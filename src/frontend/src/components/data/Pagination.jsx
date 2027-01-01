export function Pagination({ page, count, pageSize = 20, hasNext, hasPrev, onPageChange }) {
  const totalPages = Math.max(1, Math.ceil((count || 0) / pageSize))
  if (!count && !hasNext && !hasPrev) return null
  return (
    <nav
      aria-label="Pagination"
      className="d-flex flex-wrap align-items-center justify-content-between gap-2 mt-3"
    >
      <span className="small text-secondary">
        Showing page <strong>{page}</strong> of <strong>{totalPages}</strong> ({count} total)
      </span>
      <div className="btn-group btn-group-sm" role="group">
        <button
          type="button"
          className="btn btn-outline-secondary"
          disabled={!hasPrev && page <= 1}
          onClick={() => onPageChange(page - 1)}
        >
          Previous
        </button>
        <button
          type="button"
          className="btn btn-outline-secondary"
          disabled={!hasNext && page >= totalPages}
          onClick={() => onPageChange(page + 1)}
        >
          Next
        </button>
      </div>
    </nav>
  )
}
