import { useCallback, useEffect, useState } from 'react'

import { useAuth } from '../../auth/useAuth.js'
import { getApiErrorMessage } from '../../services/api.js'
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
import { ROLES } from '../../utils/constants.js'

const countOf = (result) =>
  result?.status === 'fulfilled' && typeof result.value?.count === 'number'
    ? result.value.count
    : '—'

const listOf = (result) =>
  result?.status === 'fulfilled' && Array.isArray(result.value?.results)
    ? result.value.results
    : []

async function loadStudentDashboard({ setUnreadCount, apply }) {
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
  if (unreadRes.status === 'fulfilled') setUnreadCount(unreadRes.value.count || 0)
  const myPlacements = listOf(placementsRes)
  const activePlacement =
    myPlacements.find((p) => p.status === 'OFFICIAL') || myPlacements[0] || null
  apply({
    placements: myPlacements,
    highlights: {
      activePlacement,
      report: listOf(reportsRes)[0] || null,
      defense: listOf(defensesRes)[0] || null,
      grade: listOf(gradesRes)[0] || null,
      openChange:
        listOf(changeRes).find((r) => ['PENDING', 'AWAITING_UIL'].includes(r.status)) || null,
    },
    metrics: [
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
    ],
  })
}

async function loadCoordinatorDashboard({ setUnreadCount, apply }) {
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
  if (unreadRes.status === 'fulfilled') setUnreadCount(unreadRes.value.count || 0)
  apply({
    placements: listOf(officialRes),
    metrics: [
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
    ],
  })
}

async function loadAdvisorDashboard({ setUnreadCount, apply }) {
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
  if (unreadRes.status === 'fulfilled') setUnreadCount(unreadRes.value.count || 0)
  apply({
    placements: listOf(placementsRes),
    metrics: [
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
    ],
  })
}

async function loadSupervisorDashboard({ setUnreadCount, apply }) {
  const [placementsRes, draftsRes, submittedRes, unreadRes] = await Promise.allSettled([
    listPlacements({ page_size: 10 }),
    listSupervisorEvaluations({ status: 'DRAFT', page_size: 1 }),
    listSupervisorEvaluations({ status: 'SUBMITTED', page_size: 1 }),
    listNotifications({ is_read: false, page_size: 1 }),
  ])
  if (unreadRes.status === 'fulfilled') setUnreadCount(unreadRes.value.count || 0)
  apply({
    placements: listOf(placementsRes),
    metrics: [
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
    ],
  })
}

async function loadUilAdminDashboard({ setUnreadCount, apply }) {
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
  if (unreadRes.status === 'fulfilled') setUnreadCount(unreadRes.value.count || 0)
  apply({
    placements: listOf(officialRes),
    metrics: [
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
    ],
  })
}

const ROLE_LOADERS = {
  [ROLES.STUDENT]: loadStudentDashboard,
  [ROLES.COORDINATOR]: loadCoordinatorDashboard,
  [ROLES.ADVISOR]: loadAdvisorDashboard,
  [ROLES.SUPERVISOR]: loadSupervisorDashboard,
  [ROLES.UIL_ADMIN]: loadUilAdminDashboard,
}

export function useDashboardData() {
  const { user, setUnreadCount } = useAuth()
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [metrics, setMetrics] = useState([])
  const [placements, setPlacements] = useState([])
  const [studentHighlights, setStudentHighlights] = useState(null)
  const [refreshKey, setRefreshKey] = useState(0)

  const refresh = useCallback(() => {
    setLoading(true)
    setRefreshKey((k) => k + 1)
  }, [])

  useEffect(() => {
    if (!user) return undefined
    let active = true

    async function run() {
      try {
        const loader = ROLE_LOADERS[user.role]
        if (!loader) {
          setError('')
          setMetrics([])
          setPlacements([])
          return
        }
        await loader({
          setUnreadCount: (count) => {
            if (active) setUnreadCount(count)
          },
          apply: ({ placements: nextPlacements = [], highlights, metrics: nextMetrics }) => {
            if (!active) return
            setError('')
            setPlacements(nextPlacements)
            if (highlights !== undefined) setStudentHighlights(highlights)
            setMetrics(nextMetrics)
          },
        })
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

  return { loading, error, setError, metrics, placements, studentHighlights, refresh }
}
