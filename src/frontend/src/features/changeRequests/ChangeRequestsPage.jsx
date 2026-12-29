import { useCallback, useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'

import { useAuth } from '../../auth/useAuth.js'
import {
  DocumentDownloadButton,
  EmptyState,
  ErrorAlert,
  FieldError,
  LoadingState,
  PageHeader,
  Pagination,
  StatusBadge,
  SuccessAlert,
} from '../../components/UiPrimitives.jsx'
import { usePlacementOptions } from '../../hooks/usePlacementOptions.js'
import { fetchAllPages, getApiErrorMessage, getFieldErrors } from '../../services/api.js'
import {
  decideChangeRequestCoordinator,
  decideChangeRequestUil,
  listChangeRequests,
  submitChangeRequest,
  withdrawChangeRequest,
} from '../../services/imsApi.js'
import { ROLES } from '../../utils/constants.js'
import { formatBytes, formatDateTime, placementLabel } from '../../utils/format.js'

export default function ChangeRequestsPage() {
  const { user } = useAuth()
  const [searchParams] = useSearchParams()
  const [placementFilter, setPlacementFilter] = useState(searchParams.get('placement') || '')
  const [statusFilter, setStatusFilter] = useState(searchParams.get('status') || '')
  const [page, setPage] = useState(1)
  const [items, setItems] = useState([])
  const [count, setCount] = useState(0)
  const [hasNext, setHasNext] = useState(false)
  const [hasPrev, setHasPrev] = useState(false)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [fieldErrors, setFieldErrors] = useState({})
  const [notice, setNotice] = useState('')

  const isStudent = user?.role === ROLES.STUDENT
  const isCoordinator = user?.role === ROLES.COORDINATOR
  const isUilAdmin = user?.role === ROLES.UIL_ADMIN

  const { placements } = usePlacementOptions()
  const officialPlacements = placements.filter((p) => p.status === 'OFFICIAL')
  const [positions, setPositions] = useState([])

  // Submit form (Student)
  const [submitForm, setSubmitForm] = useState({
    placement: searchParams.get('placement') || '',
    requested_position: '',
    reason: '',
    file: null,
  })
  const [submitting, setSubmitting] = useState(false)

  // Decision drafts keyed by request id
  const [decisionNotes, setDecisionNotes] = useState({})
  const [busyId, setBusyId] = useState(null)
  const [refreshKey, setRefreshKey] = useState(0)

  const activeSubmitPlacement =
    submitForm.placement || (officialPlacements[0] ? String(officialPlacements[0].id) : '')

  useEffect(() => {
    if (!isStudent) return
    let active = true
    fetchAllPages('/positions/', { status: 'ACTIVE' })
      .then(({ results }) => {
        if (active) setPositions(results)
      })
      .catch(() => {
        if (active) setPositions([])
      })
    return () => {
      active = false
    }
  }, [isStudent])

  const loadRequests = useCallback(() => {
    setLoading(true)
    setRefreshKey((k) => k + 1)
  }, [])

  useEffect(() => {
    let active = true
    listChangeRequests({
      page,
      placement: placementFilter,
      status: statusFilter,
    })
      .then((data) => {
        if (!active) return
        setError('')
        setItems(data.results || [])
        setCount(data.count || 0)
        setHasNext(Boolean(data.next))
        setHasPrev(Boolean(data.previous))
      })
      .catch((err) => {
        if (active) setError(getApiErrorMessage(err, 'Unable to load company change requests.'))
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [page, placementFilter, statusFilter, refreshKey])

  const selectedPlacement = officialPlacements.find(
    (p) => String(p.id) === String(activeSubmitPlacement),
  )
  const eligibleTargetPositions = positions.filter(
    (pos) =>
      pos.company?.is_active &&
      pos.available_slots > 0 &&
      (!selectedPlacement || pos.company?.id !== selectedPlacement.position?.company?.id),
  )

  const handleSubmit = async (event) => {
    event.preventDefault()
    setError('')
    setFieldErrors({})
    setNotice('')

    if (!activeSubmitPlacement || !submitForm.requested_position || !submitForm.reason.trim()) {
      setError('Select your placement, target position, and enter a reason.')
      return
    }
    if (!submitForm.file) {
      setFieldErrors({ file: 'Attach the signed appeal document (PDF, JPG, or PNG).' })
      return
    }

    setSubmitting(true)
    try {
      await submitChangeRequest(activeSubmitPlacement, {
        requestedPosition: submitForm.requested_position,
        reason: submitForm.reason.trim(),
        file: submitForm.file,
      })
      setSubmitForm((prev) => ({
        ...prev,
        requested_position: '',
        reason: '',
        file: null,
      }))
      event.target.reset()
      setNotice('Company change request submitted for coordinator review.')
      await loadRequests()
    } catch (err) {
      setFieldErrors(getFieldErrors(err))
      setError(getApiErrorMessage(err, 'Unable to submit change request.'))
    } finally {
      setSubmitting(false)
    }
  }

  const handleCoordinatorDecision = async (reqId, decision) => {
    const note = (decisionNotes[reqId] || '').trim()
    if (decision === 'REJECTED' && !note) {
      setError('A note is required when rejecting a company change request.')
      return
    }
    setBusyId(reqId)
    setError('')
    setNotice('')
    try {
      await decideChangeRequestCoordinator(reqId, { decision, note })
      setNotice(
        decision === 'APPROVED'
          ? `Change request #${reqId} approved and forwarded to UIL Admin.`
          : `Change request #${reqId} rejected.`,
      )
      await loadRequests()
    } catch (err) {
      setError(getApiErrorMessage(err, 'Unable to record coordinator decision.'))
    } finally {
      setBusyId(null)
    }
  }

  const handleUilDecision = async (reqId, decision) => {
    const note = (decisionNotes[reqId] || '').trim()
    if (decision === 'REJECTED' && !note) {
      setError('A note is required when rejecting a company change request.')
      return
    }
    setBusyId(reqId)
    setError('')
    setNotice('')
    try {
      await decideChangeRequestUil(reqId, { decision, note })
      setNotice(
        decision === 'APPROVED'
          ? `Change request #${reqId} approved. Old placement was cancelled and the replacement placement is now official.`
          : `Change request #${reqId} rejected. The original placement stays active.`,
      )
      await loadRequests()
    } catch (err) {
      setError(getApiErrorMessage(err, 'Unable to record UIL decision.'))
    } finally {
      setBusyId(null)
    }
  }

  const handleWithdraw = async (reqId) => {
    setBusyId(reqId)
    setError('')
    setNotice('')
    try {
      await withdrawChangeRequest(reqId)
      setNotice(`Change request #${reqId} withdrawn. Your current placement remains active.`)
      await loadRequests()
    } catch (err) {
      setError(getApiErrorMessage(err, 'Unable to withdraw change request.'))
    } finally {
      setBusyId(null)
    }
  }

  return (
    <div>
      <PageHeader
        eyebrow="Placement appeals"
        title="Company Change Requests"
        subtitle="Two-stage transfer workflow: student submits appeal document, department coordinator approves, and UIL Admin executes final approval."
      />

      {isStudent && officialPlacements.length > 0 && (
        <section className="card shadow-sm mb-4" aria-labelledby="submit-change-heading">
          <div className="card-body p-4">
            <h2 id="submit-change-heading" className="h6 mb-2">
              Submit company change request
            </h2>
            <p className="small text-secondary mb-3">
              Upload the written appeal document (PDF, JPG, or PNG, max 5 MB). Only one open request
              is allowed per official placement.
            </p>
            <form onSubmit={handleSubmit} noValidate>
              <div className="row g-3">
                <div className="col-md-6">
                  <label htmlFor="cr-placement" className="form-label small mb-1">
                    Current official placement
                  </label>
                  <select
                    id="cr-placement"
                    className={`form-select form-select-sm ${
                      fieldErrors.placement ? 'is-invalid' : ''
                    }`}
                    value={activeSubmitPlacement}
                    onChange={(e) =>
                      setSubmitForm((prev) => ({
                        ...prev,
                        placement: e.target.value,
                        requested_position: '',
                      }))
                    }
                    required
                  >
                    {officialPlacements.map((p) => (
                      <option key={p.id} value={p.id}>
                        {placementLabel(p)}
                      </option>
                    ))}
                  </select>
                  <FieldError error={fieldErrors.placement || fieldErrors.status} />
                </div>
                <div className="col-md-6">
                  <label htmlFor="cr-target-pos" className="form-label small mb-1">
                    Requested target position
                  </label>
                  <select
                    id="cr-target-pos"
                    className={`form-select form-select-sm ${
                      fieldErrors.requested_position ? 'is-invalid' : ''
                    }`}
                    value={submitForm.requested_position}
                    onChange={(e) =>
                      setSubmitForm((prev) => ({ ...prev, requested_position: e.target.value }))
                    }
                    required
                  >
                    <option value="">Select position at another company…</option>
                    {eligibleTargetPositions.map((pos) => (
                      <option key={pos.id} value={pos.id}>
                        {pos.title} — {pos.company?.name} ({pos.available_slots} slot(s) free)
                      </option>
                    ))}
                  </select>
                  <FieldError error={fieldErrors.requested_position} />
                </div>
                <div className="col-md-7">
                  <label htmlFor="cr-reason" className="form-label small mb-1">
                    Reason for change
                  </label>
                  <textarea
                    id="cr-reason"
                    rows={2}
                    maxLength={2000}
                    className={`form-control form-control-sm ${
                      fieldErrors.reason ? 'is-invalid' : ''
                    }`}
                    value={submitForm.reason}
                    onChange={(e) =>
                      setSubmitForm((prev) => ({ ...prev, reason: e.target.value }))
                    }
                    required
                  />
                  <FieldError error={fieldErrors.reason} />
                </div>
                <div className="col-md-5">
                  <label htmlFor="cr-file" className="form-label small mb-1">
                    Signed appeal document (PDF/JPG/PNG)
                  </label>
                  <input
                    id="cr-file"
                    type="file"
                    accept=".pdf,.jpg,.jpeg,.png,application/pdf,image/jpeg,image/png"
                    className={`form-control form-control-sm ${
                      fieldErrors.file ? 'is-invalid' : ''
                    }`}
                    onChange={(e) =>
                      setSubmitForm((prev) => ({ ...prev, file: e.target.files?.[0] || null }))
                    }
                    required
                  />
                  <FieldError error={fieldErrors.file} />
                </div>
                <div className="col-12">
                  <button type="submit" className="btn btn-primary btn-sm" disabled={submitting}>
                    {submitting ? 'Submitting…' : 'Submit change request'}
                  </button>
                </div>
              </div>
            </form>
          </div>
        </section>
      )}

      {/* Filters */}
      <div className="card shadow-sm mb-3">
        <div className="card-body py-3">
          <div className="row g-2 align-items-end">
            <div className="col-md-5">
              <label htmlFor="cr-placement-filter" className="form-label small mb-1">
                Placement
              </label>
              <select
                id="cr-placement-filter"
                className="form-select form-select-sm"
                value={placementFilter}
                onChange={(e) => {
                  setPlacementFilter(e.target.value)
                  setPage(1)
                }}
              >
                <option value="">All scoped placements</option>
                {placements.map((p) => (
                  <option key={p.id} value={p.id}>
                    {placementLabel(p)}
                  </option>
                ))}
              </select>
            </div>
            <div className="col-sm-4 col-md-3">
              <label htmlFor="cr-status-filter" className="form-label small mb-1">
                Status
              </label>
              <select
                id="cr-status-filter"
                className="form-select form-select-sm"
                value={statusFilter}
                onChange={(e) => {
                  setStatusFilter(e.target.value)
                  setPage(1)
                }}
              >
                <option value="">All statuses</option>
                <option value="PENDING">Pending coordinator</option>
                <option value="AWAITING_UIL">Awaiting UIL</option>
                <option value="APPROVED">Approved</option>
                <option value="REJECTED">Rejected</option>
                <option value="WITHDRAWN">Withdrawn</option>
              </select>
            </div>
          </div>
        </div>
      </div>

      <ErrorAlert message={error} onRetry={loadRequests} onDismiss={() => setError('')} />
      <SuccessAlert message={notice} onDismiss={() => setNotice('')} />

      {loading ? (
        <LoadingState label="Loading change requests…" />
      ) : items.length === 0 ? (
        <EmptyState
          title="No company change requests found"
          description="Submitted appeals and their approval history appear here."
        />
      ) : (
        <div className="d-flex flex-column gap-3">
          {items.map((req) => {
            const isOpen = ['PENDING', 'AWAITING_UIL'].includes(req.status)
            return (
              <article key={req.id} className="card shadow-sm">
                <div className="card-body p-4">
                  <div className="d-flex flex-wrap justify-content-between align-items-start gap-2 mb-2">
                    <div>
                      <h2 className="h6 mb-1">
                        Request #{req.id} · {req.student?.full_name}{' '}
                        <span className="small text-secondary fw-normal">
                          ({req.student?.student_number}) · Placement #{req.placement}
                        </span>
                      </h2>
                      <p className="small text-secondary mb-0">
                        From <strong>{req.current_position?.company?.name}</strong> (
                        {req.current_position?.title}) → To{' '}
                        <strong>{req.requested_position?.company?.name}</strong> (
                        {req.requested_position?.title})
                      </p>
                    </div>
                    <StatusBadge status={req.status} />
                  </div>

                  <p className="small mb-2">
                    <strong>Reason:</strong> {req.reason}
                  </p>

                  <div className="row g-2 small mb-3">
                    <div className="col-md-6">
                      <div className="inline-panel py-2 px-3 h-100">
                        <div className="fw-semibold mb-1">
                          Coordinator decision:{' '}
                          <StatusBadge status={req.coordinator_decision} />
                        </div>
                        {req.coordinator_decided_by_name && (
                          <div className="text-secondary">
                            {req.coordinator_decided_by_name} ·{' '}
                            {formatDateTime(req.coordinator_decided_at)}
                          </div>
                        )}
                        {req.coordinator_note && <div className="mt-1">{req.coordinator_note}</div>}
                      </div>
                    </div>
                    <div className="col-md-6">
                      <div className="inline-panel py-2 px-3 h-100">
                        <div className="fw-semibold mb-1">
                          UIL decision: <StatusBadge status={req.uil_decision} />
                        </div>
                        {req.uil_decided_by_name && (
                          <div className="text-secondary">
                            {req.uil_decided_by_name} · {formatDateTime(req.uil_decided_at)}
                          </div>
                        )}
                        {req.uil_note && <div className="mt-1">{req.uil_note}</div>}
                      </div>
                    </div>
                  </div>

                  <div className="d-flex flex-wrap align-items-center justify-content-between gap-2 pt-2 border-top small">
                    <div>
                      <strong>Appeal document:</strong>{' '}
                      {req.appeal_document?.original_filename || 'appeal-document'}{' '}
                      <span className="text-secondary">
                        ({formatBytes(req.appeal_document?.size_bytes)})
                      </span>
                    </div>
                    <div className="d-flex flex-wrap gap-2">
                      {req.appeal_document?.id && (
                        <DocumentDownloadButton
                          documentId={req.appeal_document.id}
                          filename={req.appeal_document.original_filename || `appeal-${req.id}`}
                          label="Download appeal"
                          onError={setError}
                        />
                      )}
                      {isStudent && isOpen && (
                        <button
                          type="button"
                          className="btn btn-outline-danger btn-sm"
                          onClick={() => handleWithdraw(req.id)}
                          disabled={busyId === req.id}
                        >
                          {busyId === req.id ? 'Withdrawing…' : 'Withdraw request'}
                        </button>
                      )}
                    </div>
                  </div>

                  {isCoordinator && req.status === 'PENDING' && (
                    <div className="inline-panel mt-3">
                      <div className="row g-2 align-items-end">
                        <div className="col-md-7">
                          <label
                            htmlFor={`cr-coord-note-${req.id}`}
                            className="form-label small mb-1"
                          >
                            Decision note (required to reject)
                          </label>
                          <input
                            id={`cr-coord-note-${req.id}`}
                            type="text"
                            className="form-control form-control-sm"
                            maxLength={2000}
                            value={decisionNotes[req.id] || ''}
                            onChange={(e) =>
                              setDecisionNotes((prev) => ({ ...prev, [req.id]: e.target.value }))
                            }
                          />
                        </div>
                        <div className="col-md-5 d-flex gap-2">
                          <button
                            type="button"
                            className="btn btn-primary btn-sm"
                            onClick={() => handleCoordinatorDecision(req.id, 'APPROVED')}
                            disabled={busyId === req.id}
                          >
                            Approve → UIL
                          </button>
                          <button
                            type="button"
                            className="btn btn-outline-danger btn-sm"
                            onClick={() => handleCoordinatorDecision(req.id, 'REJECTED')}
                            disabled={busyId === req.id}
                          >
                            Reject
                          </button>
                        </div>
                      </div>
                    </div>
                  )}

                  {isUilAdmin && req.status === 'AWAITING_UIL' && (
                    <div className="inline-panel mt-3">
                      <p className="small text-secondary mb-2">
                        Approving atomically cancels the old placement/application, preserves its
                        history, creates the new official placement, and carries over the advisor if
                        still active in the department.
                      </p>
                      <div className="row g-2 align-items-end">
                        <div className="col-md-7">
                          <label
                            htmlFor={`cr-uil-note-${req.id}`}
                            className="form-label small mb-1"
                          >
                            UIL decision note (required to reject)
                          </label>
                          <input
                            id={`cr-uil-note-${req.id}`}
                            type="text"
                            className="form-control form-control-sm"
                            maxLength={2000}
                            value={decisionNotes[req.id] || ''}
                            onChange={(e) =>
                              setDecisionNotes((prev) => ({ ...prev, [req.id]: e.target.value }))
                            }
                          />
                        </div>
                        <div className="col-md-5 d-flex gap-2">
                          <button
                            type="button"
                            className="btn btn-primary btn-sm"
                            onClick={() => handleUilDecision(req.id, 'APPROVED')}
                            disabled={busyId === req.id}
                          >
                            Approve & transfer
                          </button>
                          <button
                            type="button"
                            className="btn btn-outline-danger btn-sm"
                            onClick={() => handleUilDecision(req.id, 'REJECTED')}
                            disabled={busyId === req.id}
                          >
                            Reject
                          </button>
                        </div>
                      </div>
                    </div>
                  )}
                </div>
              </article>
            )
          })}
        </div>
      )}

      <Pagination
        page={page}
        count={count}
        hasNext={hasNext}
        hasPrev={hasPrev}
        onPageChange={setPage}
      />
    </div>
  )
}
