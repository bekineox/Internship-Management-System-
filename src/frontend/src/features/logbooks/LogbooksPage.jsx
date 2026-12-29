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
  addLogEntryFeedback,
  classifyAttendance,
  createAttendance,
  createLogEntry,
  listAttendance,
  listLogEntries,
  updateAttendance,
  updateLogEntry,
} from '../../services/imsApi.js'
import { ROLES } from '../../utils/constants.js'
import { formatDate, formatDateTime, formatDecimal, placementLabel, todayInAddis } from '../../utils/format.js'

export default function LogbooksPage() {
  const { user } = useAuth()
  const [searchParams, setSearchParams] = useSearchParams()
  const initialTab = searchParams.get('tab') === 'attendance' ? 'attendance' : 'entries'
  const [tab, setTab] = useState(initialTab)
  const [placementFilter, setPlacementFilter] = useState(searchParams.get('placement') || '')
  const [entryTypeFilter, setEntryTypeFilter] = useState('')
  const [attendanceStatusFilter, setAttendanceStatusFilter] = useState('')
  const [dateFrom, setDateFrom] = useState('')
  const [dateTo, setDateTo] = useState('')
  const [page, setPage] = useState(1)

  const [entries, setEntries] = useState([])
  const [attendanceRows, setAttendanceRows] = useState([])
  const [count, setCount] = useState(0)
  const [hasNext, setHasNext] = useState(false)
  const [hasPrev, setHasPrev] = useState(false)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [fieldErrors, setFieldErrors] = useState({})
  const [notice, setNotice] = useState('')

  const { placements } = usePlacementOptions()
  const officialPlacements = placements.filter((p) => p.status === 'OFFICIAL')
  const firstOfficialId = officialPlacements[0] ? String(officialPlacements[0].id) : ''

  const isStudent = user?.role === ROLES.STUDENT
  const isAdvisor = user?.role === ROLES.ADVISOR
  const isCoordinator = user?.role === ROLES.COORDINATOR

  // Log entry create/edit state
  const [editingEntryId, setEditingEntryId] = useState(null)
  const [entryForm, setEntryForm] = useState({
    placement: searchParams.get('placement') || '',
    entry_type: 'DAILY',
    entry_date: todayInAddis(),
    hours_worked: '8.0',
    activities: '',
    issues: '',
  })
  const [savingEntry, setSavingEntry] = useState(false)

  // Advisor feedback draft keyed by entry id
  const [feedbackDrafts, setFeedbackDrafts] = useState({})
  const [feedbackBusyId, setFeedbackBusyId] = useState(null)

  // Attendance create/edit state
  const [editingAttendanceId, setEditingAttendanceId] = useState(null)
  const [attendanceForm, setAttendanceForm] = useState({
    placement: searchParams.get('placement') || '',
    attendance_date: todayInAddis(),
    status: 'PRESENT',
    hours_worked: '8.0',
    remarks: '',
  })
  const [savingAttendance, setSavingAttendance] = useState(false)

  // Staff classification drafts keyed by attendance id
  const [classifyRemarks, setClassifyRemarks] = useState({})
  const [classifyBusyId, setClassifyBusyId] = useState(null)
  const [refreshKey, setRefreshKey] = useState(0)

  const activeEntryPlacement = entryForm.placement || firstOfficialId
  const activeAttendancePlacement = attendanceForm.placement || firstOfficialId

  const loadData = useCallback(() => {
    setLoading(true)
    setRefreshKey((k) => k + 1)
  }, [])

  useEffect(() => {
    let active = true
    const request =
      tab === 'entries'
        ? listLogEntries({
            page,
            placement: placementFilter,
            entry_type: entryTypeFilter,
            date_from: dateFrom,
            date_to: dateTo,
          })
        : listAttendance({
            page,
            placement: placementFilter,
            status: attendanceStatusFilter,
            date_from: dateFrom,
            date_to: dateTo,
          })

    request
      .then((data) => {
        if (!active) return
        setError('')
        if (tab === 'entries') {
          setEntries(data.results || [])
        } else {
          setAttendanceRows(data.results || [])
        }
        setCount(data.count || 0)
        setHasNext(Boolean(data.next))
        setHasPrev(Boolean(data.previous))
      })
      .catch((err) => {
        if (active) setError(getApiErrorMessage(err, `Unable to load ${tab}.`))
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [
    tab,
    page,
    placementFilter,
    entryTypeFilter,
    attendanceStatusFilter,
    dateFrom,
    dateTo,
    refreshKey,
  ])

  const switchTab = (nextTab) => {
    setTab(nextTab)
    setPage(1)
    setFieldErrors({})
    setError('')
    setNotice('')
    const next = { tab: nextTab }
    if (placementFilter) next.placement = placementFilter
    setSearchParams(next, { replace: true })
  }

  const handleEntrySubmit = async (event) => {
    event.preventDefault()
    setError('')
    setFieldErrors({})
    setNotice('')
    setSavingEntry(true)
    try {
      if (editingEntryId) {
        await updateLogEntry(editingEntryId, {
          entry_type: entryForm.entry_type,
          entry_date: entryForm.entry_date,
          hours_worked: entryForm.hours_worked,
          activities: entryForm.activities,
          issues: entryForm.issues,
        })
        setNotice('Log entry updated.')
      } else {
        await createLogEntry({
          placement: Number(activeEntryPlacement),
          entry_type: entryForm.entry_type,
          entry_date: entryForm.entry_date,
          hours_worked: entryForm.hours_worked,
          activities: entryForm.activities,
          issues: entryForm.issues,
        })
        setNotice('Log entry submitted.')
      }
      setEditingEntryId(null)
      setEntryForm((prev) => ({ ...prev, activities: '', issues: '' }))
      await loadData()
    } catch (err) {
      setFieldErrors(getFieldErrors(err))
      setError(getApiErrorMessage(err, 'Unable to save log entry.'))
    } finally {
      setSavingEntry(false)
    }
  }

  const handleAddFeedback = async (entryId) => {
    const comment = (feedbackDrafts[entryId] || '').trim()
    if (!comment) {
      setError('Enter a feedback comment before submitting.')
      return
    }
    setFeedbackBusyId(entryId)
    setError('')
    setNotice('')
    try {
      await addLogEntryFeedback(entryId, comment)
      setFeedbackDrafts((prev) => ({ ...prev, [entryId]: '' }))
      setNotice('Advisor feedback added.')
      await loadData()
    } catch (err) {
      setError(getApiErrorMessage(err, 'Unable to add feedback.'))
    } finally {
      setFeedbackBusyId(null)
    }
  }

  const handleAttendanceSubmit = async (event) => {
    event.preventDefault()
    setError('')
    setFieldErrors({})
    setNotice('')
    setSavingAttendance(true)
    const payload = {
      attendance_date: attendanceForm.attendance_date,
      status: attendanceForm.status,
      hours_worked: attendanceForm.status === 'PRESENT' ? attendanceForm.hours_worked : null,
      remarks: attendanceForm.remarks,
    }
    try {
      if (editingAttendanceId) {
        await updateAttendance(editingAttendanceId, payload)
        setNotice('Attendance record updated.')
      } else {
        await createAttendance({
          placement: Number(activeAttendancePlacement),
          ...payload,
        })
        setNotice('Attendance record saved.')
      }
      setEditingAttendanceId(null)
      setAttendanceForm((prev) => ({ ...prev, remarks: '' }))
      await loadData()
    } catch (err) {
      setFieldErrors(getFieldErrors(err))
      setError(getApiErrorMessage(err, 'Unable to save attendance record.'))
    } finally {
      setSavingAttendance(false)
    }
  }

  const handleClassify = async (row, nextStatus) => {
    setClassifyBusyId(row.id)
    setError('')
    setNotice('')
    try {
      const payload = { status: nextStatus }
      if (Object.prototype.hasOwnProperty.call(classifyRemarks, row.id)) {
        payload.remarks = classifyRemarks[row.id]
      }
      await classifyAttendance(row.id, payload)
      setNotice(`Attendance #${row.id} classified as ${nextStatus.replaceAll('_', ' ')}.`)
      await loadData()
    } catch (err) {
      setError(getApiErrorMessage(err, 'Unable to classify absence.'))
    } finally {
      setClassifyBusyId(null)
    }
  }

  const startEditEntry = (entry) => {
    setEditingEntryId(entry.id)
    setEntryForm({
      placement: String(entry.placement),
      entry_type: entry.entry_type,
      entry_date: entry.entry_date,
      hours_worked: String(entry.hours_worked),
      activities: entry.activities,
      issues: entry.issues || '',
    })
    setFieldErrors({})
    setNotice('')
  }

  const startEditAttendance = (row) => {
    setEditingAttendanceId(row.id)
    setAttendanceForm({
      placement: String(row.placement),
      attendance_date: row.attendance_date,
      status: row.status,
      hours_worked: row.hours_worked ? String(row.hours_worked) : '8.0',
      remarks: row.remarks || '',
    })
    setFieldErrors({})
    setNotice('')
  }

  return (
    <div>
      <PageHeader
        eyebrow="Progress monitoring"
        title="Logbooks & Attendance"
        subtitle="Track daily or weekly activities, advisor feedback, attendance hours, and absence classifications."
      />

      <div className="ims-tabs" role="tablist" aria-label="Monitoring sections">
        <button
          type="button"
          role="tab"
          aria-selected={tab === 'entries'}
          className={`ims-tab ${tab === 'entries' ? 'ims-tab--active' : ''}`}
          onClick={() => switchTab('entries')}
        >
          Logbook Entries
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={tab === 'attendance'}
          className={`ims-tab ${tab === 'attendance' ? 'ims-tab--active' : ''}`}
          onClick={() => switchTab('attendance')}
        >
          Attendance
        </button>
      </div>

      {/* Filters */}
      <div className="card shadow-sm mb-3">
        <div className="card-body py-3">
          <div className="row g-2 align-items-end">
            <div className="col-md-4">
              <label htmlFor="log-placement-filter" className="form-label small mb-1">
                Placement
              </label>
              <select
                id="log-placement-filter"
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
            {tab === 'entries' ? (
              <div className="col-sm-4 col-md-2">
                <label htmlFor="log-type-filter" className="form-label small mb-1">
                  Entry type
                </label>
                <select
                  id="log-type-filter"
                  className="form-select form-select-sm"
                  value={entryTypeFilter}
                  onChange={(e) => {
                    setEntryTypeFilter(e.target.value)
                    setPage(1)
                  }}
                >
                  <option value="">All</option>
                  <option value="DAILY">Daily</option>
                  <option value="WEEKLY">Weekly</option>
                </select>
              </div>
            ) : (
              <div className="col-sm-4 col-md-2">
                <label htmlFor="att-status-filter" className="form-label small mb-1">
                  Status
                </label>
                <select
                  id="att-status-filter"
                  className="form-select form-select-sm"
                  value={attendanceStatusFilter}
                  onChange={(e) => {
                    setAttendanceStatusFilter(e.target.value)
                    setPage(1)
                  }}
                >
                  <option value="">All</option>
                  <option value="PRESENT">Present</option>
                  <option value="ABSENT_EXCUSED">Absent (excused)</option>
                  <option value="ABSENT_UNEXCUSED">Absent (unexcused)</option>
                </select>
              </div>
            )}
            <div className="col-sm-4 col-md-2">
              <label htmlFor="log-date-from" className="form-label small mb-1">
                From date
              </label>
              <input
                id="log-date-from"
                type="date"
                className="form-control form-control-sm"
                value={dateFrom}
                onChange={(e) => {
                  setDateFrom(e.target.value)
                  setPage(1)
                }}
              />
            </div>
            <div className="col-sm-4 col-md-2">
              <label htmlFor="log-date-to" className="form-label small mb-1">
                To date
              </label>
              <input
                id="log-date-to"
                type="date"
                className="form-control form-control-sm"
                value={dateTo}
                onChange={(e) => {
                  setDateTo(e.target.value)
                  setPage(1)
                }}
              />
            </div>
          </div>
        </div>
      </div>

      <ErrorAlert message={error} onRetry={loadData} onDismiss={() => setError('')} />
      <SuccessAlert message={notice} onDismiss={() => setNotice('')} />

      {tab === 'entries' ? (
        <>
          {isStudent && officialPlacements.length > 0 && (
            <section className="card shadow-sm mb-4" aria-labelledby="log-entry-form-heading">
              <div className="card-body p-4">
                <h2 id="log-entry-form-heading" className="h6 mb-3">
                  {editingEntryId ? `Edit log entry #${editingEntryId}` : 'Add logbook entry'}
                </h2>
                <form onSubmit={handleEntrySubmit} noValidate>
                  <div className="row g-3">
                    {!editingEntryId && (
                      <div className="col-md-4">
                        <label htmlFor="entry-placement" className="form-label small mb-1">
                          Placement
                        </label>
                        <select
                          id="entry-placement"
                          className={`form-select form-select-sm ${
                            fieldErrors.placement ? 'is-invalid' : ''
                          }`}
                          value={activeEntryPlacement}
                          onChange={(e) =>
                            setEntryForm((prev) => ({ ...prev, placement: e.target.value }))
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
                    )}
                    <div className="col-sm-4 col-md-2">
                      <label htmlFor="entry-type" className="form-label small mb-1">
                        Type
                      </label>
                      <select
                        id="entry-type"
                        className="form-select form-select-sm"
                        value={entryForm.entry_type}
                        onChange={(e) =>
                          setEntryForm((prev) => ({ ...prev, entry_type: e.target.value }))
                        }
                      >
                        <option value="DAILY">Daily (≤ 24 h)</option>
                        <option value="WEEKLY">Weekly (≤ 168 h)</option>
                      </select>
                    </div>
                    <div className="col-sm-4 col-md-3">
                      <label htmlFor="entry-date" className="form-label small mb-1">
                        Entry date
                      </label>
                      <input
                        id="entry-date"
                        type="date"
                        className={`form-control form-control-sm ${
                          fieldErrors.entry_date ? 'is-invalid' : ''
                        }`}
                        value={entryForm.entry_date}
                        onChange={(e) =>
                          setEntryForm((prev) => ({ ...prev, entry_date: e.target.value }))
                        }
                        required
                      />
                      <FieldError error={fieldErrors.entry_date} />
                    </div>
                    <div className="col-sm-4 col-md-3">
                      <label htmlFor="entry-hours" className="form-label small mb-1">
                        Hours worked
                      </label>
                      <input
                        id="entry-hours"
                        type="number"
                        step="0.1"
                        min="0.1"
                        className={`form-control form-control-sm ${
                          fieldErrors.hours_worked ? 'is-invalid' : ''
                        }`}
                        value={entryForm.hours_worked}
                        onChange={(e) =>
                          setEntryForm((prev) => ({ ...prev, hours_worked: e.target.value }))
                        }
                        required
                      />
                      <FieldError error={fieldErrors.hours_worked} />
                    </div>
                    <div className="col-12">
                      <label htmlFor="entry-activities" className="form-label small mb-1">
                        Activities completed
                      </label>
                      <textarea
                        id="entry-activities"
                        rows={3}
                        className={`form-control form-control-sm ${
                          fieldErrors.activities ? 'is-invalid' : ''
                        }`}
                        value={entryForm.activities}
                        onChange={(e) =>
                          setEntryForm((prev) => ({ ...prev, activities: e.target.value }))
                        }
                        required
                      />
                      <FieldError error={fieldErrors.activities} />
                    </div>
                    <div className="col-12">
                      <label htmlFor="entry-issues" className="form-label small mb-1">
                        Challenges / issues (optional)
                      </label>
                      <textarea
                        id="entry-issues"
                        rows={2}
                        className="form-control form-control-sm"
                        value={entryForm.issues}
                        onChange={(e) =>
                          setEntryForm((prev) => ({ ...prev, issues: e.target.value }))
                        }
                      />
                    </div>
                    <div className="col-12 d-flex gap-2">
                      <button type="submit" className="btn btn-primary btn-sm" disabled={savingEntry}>
                        {savingEntry
                          ? 'Saving…'
                          : editingEntryId
                            ? 'Save changes'
                            : 'Submit log entry'}
                      </button>
                      {editingEntryId && (
                        <button
                          type="button"
                          className="btn btn-outline-secondary btn-sm"
                          onClick={() => {
                            setEditingEntryId(null)
                            setEntryForm((prev) => ({ ...prev, activities: '', issues: '' }))
                          }}
                        >
                          Cancel edit
                        </button>
                      )}
                    </div>
                  </div>
                </form>
              </div>
            </section>
          )}

          {loading ? (
            <LoadingState label="Loading logbook entries…" />
          ) : entries.length === 0 ? (
            <EmptyState
              title="No logbook entries found"
              description="Log entries appear here once submitted for an official placement."
            />
          ) : (
            <div className="d-flex flex-column gap-3">
              {entries.map((entry) => (
                <article key={entry.id} className="card shadow-sm">
                  <div className="card-body p-4">
                    <div className="d-flex flex-wrap justify-content-between align-items-start gap-2 mb-2">
                      <div className="d-flex flex-wrap align-items-center gap-2">
                        <span className="fw-semibold">Placement #{entry.placement}</span>
                        <StatusBadge status="ACTIVE" label={entry.entry_type} />
                        <span className="small text-secondary">{formatDate(entry.entry_date)}</span>
                        <span className="small fw-semibold">
                          {formatDecimal(entry.hours_worked, ' hrs')}
                        </span>
                      </div>
                      {isStudent && (
                        <button
                          type="button"
                          className="btn btn-outline-secondary btn-sm"
                          onClick={() => startEditEntry(entry)}
                        >
                          Edit
                        </button>
                      )}
                    </div>

                    <p className="mb-2 small" style={{ whiteSpace: 'pre-wrap' }}>
                      {entry.activities}
                    </p>
                    {entry.issues && (
                      <p className="small text-secondary mb-2">
                        <strong>Issues:</strong> {entry.issues}
                      </p>
                    )}

                    <div className="border-top pt-3 mt-3">
                      <h3 className="h6 small text-uppercase text-secondary mb-2">
                        Advisor feedback ({entry.feedback?.length || 0})
                      </h3>
                      {entry.feedback?.length > 0 ? (
                        <ul className="list-unstyled mb-2">
                          {entry.feedback.map((fb) => (
                            <li key={fb.id} className="inline-panel py-2 px-3 mb-2 small">
                              <div className="fw-semibold">
                                {fb.author_name}{' '}
                                <span className="fw-normal text-secondary">
                                  · {formatDateTime(fb.created_at)}
                                </span>
                              </div>
                              <div>{fb.comment}</div>
                            </li>
                          ))}
                        </ul>
                      ) : (
                        <p className="small text-secondary mb-2">No feedback yet.</p>
                      )}

                      {isAdvisor && (
                        <div className="d-flex flex-wrap gap-2 mt-2">
                          <input
                            type="text"
                            className="form-control form-control-sm flex-grow-1"
                            style={{ maxWidth: '30rem' }}
                            placeholder="Write advisor feedback…"
                            aria-label={`Feedback for log entry ${entry.id}`}
                            value={feedbackDrafts[entry.id] || ''}
                            onChange={(e) =>
                              setFeedbackDrafts((prev) => ({
                                ...prev,
                                [entry.id]: e.target.value,
                              }))
                            }
                          />
                          <button
                            type="button"
                            className="btn btn-primary btn-sm"
                            onClick={() => handleAddFeedback(entry.id)}
                            disabled={feedbackBusyId === entry.id}
                          >
                            {feedbackBusyId === entry.id ? 'Posting…' : 'Post feedback'}
                          </button>
                        </div>
                      )}
                    </div>
                  </div>
                </article>
              ))}
            </div>
          )}
        </>
      ) : (
        <>
          {isStudent && officialPlacements.length > 0 && (
            <section className="card shadow-sm mb-4" aria-labelledby="attendance-form-heading">
              <div className="card-body p-4">
                <h2 id="attendance-form-heading" className="h6 mb-3">
                  {editingAttendanceId
                    ? `Edit attendance record #${editingAttendanceId}`
                    : 'Record daily attendance'}
                </h2>
                <form onSubmit={handleAttendanceSubmit} noValidate>
                  <div className="row g-3 align-items-end">
                    {!editingAttendanceId && (
                      <div className="col-md-4">
                        <label htmlFor="att-placement" className="form-label small mb-1">
                          Placement
                        </label>
                        <select
                          id="att-placement"
                          className="form-select form-select-sm"
                          value={activeAttendancePlacement}
                          onChange={(e) =>
                            setAttendanceForm((prev) => ({ ...prev, placement: e.target.value }))
                          }
                        >
                          {officialPlacements.map((p) => (
                            <option key={p.id} value={p.id}>
                              {placementLabel(p)}
                            </option>
                          ))}
                        </select>
                      </div>
                    )}
                    <div className="col-sm-4 col-md-2">
                      <label htmlFor="att-date" className="form-label small mb-1">
                        Date
                      </label>
                      <input
                        id="att-date"
                        type="date"
                        className={`form-control form-control-sm ${
                          fieldErrors.attendance_date ? 'is-invalid' : ''
                        }`}
                        value={attendanceForm.attendance_date}
                        onChange={(e) =>
                          setAttendanceForm((prev) => ({
                            ...prev,
                            attendance_date: e.target.value,
                          }))
                        }
                        required
                      />
                      <FieldError error={fieldErrors.attendance_date} />
                    </div>
                    <div className="col-sm-4 col-md-3">
                      <label htmlFor="att-status" className="form-label small mb-1">
                        Status
                      </label>
                      <select
                        id="att-status"
                        className="form-select form-select-sm"
                        value={attendanceForm.status}
                        onChange={(e) =>
                          setAttendanceForm((prev) => ({ ...prev, status: e.target.value }))
                        }
                      >
                        <option value="PRESENT">Present</option>
                        <option value="ABSENT_UNEXCUSED">Absent (unexcused)</option>
                      </select>
                    </div>
                    {attendanceForm.status === 'PRESENT' && (
                      <div className="col-sm-4 col-md-3">
                        <label htmlFor="att-hours" className="form-label small mb-1">
                          Hours worked (≤ 24)
                        </label>
                        <input
                          id="att-hours"
                          type="number"
                          step="0.1"
                          min="0.1"
                          max="24"
                          className={`form-control form-control-sm ${
                            fieldErrors.hours_worked ? 'is-invalid' : ''
                          }`}
                          value={attendanceForm.hours_worked}
                          onChange={(e) =>
                            setAttendanceForm((prev) => ({
                              ...prev,
                              hours_worked: e.target.value,
                            }))
                          }
                          required
                        />
                        <FieldError error={fieldErrors.hours_worked} />
                      </div>
                    )}
                    <div className="col-md-9">
                      <label htmlFor="att-remarks" className="form-label small mb-1">
                        Remarks / reason (optional)
                      </label>
                      <input
                        id="att-remarks"
                        type="text"
                        className="form-control form-control-sm"
                        value={attendanceForm.remarks}
                        onChange={(e) =>
                          setAttendanceForm((prev) => ({ ...prev, remarks: e.target.value }))
                        }
                      />
                    </div>
                    <div className="col-md-3 d-flex gap-2">
                      <button
                        type="submit"
                        className="btn btn-primary btn-sm"
                        disabled={savingAttendance}
                      >
                        {savingAttendance
                          ? 'Saving…'
                          : editingAttendanceId
                            ? 'Save changes'
                            : 'Record attendance'}
                      </button>
                      {editingAttendanceId && (
                        <button
                          type="button"
                          className="btn btn-outline-secondary btn-sm"
                          onClick={() => setEditingAttendanceId(null)}
                        >
                          Cancel
                        </button>
                      )}
                    </div>
                  </div>
                </form>
              </div>
            </section>
          )}

          {loading ? (
            <LoadingState label="Loading attendance…" />
          ) : attendanceRows.length === 0 ? (
            <EmptyState
              title="No attendance records found"
              description="Daily attendance logs appear here once recorded."
            />
          ) : (
            <div className="card shadow-sm">
              <div className="table-responsive">
                <table className="table table-hover ims-table mb-0">
                  <thead>
                    <tr>
                      <th>Placement</th>
                      <th>Date</th>
                      <th>Status</th>
                      <th>Hours</th>
                      <th>Remarks</th>
                      <th>Classification</th>
                      <th>Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {attendanceRows.map((row) => {
                      const canStudentEdit =
                        isStudent && row.status !== 'ABSENT_EXCUSED' && !row.classified_by
                      const canStaffClassify =
                        (isAdvisor || isCoordinator) &&
                        ['ABSENT_EXCUSED', 'ABSENT_UNEXCUSED'].includes(row.status)
                      const nextClass =
                        row.status === 'ABSENT_UNEXCUSED' ? 'ABSENT_EXCUSED' : 'ABSENT_UNEXCUSED'
                      return (
                        <tr key={row.id}>
                          <td>#{row.placement}</td>
                          <td className="text-nowrap">{formatDate(row.attendance_date)}</td>
                          <td>
                            <StatusBadge status={row.status} />
                          </td>
                          <td>{formatDecimal(row.hours_worked, ' h')}</td>
                          <td className="small">{row.remarks || '—'}</td>
                          <td className="small">
                            {row.classified_by_name ? (
                              <>
                                <div>{row.classified_by_name}</div>
                                <div className="text-secondary">
                                  {formatDateTime(row.classified_at)}
                                </div>
                              </>
                            ) : (
                              '—'
                            )}
                          </td>
                          <td>
                            {canStudentEdit && (
                              <button
                                type="button"
                                className="btn btn-outline-secondary btn-sm"
                                onClick={() => startEditAttendance(row)}
                              >
                                Edit
                              </button>
                            )}
                            {canStaffClassify && (
                              <div className="d-flex flex-wrap gap-1 align-items-center">
                                <input
                                  type="text"
                                  className="form-control form-control-sm"
                                  style={{ maxWidth: '11rem' }}
                                  placeholder="Note (optional)"
                                  aria-label={`Classification note for attendance ${row.id}`}
                                  value={
                                    Object.prototype.hasOwnProperty.call(classifyRemarks, row.id)
                                      ? classifyRemarks[row.id]
                                      : row.remarks || ''
                                  }
                                  onChange={(e) =>
                                    setClassifyRemarks((prev) => ({
                                      ...prev,
                                      [row.id]: e.target.value,
                                    }))
                                  }
                                />
                                <button
                                  type="button"
                                  className="btn btn-outline-primary btn-sm text-nowrap"
                                  onClick={() => handleClassify(row, nextClass)}
                                  disabled={classifyBusyId === row.id}
                                >
                                  {nextClass === 'ABSENT_EXCUSED'
                                    ? 'Mark excused'
                                    : 'Mark unexcused'}
                                </button>
                              </div>
                            )}
                          </td>
                        </tr>
                      )
                    })}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </>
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
