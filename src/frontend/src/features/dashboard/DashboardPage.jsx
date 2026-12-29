import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'

import { useAuth } from '../../auth/useAuth.js'
import {
  DocumentDownloadButton,
  EmptyState,
  ErrorAlert,
  LoadingState,
  PageHeader,
  StatCard,
  StatusBadge,
  SuccessAlert,
} from '../../components/UiPrimitives.jsx'
import { fetchAllPages, getApiErrorMessage } from '../../services/api.js'
import {
  listApplications,
  listChangeRequests,
  listDefenses,
  listEvaluationCriteria,
  listFinalGrades,
  listFinalReports,
  listLogEntries,
  listMidtermEvaluations,
  listNotifications,
  listPlacements,
  listStudents,
  listSupervisorEvaluations,
} from '../../services/imsApi.js'
import { ROLE_LABELS, ROLES } from '../../utils/constants.js'
import { downloadCsv, formatDate, humanizeCode, todayInAddis } from '../../utils/format.js'

const countOf = (result) =>
  result?.status === 'fulfilled' && typeof result.value?.count === 'number'
    ? result.value.count
    : '—'

const listOf = (result) =>
  result?.status === 'fulfilled' && Array.isArray(result.value?.results)
    ? result.value.results
    : []

export default function DashboardPage() {
  const { user, setUnreadCount } = useAuth()
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [exporting, setExporting] = useState('')
  const [metrics, setMetrics] = useState([])
  const [placements, setPlacements] = useState([])
  const [studentHighlights, setStudentHighlights] = useState(null)
  const [refreshKey, setRefreshKey] = useState(0)

  const loadDashboard = useCallback(() => {
    setLoading(true)
    setRefreshKey((k) => k + 1)
  }, [])

  useEffect(() => {
    if (!user) return undefined
    let active = true

    async function run() {
      try {
        if (user.role === ROLES.STUDENT) {
          const [
            placementsRes,
            appsRes,
            logsRes,
            reportsRes,
            defensesRes,
            gradesRes,
            changeRes,
            unreadRes,
          ] = await Promise.allSettled([
            listPlacements({ page_size: 5 }),
            listApplications({ page_size: 1 }),
            listLogEntries({ page_size: 1 }),
            listFinalReports({ page_size: 5 }),
            listDefenses({ page_size: 5 }),
            listFinalGrades({ page_size: 5 }),
            listChangeRequests({ page_size: 5 }),
            listNotifications({ is_read: false, page_size: 1 }),
          ])
          if (!active) return
          setError('')
          if (unreadRes.status === 'fulfilled') setUnreadCount(unreadRes.value.count || 0)
          const myPlacements = listOf(placementsRes)
          const activePlacement =
            myPlacements.find((p) => p.status === 'OFFICIAL') || myPlacements[0] || null
          setPlacements(myPlacements)
          setStudentHighlights({
            activePlacement,
            report: listOf(reportsRes)[0] || null,
            defense: listOf(defensesRes)[0] || null,
            grade: listOf(gradesRes)[0] || null,
            openChange:
              listOf(changeRes).find((r) => ['PENDING', 'AWAITING_UIL'].includes(r.status)) || null,
          })
          setMetrics([
            { label: 'Applications', value: countOf(appsRes) },
            { label: 'Log entries', value: countOf(logsRes), to: '/logbooks?tab=entries' },
            { label: 'Final reports', value: countOf(reportsRes), to: '/reports' },
            { label: 'Defenses', value: countOf(defensesRes), to: '/defenses' },
            { label: 'Change requests', value: countOf(changeRes), to: '/change-requests' },
            {
              label: 'Unread notifications',
              value: countOf(unreadRes),
              to: '/notifications',
              tone: countOf(unreadRes) > 0 ? 'warn' : undefined,
            },
          ])
        } else if (user.role === ROLES.COORDINATOR) {
          const [
            studentsRes,
            pendingAppsRes,
            officialRes,
            pendingEndorseRes,
            completedRes,
            lateReportsRes,
            scheduledDefensesRes,
            proposedGradesRes,
            pendingChangesRes,
            unreadRes,
          ] = await Promise.allSettled([
            listStudents({ page_size: 1 }),
            listApplications({ status: 'PENDING', page_size: 1 }),
            listPlacements({ status: 'OFFICIAL', page_size: 10 }),
            listPlacements({ status: 'PENDING_ENDORSEMENT', page_size: 1 }),
            listPlacements({ status: 'COMPLETED', page_size: 1 }),
            listFinalReports({ is_late: true, acknowledged: false, page_size: 1 }),
            listDefenses({ status: 'SCHEDULED', page_size: 1 }),
            listFinalGrades({ status: 'PROPOSED', page_size: 1 }),
            listChangeRequests({ status: 'PENDING', page_size: 1 }),
            listNotifications({ is_read: false, page_size: 1 }),
          ])
          if (!active) return
          setError('')
          if (unreadRes.status === 'fulfilled') setUnreadCount(unreadRes.value.count || 0)
          setPlacements(listOf(officialRes))
          setMetrics([
            { label: 'Department students', value: countOf(studentsRes) },
            { label: 'Pending applications', value: countOf(pendingAppsRes) },
            {
              label: 'Official placements',
              value: countOf(officialRes),
              to: '/placements?status=OFFICIAL',
            },
            {
              label: 'Pending endorsement',
              value: countOf(pendingEndorseRes),
              to: '/placements?status=PENDING_ENDORSEMENT',
            },
            {
              label: 'Completed placements',
              value: countOf(completedRes),
              to: '/placements?status=COMPLETED',
            },
            {
              label: 'Late reports awaiting ack',
              value: countOf(lateReportsRes),
              to: '/reports?is_late=true&acknowledged=false',
              tone: countOf(lateReportsRes) > 0 ? 'danger' : undefined,
            },
            {
              label: 'Scheduled defenses',
              value: countOf(scheduledDefensesRes),
              to: '/defenses?status=SCHEDULED',
            },
            {
              label: 'Grades awaiting finalization',
              value: countOf(proposedGradesRes),
              to: '/grades?status=PROPOSED',
              tone: countOf(proposedGradesRes) > 0 ? 'warn' : undefined,
            },
            {
              label: 'Change requests to review',
              value: countOf(pendingChangesRes),
              to: '/change-requests?status=PENDING',
              tone: countOf(pendingChangesRes) > 0 ? 'warn' : undefined,
            },
            { label: 'Unread notifications', value: countOf(unreadRes), to: '/notifications' },
          ])
        } else if (user.role === ROLES.ADVISOR) {
          const [
            placementsRes,
            logsRes,
            midtermRes,
            supEvalRes,
            reportsRes,
            defensesRes,
            gradesRes,
            unreadRes,
          ] = await Promise.allSettled([
            listPlacements({ page_size: 10 }),
            listLogEntries({ page_size: 1 }),
            listMidtermEvaluations({ page_size: 1 }),
            listSupervisorEvaluations({ page_size: 1 }),
            listFinalReports({ page_size: 1 }),
            listDefenses({ status: 'SCHEDULED', page_size: 1 }),
            listFinalGrades({ page_size: 1 }),
            listNotifications({ is_read: false, page_size: 1 }),
          ])
          if (!active) return
          setError('')
          if (unreadRes.status === 'fulfilled') setUnreadCount(unreadRes.value.count || 0)
          setPlacements(listOf(placementsRes))
          setMetrics([
            { label: 'Assigned placements', value: countOf(placementsRes), to: '/placements' },
            { label: 'Logbook entries', value: countOf(logsRes), to: '/logbooks?tab=entries' },
            {
              label: 'Mid-term check-ins',
              value: countOf(midtermRes),
              to: '/evaluations?tab=midterm',
            },
            {
              label: 'Submitted supervisor evals',
              value: countOf(supEvalRes),
              to: '/evaluations?tab=supervisor',
            },
            { label: 'Final reports', value: countOf(reportsRes), to: '/reports' },
            {
              label: 'Scheduled defenses',
              value: countOf(defensesRes),
              to: '/defenses?status=SCHEDULED',
            },
            { label: 'Grades recorded', value: countOf(gradesRes), to: '/grades' },
            { label: 'Unread notifications', value: countOf(unreadRes), to: '/notifications' },
          ])
        } else if (user.role === ROLES.SUPERVISOR) {
          const [placementsRes, draftsRes, submittedRes, unreadRes] = await Promise.allSettled([
            listPlacements({ page_size: 10 }),
            listSupervisorEvaluations({ status: 'DRAFT', page_size: 1 }),
            listSupervisorEvaluations({ status: 'SUBMITTED', page_size: 1 }),
            listNotifications({ is_read: false, page_size: 1 }),
          ])
          if (!active) return
          setError('')
          if (unreadRes.status === 'fulfilled') setUnreadCount(unreadRes.value.count || 0)
          setPlacements(listOf(placementsRes))
          setMetrics([
            { label: 'Company interns', value: countOf(placementsRes), to: '/placements' },
            {
              label: 'Draft evaluations',
              value: countOf(draftsRes),
              to: '/evaluations?tab=supervisor&status=DRAFT',
              tone: countOf(draftsRes) > 0 ? 'warn' : undefined,
            },
            {
              label: 'Submitted evaluations',
              value: countOf(submittedRes),
              to: '/evaluations?tab=supervisor&status=SUBMITTED',
            },
            { label: 'Unread notifications', value: countOf(unreadRes), to: '/notifications' },
          ])
        } else if (user.role === ROLES.UIL_ADMIN) {
          const [
            pendingEndorseRes,
            officialRes,
            completedRes,
            cancelledRes,
            awaitingUilRes,
            criteriaRes,
            finalizedGradesRes,
            lateReportsRes,
            unreadRes,
          ] = await Promise.allSettled([
            listPlacements({ status: 'PENDING_ENDORSEMENT', page_size: 1 }),
            listPlacements({ status: 'OFFICIAL', page_size: 10 }),
            listPlacements({ status: 'COMPLETED', page_size: 1 }),
            listPlacements({ status: 'CANCELLED', page_size: 1 }),
            listChangeRequests({ status: 'AWAITING_UIL', page_size: 1 }),
            listEvaluationCriteria({ is_active: true, page_size: 1 }),
            listFinalGrades({ status: 'FINALIZED', page_size: 1 }),
            listFinalReports({ is_late: true, acknowledged: false, page_size: 1 }),
            listNotifications({ is_read: false, page_size: 1 }),
          ])
          if (!active) return
          setError('')
          if (unreadRes.status === 'fulfilled') setUnreadCount(unreadRes.value.count || 0)
          setPlacements(listOf(officialRes))
          setMetrics([
            {
              label: 'Awaiting UIL endorsement',
              value: countOf(pendingEndorseRes),
              to: '/placements?status=PENDING_ENDORSEMENT',
              tone: countOf(pendingEndorseRes) > 0 ? 'warn' : undefined,
            },
            {
              label: 'Official placements',
              value: countOf(officialRes),
              to: '/placements?status=OFFICIAL',
            },
            {
              label: 'Completed placements',
              value: countOf(completedRes),
              to: '/placements?status=COMPLETED',
            },
            {
              label: 'Cancelled placements',
              value: countOf(cancelledRes),
              to: '/placements?status=CANCELLED',
            },
            {
              label: 'Change requests awaiting UIL',
              value: countOf(awaitingUilRes),
              to: '/change-requests?status=AWAITING_UIL',
              tone: countOf(awaitingUilRes) > 0 ? 'warn' : undefined,
            },
            { label: 'Active criteria', value: countOf(criteriaRes), to: '/evaluations?tab=criteria' },
            {
              label: 'Finalized grades / certs',
              value: countOf(finalizedGradesRes),
              to: '/grades?status=FINALIZED',
            },
            {
              label: 'Late reports unacknowledged',
              value: countOf(lateReportsRes),
              to: '/reports?is_late=true&acknowledged=false',
            },
            { label: 'Unread notifications', value: countOf(unreadRes), to: '/notifications' },
          ])
        }
      } catch (err) {
        if (active) setError(getApiErrorMessage(err, 'Unable to load dashboard summary.'))
      } finally {
        if (active) setLoading(false)
      }
    }

    run()
    return () => {
      active = false
    }
  }, [user, setUnreadCount, refreshKey])

  const handleExportPlacements = async () => {
    setExporting('placements')
    setError('')
    setNotice('')
    try {
      const { results, count, truncated } = await fetchAllPages('/placements/')
      const exportedAt = new Date().toISOString()
      const headers = [
        'Placement ID',
        'Student Number',
        'Student Name',
        'Department',
        'Company',
        'Position',
        'Status',
        'Start Date',
        'End Date',
        'Report Deadline',
        'Advisor',
        'Absence Failure Flag',
        'Exported At (UTC)',
      ]
      const rows = results.map((p) => [
        p.id,
        p.student?.student_number || '',
        p.student?.full_name || '',
        p.student?.department?.name || '',
        p.position?.company?.name || '',
        p.position?.title || '',
        p.status,
        p.start_date,
        p.end_date,
        p.report_deadline || '',
        p.advisor?.advisor_name || '',
        p.absence_failure_triggered ? 'YES' : 'NO',
        exportedAt,
      ])
      downloadCsv(`amu-ims-placements-${todayInAddis()}.csv`, headers, rows)
      setNotice(
        `Exported ${results.length} of ${count} placements.${
          truncated ? ' Export reached the 2,000-row client limit.' : ''
        }`,
      )
    } catch (err) {
      setError(getApiErrorMessage(err, 'Unable to export placements CSV.'))
    } finally {
      setExporting('')
    }
  }

  const handleExportGrades = async () => {
    setExporting('grades')
    setError('')
    setNotice('')
    try {
      const { results, count, truncated } = await fetchAllPages('/final-grades/')
      const exportedAt = new Date().toISOString()
      const headers = [
        'Placement ID',
        'Student Number',
        'Student Name',
        'Department',
        'Company',
        'Position',
        'Grade Status',
        'Letter Grade',
        'Numeric Score',
        'Entered By',
        'Finalized By',
        'Certificate Number',
        'Exported At (UTC)',
      ]
      const rows = results.map((g) => [
        g.placement,
        g.student?.student_number || '',
        g.student?.full_name || '',
        g.student?.department?.name || '',
        g.position?.company?.name || '',
        g.position?.title || '',
        g.status,
        g.letter_grade,
        g.numeric_score ?? '',
        g.entered_by_name || '',
        g.finalized_by_name || '',
        g.completion_certificate?.certificate_number || '',
        exportedAt,
      ])
      downloadCsv(`amu-ims-grades-${todayInAddis()}.csv`, headers, rows)
      setNotice(
        `Exported ${results.length} of ${count} grade records.${
          truncated ? ' Export reached the 2,000-row client limit.' : ''
        }`,
      )
    } catch (err) {
      setError(getApiErrorMessage(err, 'Unable to export grades CSV.'))
    } finally {
      setExporting('')
    }
  }

  const canExport = [ROLES.COORDINATOR, ROLES.UIL_ADMIN].includes(user?.role)

  return (
    <div>
      <PageHeader
        eyebrow={`${ROLE_LABELS[user?.role] || user?.role} workspace`}
        title={`Welcome, ${user?.full_name || user?.username}`}
        subtitle="Live counts and workflow queues fetched directly from the AMU IMS API."
        actions={
          <>
            {canExport && (
              <>
                <button
                  type="button"
                  className="btn btn-outline-primary btn-sm"
                  onClick={handleExportPlacements}
                  disabled={Boolean(exporting)}
                >
                  {exporting === 'placements' ? 'Exporting…' : 'Export placements CSV'}
                </button>
                <button
                  type="button"
                  className="btn btn-outline-primary btn-sm"
                  onClick={handleExportGrades}
                  disabled={Boolean(exporting)}
                >
                  {exporting === 'grades' ? 'Exporting…' : 'Export grades CSV'}
                </button>
              </>
            )}
            <button
              type="button"
              className="btn btn-outline-secondary btn-sm"
              onClick={loadDashboard}
              disabled={loading}
            >
              Refresh
            </button>
          </>
        }
      />

      <ErrorAlert message={error} onRetry={loadDashboard} onDismiss={() => setError('')} />
      <SuccessAlert message={notice} onDismiss={() => setNotice('')} />

      {loading ? (
        <LoadingState label="Loading dashboard metrics…" />
      ) : (
        <>
          <section className="row g-3 mb-4" aria-label="Key metrics">
            {metrics.map((metric) => (
              <div key={metric.label} className="col-6 col-md-4 col-xl-3">
                <StatCard {...metric} />
              </div>
            ))}
          </section>

          {user?.role === ROLES.STUDENT && studentHighlights?.activePlacement && (
            <section className="card shadow-sm mb-4" aria-labelledby="student-progress-heading">
              <div className="card-body p-4">
                <div className="d-flex flex-wrap justify-content-between align-items-start gap-2 mb-3">
                  <div>
                    <h2 id="student-progress-heading" className="h5 mb-1">
                      Current internship placement
                    </h2>
                    <p className="small text-secondary mb-0">
                      {studentHighlights.activePlacement.position?.title} ·{' '}
                      {studentHighlights.activePlacement.position?.company?.name}
                    </p>
                  </div>
                  <StatusBadge status={studentHighlights.activePlacement.status} />
                </div>

                {studentHighlights.activePlacement.absence_failure_triggered && (
                  <div className="alert alert-danger py-2 small" role="alert">
                    <strong>Absence threshold reached:</strong> Unexcused absences triggered the
                    failure rule on this placement. Contact your advisor or coordinator.
                  </div>
                )}

                <div className="row g-3 small">
                  <div className="col-sm-6 col-lg-3">
                    <div className="text-secondary">Period</div>
                    <div className="fw-semibold">
                      {formatDate(studentHighlights.activePlacement.start_date)} →{' '}
                      {formatDate(studentHighlights.activePlacement.end_date)}
                    </div>
                  </div>
                  <div className="col-sm-6 col-lg-3">
                    <div className="text-secondary">Advisor</div>
                    <div className="fw-semibold">
                      {studentHighlights.activePlacement.advisor?.advisor_name || 'Not assigned yet'}
                    </div>
                  </div>
                  <div className="col-sm-6 col-lg-3">
                    <div className="text-secondary">Report deadline</div>
                    <div className="fw-semibold">
                      {formatDate(studentHighlights.activePlacement.report_deadline)}
                    </div>
                  </div>
                  <div className="col-sm-6 col-lg-3">
                    <div className="text-secondary">Final report</div>
                    <div className="fw-semibold">
                      {studentHighlights.report
                        ? studentHighlights.report.is_late
                          ? studentHighlights.report.late_acknowledged_at
                            ? 'Submitted late (acknowledged)'
                            : 'Submitted late (pending ack)'
                          : 'Submitted on time'
                        : 'Not submitted'}
                    </div>
                  </div>
                  <div className="col-sm-6 col-lg-3">
                    <div className="text-secondary">Latest defense</div>
                    <div className="fw-semibold">
                      {studentHighlights.defense
                        ? `${humanizeCode(studentHighlights.defense.status)}${
                            studentHighlights.defense.outcome
                              ? ` · ${humanizeCode(studentHighlights.defense.outcome)}`
                              : ''
                          }`
                        : 'Not scheduled'}
                    </div>
                  </div>
                  <div className="col-sm-6 col-lg-3">
                    <div className="text-secondary">Final grade</div>
                    <div className="fw-semibold">
                      {studentHighlights.grade
                        ? `${studentHighlights.grade.letter_grade} (${humanizeCode(
                            studentHighlights.grade.status,
                          )})`
                        : 'Not recorded'}
                    </div>
                  </div>
                  <div className="col-sm-6 col-lg-3">
                    <div className="text-secondary">Open change request</div>
                    <div className="fw-semibold">
                      {studentHighlights.openChange
                        ? humanizeCode(studentHighlights.openChange.status)
                        : 'None'}
                    </div>
                  </div>
                  <div className="col-sm-6 col-lg-3 d-flex align-items-end gap-2">
                    <Link
                      to={`/placements/${studentHighlights.activePlacement.id}`}
                      className="btn btn-outline-primary btn-sm"
                    >
                      Open placement
                    </Link>
                    {studentHighlights.grade?.completion_certificate?.document?.id && (
                      <DocumentDownloadButton
                        documentId={studentHighlights.grade.completion_certificate.document.id}
                        filename={`${studentHighlights.grade.completion_certificate.certificate_number}.pdf`}
                        label="Certificate"
                        className="btn btn-primary btn-sm"
                      />
                    )}
                  </div>
                </div>
              </div>
            </section>
          )}

          <section className="card shadow-sm" aria-labelledby="recent-placements-heading">
            <div className="card-body p-4">
              <div className="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-3">
                <h2 id="recent-placements-heading" className="h5 mb-0">
                  {user?.role === ROLES.COORDINATOR || user?.role === ROLES.UIL_ADMIN
                    ? 'Active official placements snapshot'
                    : 'Your scoped placements'}
                </h2>
                <Link to="/placements" className="btn btn-outline-primary btn-sm">
                  View all placements
                </Link>
              </div>

              {placements.length === 0 ? (
                <EmptyState
                  title="No placements found"
                  description="Placements appear here once an acceptance letter is verified."
                />
              ) : (
                <div className="table-responsive">
                  <table className="table table-hover ims-table mb-0">
                    <thead>
                      <tr>
                        <th>ID</th>
                        <th>Student</th>
                        <th>Company / Position</th>
                        <th>Dates</th>
                        <th>Advisor</th>
                        <th>Status</th>
                        <th />
                      </tr>
                    </thead>
                    <tbody>
                      {placements.map((placement) => (
                        <tr key={placement.id}>
                          <td>#{placement.id}</td>
                          <td>
                            <div className="fw-semibold">{placement.student?.full_name}</div>
                            <div className="small text-secondary">
                              {placement.student?.student_number}
                            </div>
                          </td>
                          <td>
                            <div>{placement.position?.company?.name}</div>
                            <div className="small text-secondary">{placement.position?.title}</div>
                          </td>
                          <td className="small">
                            {formatDate(placement.start_date)} → {formatDate(placement.end_date)}
                          </td>
                          <td className="small">
                            {placement.advisor?.advisor_name || (
                              <span className="text-secondary">Unassigned</span>
                            )}
                          </td>
                          <td>
                            <div className="d-flex flex-wrap gap-1">
                              <StatusBadge status={placement.status} />
                              {placement.absence_failure_triggered && (
                                <StatusBadge status="FAILED" label="Absence alert" />
                              )}
                            </div>
                          </td>
                          <td className="text-end">
                            <Link
                              to={`/placements/${placement.id}`}
                              className="btn btn-outline-primary btn-sm"
                            >
                              Open
                            </Link>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          </section>
        </>
      )}
    </div>
  )
}
