import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'

import { fetchHealth } from '../../services/api.js'

const STATUS_COPY = {
  loading: { label: 'Checking service…', className: 'status-pill status-pill--neutral' },
  online: { label: 'Service online', className: 'status-pill status-pill--ok' },
  offline: { label: 'Service unreachable', className: 'status-pill status-pill--offline' },
}

export default function HomePage() {
  const [status, setStatus] = useState('loading')
  const [version, setVersion] = useState('')

  const checkHealth = useCallback(async () => {
    setStatus('loading')
    try {
      const data = await fetchHealth()
      setStatus('online')
      setVersion(data.version || '')
    } catch {
      setStatus('offline')
      setVersion('')
    }
  }, [])

  useEffect(() => {
    let active = true
    fetchHealth()
      .then((data) => {
        if (!active) return
        setStatus('online')
        setVersion(data.version || '')
      })
      .catch(() => {
        if (active) setStatus('offline')
      })
    return () => {
      active = false
    }
  }, [])

  const statusCopy = STATUS_COPY[status]

  return (
    <div className="row g-4 align-items-center">
      <div className="col-lg-7">
        <p className="eyebrow mb-2">Arba Minch University · FCSE</p>
        <h1 className="display-6 fw-semibold mb-3">Internship Management System</h1>
        <p className="lead text-secondary mb-4">
          One workspace for students, department coordinators, academic advisors, company
          supervisors, and the University–Industry Linkage office to manage internships from
          eligibility through completion.
        </p>
        <div className="d-flex flex-wrap gap-2 mb-3">
          <Link to="/login" className="btn btn-primary">
            Sign in to workspace
          </Link>
        </div>
        <div className="alert alert-light border mb-0" role="note">
          <strong>Session-secured portal.</strong> Accounts are provisioned by your department
          coordinator or UIL office. First-time logins must replace their temporary password.
        </div>
      </div>

      <div className="col-lg-5">
        <section className="card shadow-sm" aria-labelledby="service-status-heading">
          <div className="card-body p-4">
            <h2 id="service-status-heading" className="h5 card-title mb-3">
              System status
            </h2>
            <p className="mb-3">
              <span className={statusCopy.className} role="status" aria-live="polite">
                {statusCopy.label}
              </span>
            </p>
            <dl className="row small mb-0">
              <dt className="col-5 text-secondary fw-normal">API version</dt>
              <dd className="col-7 mb-2">{version || '—'}</dd>
              <dt className="col-5 text-secondary fw-normal">Authentication</dt>
              <dd className="col-7 mb-2">Session + CSRF (HTTP-only cookie)</dd>
            </dl>
            <button
              type="button"
              className="btn btn-outline-primary btn-sm mt-3"
              onClick={checkHealth}
              disabled={status === 'loading'}
            >
              Check again
            </button>
          </div>
        </section>
      </div>
    </div>
  )
}
