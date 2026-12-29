import { useCallback, useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'

import { useAuth } from '../../auth/useAuth.js'
import {
  EmptyState,
  ErrorAlert,
  FieldError,
  LoadingState,
  PageHeader,
  StatusBadge,
  SuccessAlert,
} from '../../components/UiPrimitives.jsx'
import { fetchAllPages, getApiErrorMessage, getFieldErrors } from '../../services/api.js'
import {
  assignAdvisor,
  cancelPlacement,
  endorsePlacement,
  getAdvisorAssignments,
  getPlacement,
  setReportDeadline,
} from '../../services/imsApi.js'
import { ROLES } from '../../utils/constants.js'
import { formatDate, formatDateTime } from '../../utils/format.js'

export default function PlacementDetailPage() {
  const { id } = useParams()
  const { user } = useAuth()
  const [placement, setPlacement] = useState(null)
  const [assignments, setAssignments] = useState([])
  const [advisors, setAdvisors] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [fieldErrors, setFieldErrors] = useState({})
  const [refreshKey, setRefreshKey] = useState(0)

  // Advisor assignment form
  const [selectedAdvisorId, setSelectedAdvisorId] = useState('')
  const [advisorReason, setAdvisorReason] = useState('')
  const [assigning, setAssigning] = useState(false)

  // Report deadline form
  const [deadlineInput, setDeadlineInput] = useState('')
  const [savingDeadline, setSavingDeadline] = useState(false)

  // Cancel placement form
  const [cancelReason, setCancelReason] = useState('')
  const [cancelling, setCancelling] = useState(false)

  // Endorse state
  const [endorsing, setEndorsing] = useState(false)

  const isCoordinator = user?.role === ROLES.COORDINATOR
  const isUilAdmin = user?.role === ROLES.UIL_ADMIN
  const isSupervisor = user?.role === ROLES.SUPERVISOR

  const loadData = useCallback(() => {
    setLoading(true)
    setRefreshKey((k) => k + 1)
  }, [])

  useEffect(() => {
    let active = true
    Promise.all([getPlacement(id), getAdvisorAssignments(id, { page_size: 100 })])
      .then(([placementData, historyData]) => {
        if (!active) return
        setError('')
        setPlacement(placementData)
        setAssignments(historyData.results || [])
        setDeadlineInput(placementData.report_deadline || '')
      })
      .catch((err) => {
        if (!active) return
        setError(getApiErrorMessage(err, 'Unable to load placement details.'))
        setPlacement(null)
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [id, refreshKey])

  useEffect(() => {
    if (!isCoordinator) return
    let active = true
    fetchAllPages('/users/', { role: 'ADVISOR', is_active: true })
      .then(({ results }) => {
        if (!active) return
        setAdvisors(results.filter((u) => u.profile?.kind === 'advisor' && u.profile?.id))
      })
      .catch(() => {
        if (active) setAdvisors([])
      })
    return () => {
      active = false
    }
  }, [isCoordinator])

  const handleAssignAdvisor = async (event) => {
    event.preventDefault()
    setError('')
    setFieldErrors({})
    setNotice('')

    if (!selectedAdvisorId) {
      setFieldErrors({ advisor: 'Select an advisor to assign.' })
      return
    }
    setAssigning(true)
    try {
      const updated = await assignAdvisor(id, {
        advisor: Number(selectedAdvisorId),
        reason: advisorReason.trim(),
      })
      setPlacement(updated)
      setSelectedAdvisorId('')
      setAdvisorReason('')
      const historyData = await getAdvisorAssignments(id, { page_size: 100 })
      setAssignments(historyData.results || [])
      setNotice('Advisor assignment saved.')
    } catch (err) {
      setFieldErrors(getFieldErrors(err))
      setError(getApiErrorMessage(err, 'Unable to assign advisor.'))
    } finally {
      setAssigning(false)
    }
  }

  const handleSaveDeadline = async (event) => {
    event.preventDefault()
    setError('')
    setFieldErrors({})
    setNotice('')
    if (!deadlineInput) {
      setFieldErrors({ report_deadline: 'Select a valid report deadline date.' })
      return
    }
    setSavingDeadline(true)
    try {
      const updated = await setReportDeadline(id, deadlineInput)
      setPlacement(updated)
      setNotice('Final report deadline updated.')
    } catch (err) {
      setFieldErrors(getFieldErrors(err))
      setError(getApiErrorMessage(err, 'Unable to update report deadline.'))
    } finally {
      setSavingDeadline(false)
    }
  }

  const handleEndorse = async () => {
    setError('')
    setNotice('')
    setEndorsing(true)
    try {
      const updated = await endorsePlacement(id)
      setPlacement(updated)
      setNotice('Placement endorsed successfully.')
    } catch (err) {
      setError(getApiErrorMessage(err, 'Unable to endorse placement.'))
    } finally {
      setEndorsing(false)
    }
  }

  const handleCancelPlacement = async (event) => {
    event.preventDefault()
    setError('')
    setFieldErrors({})
    setNotice('')
    if (!cancelReason.trim()) {
      setFieldErrors({ reason: 'A cancellation reason is required.' })
      return
    }
    setCancelling(true)
    try {
      const updated = await cancelPlacement(id, cancelReason.trim())
      setPlacement(updated)
      setCancelReason('')
      const historyData = await getAdvisorAssignments(id, { page_size: 100 })
      setAssignments(historyData.results || [])
      setNotice('Placement cancelled and its slot was released.')
    } catch (err) {
      setFieldErrors(getFieldErrors(err))
      setError(getApiErrorMessage(err, 'Unable to cancel placement.'))
    } finally {
      setCancelling(false)
    }
  }

  if (loading) {
    return <LoadingState label="Loading placement…" />
  }

  if (!placement) {
    return (
      <div>
        <ErrorAlert message={error || 'Placement not found.'} onRetry={loadData} />
        <Link to="/placements" className="btn btn-outline-primary btn-sm">
          Back to placements
        </Link>
      </div>
    )
  }

  const hasActiveAdvisor = Boolean(placement.advisor)

  return (
    <div>
      <PageHeader
        eyebrow={`Placement #${placement.id}`}
        title={placement.student?.full_name || 'Placement detail'}
        subtitle={`${placement.position?.title} at ${placement.position?.company?.name}`}
        actions={
          <Link to="/placements" className="btn btn-outline-secondary btn-sm">
            Back to placements
          </Link>
        }
      />

      <ErrorAlert message={error} onDismiss={() => setError('')} />
      <SuccessAlert message={notice} onDismiss={() => setNotice('')} />

      {placement.absence_failure_triggered && (
        <div className="alert alert-danger" role="alert">
          <strong>Absence failure rule active:</strong> Unexcused absences reached the configured
          threshold. Any final grade recorded while active must be <strong>F</strong>.
        </div>
      )}

      <div className="card shadow-sm mb-4">
        <div className="card-body p-4">
          <div className="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-3">
            <h2 className="h5 mb-0">Overview</h2>
            <StatusBadge status={placement.status} />
          </div>

          <dl className="row g-2 small mb-3">
            <dt className="col-sm-3 text-secondary fw-normal">Student number</dt>
            <dd className="col-sm-3 mb-1">{placement.student?.student_number}</dd>
            <dt className="col-sm-3 text-secondary fw-normal">Department / Program</dt>
            <dd className="col-sm-3 mb-1">
              {placement.student?.department?.name} · {placement.student?.program?.name}
            </dd>
            <dt className="col-sm-3 text-secondary fw-normal">Company</dt>
            <dd className="col-sm-3 mb-1">{placement.position?.company?.name}</dd>
            <dt className="col-sm-3 text-secondary fw-normal">Period</dt>
            <dd className="col-sm-3 mb-1">
              {formatDate(placement.start_date)} → {formatDate(placement.end_date)}
            </dd>
            <dt className="col-sm-3 text-secondary fw-normal">Report deadline</dt>
            <dd className="col-sm-3 mb-1">{formatDate(placement.report_deadline)}</dd>
            <dt className="col-sm-3 text-secondary fw-normal">Active advisor</dt>
            <dd className="col-sm-3 mb-1">
              {placement.advisor?.advisor_name || 'Not assigned'}
            </dd>
            <dt className="col-sm-3 text-secondary fw-normal">Verified by</dt>
            <dd className="col-sm-3 mb-1">
              {placement.verified_by_name || '—'} ({formatDateTime(placement.verified_at)})
            </dd>
            <dt className="col-sm-3 text-secondary fw-normal">UIL endorsed by</dt>
            <dd className="col-sm-3 mb-1">
              {placement.uil_endorsed_by_name
                ? `${placement.uil_endorsed_by_name} (${formatDateTime(placement.uil_endorsed_at)})`
                : 'Not endorsed'}
            </dd>
            {placement.completed_at && (
              <>
                <dt className="col-sm-3 text-secondary fw-normal">Completed at</dt>
                <dd className="col-sm-9 mb-1">{formatDateTime(placement.completed_at)}</dd>
              </>
            )}
            {placement.cancelled_at && (
              <>
                <dt className="col-sm-3 text-secondary fw-normal">Cancelled</dt>
                <dd className="col-sm-9 mb-1 text-danger">
                  {formatDateTime(placement.cancelled_at)} — {placement.cancellation_reason}
                </dd>
              </>
            )}
          </dl>

          <div className="d-flex flex-wrap gap-2 pt-2 border-top">
            {isSupervisor ? (
              <>
                <Link
                  to={`/supervisor/log-summary?placement=${placement.id}`}
                  className="btn btn-outline-primary btn-sm"
                >
                  View log summary
                </Link>
                <Link
                  to={`/evaluations?tab=supervisor&placement=${placement.id}`}
                  className="btn btn-primary btn-sm"
                >
                  Supervisor evaluation
                </Link>
              </>
            ) : (
              <>
                <Link
                  to={`/logbooks?tab=entries&placement=${placement.id}`}
                  className="btn btn-outline-primary btn-sm"
                >
                  Logbooks
                </Link>
                <Link
                  to={`/logbooks?tab=attendance&placement=${placement.id}`}
                  className="btn btn-outline-primary btn-sm"
                >
                  Attendance
                </Link>
                <Link
                  to={`/evaluations?tab=midterm&placement=${placement.id}`}
                  className="btn btn-outline-primary btn-sm"
                >
                  Evaluations
                </Link>
                <Link
                  to={`/reports?placement=${placement.id}`}
                  className="btn btn-outline-primary btn-sm"
                >
                  Final report
                </Link>
                <Link
                  to={`/defenses?placement=${placement.id}`}
                  className="btn btn-outline-primary btn-sm"
                >
                  Defenses
                </Link>
                <Link
                  to={`/grades?placement=${placement.id}`}
                  className="btn btn-outline-primary btn-sm"
                >
                  Grade & certificate
                </Link>
                <Link
                  to={`/change-requests?placement=${placement.id}`}
                  className="btn btn-outline-primary btn-sm"
                >
                  Change requests
                </Link>
              </>
            )}
            {isUilAdmin &&
              ['PENDING_ENDORSEMENT', 'OFFICIAL'].includes(placement.status) &&
              !placement.uil_endorsed_at && (
                <button
                  type="button"
                  className="btn btn-primary btn-sm ms-auto"
                  onClick={handleEndorse}
                  disabled={endorsing}
                >
                  {endorsing ? 'Endorsing…' : 'Endorse placement'}
                </button>
              )}
          </div>
        </div>
      </div>

      {/* Advisor Assignment & History */}
      <section className="card shadow-sm mb-4" aria-labelledby="advisor-section-heading">
        <div className="card-body p-4">
          <h2 id="advisor-section-heading" className="h5 mb-3">
            Advisor assignment & history
          </h2>

          {isCoordinator && placement.status === 'OFFICIAL' && (
            <form onSubmit={handleAssignAdvisor} className="inline-panel mb-4" noValidate>
              <h3 className="h6 mb-3">
                {hasActiveAdvisor ? 'Reassign academic advisor' : 'Assign academic advisor'}
              </h3>
              <div className="row g-3 align-items-end">
                <div className="col-md-5">
                  <label htmlFor="assign-advisor-select" className="form-label small mb-1">
                    Department advisor
                  </label>
                  <select
                    id="assign-advisor-select"
                    className={`form-select form-select-sm ${
                      fieldErrors.advisor ? 'is-invalid' : ''
                    }`}
                    value={selectedAdvisorId}
                    onChange={(e) => setSelectedAdvisorId(e.target.value)}
                    required
                  >
                    <option value="">Select advisor…</option>
                    {advisors.map((adv) => (
                      <option key={adv.profile.id} value={adv.profile.id}>
                        {adv.full_name} ({adv.username})
                      </option>
                    ))}
                  </select>
                  <FieldError error={fieldErrors.advisor} />
                </div>
                <div className="col-md-5">
                  <label htmlFor="assign-advisor-reason" className="form-label small mb-1">
                    {hasActiveAdvisor ? 'Reason (required for reassignment)' : 'Reason (optional)'}
                  </label>
                  <input
                    id="assign-advisor-reason"
                    type="text"
                    className={`form-control form-control-sm ${
                      fieldErrors.reason ? 'is-invalid' : ''
                    }`}
                    maxLength={500}
                    value={advisorReason}
                    onChange={(e) => setAdvisorReason(e.target.value)}
                    placeholder="e.g., Faculty workload adjustment"
                  />
                  <FieldError error={fieldErrors.reason} />
                </div>
                <div className="col-md-2">
                  <button
                    type="submit"
                    className="btn btn-primary btn-sm w-100"
                    disabled={assigning}
                  >
                    {assigning ? 'Saving…' : hasActiveAdvisor ? 'Reassign' : 'Assign'}
                  </button>
                </div>
              </div>
              {advisors.length === 0 && (
                <p className="small text-secondary mt-2 mb-0">
                  No active department advisor profiles were returned.
                </p>
              )}
            </form>
          )}

          {assignments.length === 0 ? (
            <EmptyState
              title="No advisor assignments yet"
              description="Assignment history appears here once the coordinator assigns an advisor."
            />
          ) : (
            <div className="table-responsive">
              <table className="table table-sm ims-table mb-0">
                <thead>
                  <tr>
                    <th>Advisor</th>
                    <th>Department</th>
                    <th>Assigned by</th>
                    <th>Assigned at</th>
                    <th>Ended at</th>
                    <th>Reason</th>
                    <th>State</th>
                  </tr>
                </thead>
                <tbody>
                  {assignments.map((row) => (
                    <tr key={row.id}>
                      <td className="fw-semibold">{row.advisor_name}</td>
                      <td className="small">{row.advisor_department}</td>
                      <td className="small">{row.assigned_by_name || '—'}</td>
                      <td className="small">{formatDateTime(row.assigned_at)}</td>
                      <td className="small">{formatDateTime(row.ended_at)}</td>
                      <td className="small">{row.change_reason || '—'}</td>
                      <td>
                        <StatusBadge
                          tone={row.is_active ? 'ok' : 'neutral'}
                          label={row.is_active ? 'Active' : 'Ended'}
                        />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </section>

      {/* Coordinator management controls */}
      {isCoordinator && ['PENDING_ENDORSEMENT', 'OFFICIAL'].includes(placement.status) && (
        <div className="row g-4">
          {placement.status === 'OFFICIAL' && (
            <div className="col-lg-6">
              <section className="card shadow-sm h-100" aria-labelledby="deadline-heading">
                <div className="card-body p-4">
                  <h2 id="deadline-heading" className="h6 mb-2">
                    Final report deadline
                  </h2>
                  <p className="small text-secondary mb-3">
                    Must be on or after {formatDate(placement.start_date)}. Cannot be changed once a
                    report is submitted.
                  </p>
                  <form onSubmit={handleSaveDeadline} className="row g-2 align-items-end" noValidate>
                    <div className="col-sm-8">
                      <label htmlFor="report-deadline-input" className="form-label small mb-1">
                        Deadline date (Gregorian)
                      </label>
                      <input
                        id="report-deadline-input"
                        type="date"
                        className={`form-control form-control-sm ${
                          fieldErrors.report_deadline ? 'is-invalid' : ''
                        }`}
                        value={deadlineInput}
                        onChange={(e) => setDeadlineInput(e.target.value)}
                      />
                      <FieldError error={fieldErrors.report_deadline} />
                    </div>
                    <div className="col-sm-4">
                      <button
                        type="submit"
                        className="btn btn-primary btn-sm w-100"
                        disabled={savingDeadline}
                      >
                        {savingDeadline ? 'Saving…' : 'Save deadline'}
                      </button>
                    </div>
                  </form>
                </div>
              </section>
            </div>
          )}

          <div className={placement.status === 'OFFICIAL' ? 'col-lg-6' : 'col-12'}>
            <section className="card shadow-sm border-danger-subtle h-100" aria-labelledby="cancel-heading">
              <div className="card-body p-4">
                <h2 id="cancel-heading" className="h6 text-danger mb-2">
                  Cancel placement
                </h2>
                <p className="small text-secondary mb-3">
                  Closes active advisor assignments, cancels the linked application, and releases
                  the position slot.
                </p>
                <form onSubmit={handleCancelPlacement} noValidate>
                  <div className="mb-2">
                    <label htmlFor="cancel-reason-input" className="form-label small mb-1">
                      Reason (required)
                    </label>
                    <input
                      id="cancel-reason-input"
                      type="text"
                      className={`form-control form-control-sm ${
                        fieldErrors.reason ? 'is-invalid' : ''
                      }`}
                      value={cancelReason}
                      onChange={(e) => setCancelReason(e.target.value)}
                      placeholder="e.g., Host company rescinded offer"
                    />
                    <FieldError error={fieldErrors.reason} />
                  </div>
                  <button
                    type="submit"
                    className="btn btn-outline-danger btn-sm"
                    disabled={cancelling}
                  >
                    {cancelling ? 'Cancelling…' : 'Cancel placement'}
                  </button>
                </form>
              </div>
            </section>
          </div>
        </div>
      )}
    </div>
  )
}
