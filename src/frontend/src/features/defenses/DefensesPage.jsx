import { useCallback, useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'

import { useAuth } from '../../auth/useAuth.js'
import {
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
import { getApiErrorMessage, getFieldErrors } from '../../services/api.js'
import {
  cancelDefense,
  completeDefense,
  listDefenses,
  scheduleDefense,
} from '../../services/imsApi.js'
import { ROLES } from '../../utils/constants.js'
import { formatDateTime, placementLabel, toAddisIsoString } from '../../utils/format.js'

export default function DefensesPage() {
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

  const isCoordinator = user?.role === ROLES.COORDINATOR
  const { placements } = usePlacementOptions()
  const officialPlacements = placements.filter((p) => p.status === 'OFFICIAL')

  // Schedule form
  const [scheduleForm, setScheduleForm] = useState({
    placement: searchParams.get('placement') || '',
    scheduled_at: '',
    venue: '',
    notes: '',
  })
  const [scheduling, setScheduling] = useState(false)

  // Outcome & cancel forms keyed by defense id
  const [outcomeDrafts, setOutcomeDrafts] = useState({})
  const [cancelDrafts, setCancelDrafts] = useState({})
  const [busyId, setBusyId] = useState(null)
  const [refreshKey, setRefreshKey] = useState(0)

  const activeSchedulePlacement =
    scheduleForm.placement || (officialPlacements[0] ? String(officialPlacements[0].id) : '')

  const loadDefenses = useCallback(() => {
    setLoading(true)
    setRefreshKey((k) => k + 1)
  }, [])

  useEffect(() => {
    let active = true
    listDefenses({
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
        if (active) setError(getApiErrorMessage(err, 'Unable to load defenses.'))
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [page, placementFilter, statusFilter, refreshKey])

  const handleSchedule = async (event) => {
    event.preventDefault()
    setError('')
    setFieldErrors({})
    setNotice('')

    if (!activeSchedulePlacement || !scheduleForm.scheduled_at || !scheduleForm.venue.trim()) {
      setError('Select a placement, date/time, and venue to schedule a defense.')
      return
    }

    setScheduling(true)
    try {
      await scheduleDefense(activeSchedulePlacement, {
        scheduled_at: toAddisIsoString(scheduleForm.scheduled_at),
        venue: scheduleForm.venue.trim(),
        notes: scheduleForm.notes.trim(),
      })
      setScheduleForm((prev) => ({ ...prev, scheduled_at: '', venue: '', notes: '' }))
      setNotice('Defense scheduled. Student and active advisor have been notified.')
      await loadDefenses()
    } catch (err) {
      setFieldErrors(getFieldErrors(err))
      setError(getApiErrorMessage(err, 'Unable to schedule defense.'))
    } finally {
      setScheduling(false)
    }
  }

  const handleComplete = async (defense) => {
    const draft = outcomeDrafts[defense.id] || { outcome: 'PASSED', notes: '' }
    setBusyId(defense.id)
    setError('')
    setNotice('')
    try {
      const payload = { outcome: draft.outcome }
      if (draft.notes && draft.notes.trim()) {
        payload.notes = draft.notes.trim()
      }
      await completeDefense(defense.id, payload)
      setNotice(`Defense #${defense.id} marked as ${draft.outcome}.`)
      await loadDefenses()
    } catch (err) {
      setError(getApiErrorMessage(err, 'Unable to record defense outcome.'))
    } finally {
      setBusyId(null)
    }
  }

  const handleCancel = async (defense) => {
    setBusyId(defense.id)
    setError('')
    setNotice('')
    try {
      await cancelDefense(defense.id, (cancelDrafts[defense.id] || '').trim())
      setCancelDrafts((prev) => ({ ...prev, [defense.id]: '' }))
      setNotice(`Defense #${defense.id} cancelled. You may now schedule a new attempt.`)
      await loadDefenses()
    } catch (err) {
      setError(getApiErrorMessage(err, 'Unable to cancel defense.'))
    } finally {
      setBusyId(null)
    }
  }

  return (
    <div>
      <PageHeader
        eyebrow="Final presentation"
        title="Defenses"
        subtitle="Schedule internship defenses, record PASSED/FAILED outcomes, cancel attempts for rescheduling, and view preserved attempt history."
      />

      {isCoordinator && officialPlacements.length > 0 && (
        <section className="card shadow-sm mb-4" aria-labelledby="schedule-defense-heading">
          <div className="card-body p-4">
            <h2 id="schedule-defense-heading" className="h6 mb-2">
              Schedule defense
            </h2>
            <p className="small text-secondary mb-3">
              Only one scheduled defense can be open per official placement. Time entered below is
              interpreted in Africa/Addis_Ababa (UTC+3).
            </p>
            <form onSubmit={handleSchedule} noValidate>
              <div className="row g-3">
                <div className="col-md-5">
                  <label htmlFor="def-placement" className="form-label small mb-1">
                    Official placement
                  </label>
                  <select
                    id="def-placement"
                    className={`form-select form-select-sm ${
                      fieldErrors.placement ? 'is-invalid' : ''
                    }`}
                    value={activeSchedulePlacement}
                    onChange={(e) =>
                      setScheduleForm((prev) => ({ ...prev, placement: e.target.value }))
                    }
                    required
                  >
                    {officialPlacements.map((p) => (
                      <option key={p.id} value={p.id}>
                        {placementLabel(p)}
                      </option>
                    ))}
                  </select>
                  <FieldError error={fieldErrors.placement} />
                </div>
                <div className="col-md-3">
                  <label htmlFor="def-datetime" className="form-label small mb-1">
                    Date & time (UTC+3)
                  </label>
                  <input
                    id="def-datetime"
                    type="datetime-local"
                    className={`form-control form-control-sm ${
                      fieldErrors.scheduled_at ? 'is-invalid' : ''
                    }`}
                    value={scheduleForm.scheduled_at}
                    onChange={(e) =>
                      setScheduleForm((prev) => ({ ...prev, scheduled_at: e.target.value }))
                    }
                    required
                  />
                  <FieldError error={fieldErrors.scheduled_at} />
                </div>
                <div className="col-md-4">
                  <label htmlFor="def-venue" className="form-label small mb-1">
                    Venue
                  </label>
                  <input
                    id="def-venue"
                    type="text"
                    maxLength={200}
                    className={`form-control form-control-sm ${
                      fieldErrors.venue ? 'is-invalid' : ''
                    }`}
                    placeholder="e.g., FCSE Seminar Room 204"
                    value={scheduleForm.venue}
                    onChange={(e) =>
                      setScheduleForm((prev) => ({ ...prev, venue: e.target.value }))
                    }
                    required
                  />
                  <FieldError error={fieldErrors.venue} />
                </div>
                <div className="col-md-9">
                  <label htmlFor="def-notes" className="form-label small mb-1">
                    Notes (optional)
                  </label>
                  <input
                    id="def-notes"
                    type="text"
                    maxLength={5000}
                    className="form-control form-control-sm"
                    placeholder="Committee or presentation instructions"
                    value={scheduleForm.notes}
                    onChange={(e) =>
                      setScheduleForm((prev) => ({ ...prev, notes: e.target.value }))
                    }
                  />
                </div>
                <div className="col-md-3 d-flex align-items-end">
                  <button
                    type="submit"
                    className="btn btn-primary btn-sm w-100"
                    disabled={scheduling}
                  >
                    {scheduling ? 'Scheduling…' : 'Schedule defense'}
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
              <label htmlFor="def-placement-filter" className="form-label small mb-1">
                Placement
              </label>
              <select
                id="def-placement-filter"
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
              <label htmlFor="def-status-filter" className="form-label small mb-1">
                Status
              </label>
              <select
                id="def-status-filter"
                className="form-select form-select-sm"
                value={statusFilter}
                onChange={(e) => {
                  setStatusFilter(e.target.value)
                  setPage(1)
                }}
              >
                <option value="">All statuses</option>
                <option value="SCHEDULED">Scheduled</option>
                <option value="COMPLETED">Completed</option>
                <option value="CANCELLED">Cancelled</option>
              </select>
            </div>
          </div>
        </div>
      </div>

      <ErrorAlert message={error} onRetry={loadDefenses} onDismiss={() => setError('')} />
      <SuccessAlert message={notice} onDismiss={() => setNotice('')} />

      {loading ? (
        <LoadingState label="Loading defenses…" />
      ) : items.length === 0 ? (
        <EmptyState
          title="No defenses found"
          description="Scheduled, completed, and cancelled defense attempts appear here."
        />
      ) : (
        <div className="d-flex flex-column gap-3">
          {items.map((defense) => {
            const draft = outcomeDrafts[defense.id] || { outcome: 'PASSED', notes: '' }
            return (
              <article key={defense.id} className="card shadow-sm">
                <div className="card-body p-4">
                  <div className="d-flex flex-wrap justify-content-between align-items-start gap-2 mb-2">
                    <div>
                      <h2 className="h6 mb-1">
                        Defense #{defense.id} · {defense.student?.full_name}{' '}
                        <span className="small text-secondary fw-normal">
                          ({defense.student?.student_number})
                        </span>
                      </h2>
                      <p className="small text-secondary mb-0">
                        Placement #{defense.placement} · {defense.position?.company?.name} ·{' '}
                        {defense.position?.title}
                      </p>
                    </div>
                    <div className="d-flex flex-wrap gap-1">
                      <StatusBadge status={defense.status} />
                      {defense.outcome && <StatusBadge status={defense.outcome} />}
                    </div>
                  </div>

                  <div className="row g-2 small mb-2">
                    <div className="col-sm-4">
                      <span className="text-secondary">Scheduled: </span>
                      <span className="fw-semibold">
                        {defense.scheduled_local_at
                          ? defense.scheduled_local_at.replace('T', ' ').slice(0, 16)
                          : formatDateTime(defense.scheduled_at)}
                      </span>
                    </div>
                    <div className="col-sm-4">
                      <span className="text-secondary">Venue: </span>
                      <span className="fw-semibold">{defense.venue}</span>
                    </div>
                    <div className="col-sm-4">
                      <span className="text-secondary">Scheduled by: </span>
                      <span>{defense.scheduled_by_name || '—'}</span>
                    </div>
                  </div>

                  {defense.notes && (
                    <p className="small mb-2" style={{ whiteSpace: 'pre-wrap' }}>
                      <strong>Notes:</strong> {defense.notes}
                    </p>
                  )}

                  {isCoordinator && defense.status === 'SCHEDULED' && (
                    <div className="inline-panel mt-3">
                      <div className="row g-3">
                        <div className="col-lg-7">
                          <h3 className="h6 small text-uppercase text-secondary mb-2">
                            Record outcome
                          </h3>
                          <div className="row g-2 align-items-end">
                            <div className="col-sm-4">
                              <label
                                htmlFor={`def-outcome-${defense.id}`}
                                className="form-label small mb-1"
                              >
                                Outcome
                              </label>
                              <select
                                id={`def-outcome-${defense.id}`}
                                className="form-select form-select-sm"
                                value={draft.outcome}
                                onChange={(e) =>
                                  setOutcomeDrafts((prev) => ({
                                    ...prev,
                                    [defense.id]: { ...draft, outcome: e.target.value },
                                  }))
                                }
                              >
                                <option value="PASSED">Passed</option>
                                <option value="FAILED">Failed</option>
                              </select>
                            </div>
                            <div className="col-sm-5">
                              <label
                                htmlFor={`def-outcome-notes-${defense.id}`}
                                className="form-label small mb-1"
                              >
                                Notes (optional replacement)
                              </label>
                              <input
                                id={`def-outcome-notes-${defense.id}`}
                                type="text"
                                className="form-control form-control-sm"
                                value={draft.notes}
                                onChange={(e) =>
                                  setOutcomeDrafts((prev) => ({
                                    ...prev,
                                    [defense.id]: { ...draft, notes: e.target.value },
                                  }))
                                }
                              />
                            </div>
                            <div className="col-sm-3">
                              <button
                                type="button"
                                className="btn btn-primary btn-sm w-100"
                                onClick={() => handleComplete(defense)}
                                disabled={busyId === defense.id}
                              >
                                Save outcome
                              </button>
                            </div>
                          </div>
                        </div>

                        <div className="col-lg-5 border-start-lg">
                          <h3 className="h6 small text-uppercase text-secondary mb-2">
                            Cancel scheduled defense
                          </h3>
                          <div className="row g-2 align-items-end">
                            <div className="col-sm-8">
                              <label
                                htmlFor={`def-cancel-reason-${defense.id}`}
                                className="form-label small mb-1"
                              >
                                Reason (optional)
                              </label>
                              <input
                                id={`def-cancel-reason-${defense.id}`}
                                type="text"
                                className="form-control form-control-sm"
                                value={cancelDrafts[defense.id] || ''}
                                onChange={(e) =>
                                  setCancelDrafts((prev) => ({
                                    ...prev,
                                    [defense.id]: e.target.value,
                                  }))
                                }
                              />
                            </div>
                            <div className="col-sm-4">
                              <button
                                type="button"
                                className="btn btn-outline-danger btn-sm w-100"
                                onClick={() => handleCancel(defense)}
                                disabled={busyId === defense.id}
                              >
                                Cancel
                              </button>
                            </div>
                          </div>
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
