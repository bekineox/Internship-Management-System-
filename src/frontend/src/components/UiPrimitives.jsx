import { useState } from 'react'
import { Link } from 'react-router-dom'

import { downloadProtectedDocument, getApiErrorMessage } from '../services/api.js'
import { STATUS_TONES } from '../utils/constants.js'
import { humanizeCode } from '../utils/format.js'

export function PageHeader({ eyebrow, title, subtitle, actions }) {
  return (
    <div className="page-header">
      <div>
        {eyebrow && <p className="eyebrow mb-1">{eyebrow}</p>}
        <h1 className="h3 fw-semibold mb-1">{title}</h1>
        {subtitle && <p className="text-secondary mb-0">{subtitle}</p>}
      </div>
      {actions && <div className="d-flex flex-wrap gap-2 align-items-center">{actions}</div>}
    </div>
  )
}

export function StatusBadge({ status, label, tone }) {
  const resolvedTone = tone || STATUS_TONES[status] || 'neutral'
  return (
    <span className={`status-pill status-pill--${resolvedTone}`}>
      {label || humanizeCode(status)}
    </span>
  )
}

export function LoadingState({ label = 'Loading…' }) {
  return (
    <div className="d-flex align-items-center gap-2 py-4 text-secondary" role="status">
      <span className="spinner-border spinner-border-sm" aria-hidden="true" />
      <span>{label}</span>
    </div>
  )
}

export function EmptyState({ title, description, action }) {
  return (
    <div className="text-center py-4 px-3 border rounded-3 bg-white">
      <h2 className="h6 fw-semibold mb-1">{title}</h2>
      {description && <p className="small text-secondary mb-3">{description}</p>}
      {action}
    </div>
  )
}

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

export function FieldError({ error }) {
  if (!error) return null
  return <div className="invalid-feedback d-block">{error}</div>
}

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

export function DocumentDownloadButton({
  documentId,
  filename,
  label = 'Download PDF',
  className = 'btn btn-outline-primary btn-sm',
  onError,
}) {
  const [downloading, setDownloading] = useState(false)
  const [localError, setLocalError] = useState('')

  const handleClick = async () => {
    setDownloading(true)
    setLocalError('')
    try {
      await downloadProtectedDocument(documentId, filename || `document-${documentId}.pdf`)
    } catch (err) {
      const msg = getApiErrorMessage(err, 'Unable to download this document.')
      if (onError) {
        onError(msg)
      } else {
        setLocalError(msg)
      }
    } finally {
      setDownloading(false)
    }
  }

  return (
    <span className="d-inline-flex flex-column align-items-start gap-1">
      <button
        type="button"
        className={className}
        onClick={handleClick}
        disabled={!documentId || downloading}
      >
        {downloading ? 'Downloading…' : label}
      </button>
      {localError && <span className="small text-danger">{localError}</span>}
    </span>
  )
}
