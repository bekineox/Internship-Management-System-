import { useAuth } from '../../auth/useAuth.js'
import { ErrorAlert, LoadingState, PageHeader, SuccessAlert } from '../../components/index.js'
import { ROLE_LABELS, ROLES } from '../../utils/constants.js'
import AdvisorDashboard from './components/AdvisorDashboard.jsx'
import CoordinatorDashboard from './components/CoordinatorDashboard.jsx'
import MetricsGrid from './components/MetricsGrid.jsx'
import PlacementsSnapshot from './components/PlacementsSnapshot.jsx'
import StudentDashboard from './components/StudentDashboard.jsx'
import SupervisorDashboard from './components/SupervisorDashboard.jsx'
import UilAdminDashboard from './components/UilAdminDashboard.jsx'
import { useDashboardData } from './useDashboardData.js'
import { useDashboardExport } from './useDashboardExport.js'

const DASHBOARDS_BY_ROLE = {
  [ROLES.STUDENT]: StudentDashboard,
  [ROLES.COORDINATOR]: CoordinatorDashboard,
  [ROLES.ADVISOR]: AdvisorDashboard,
  [ROLES.SUPERVISOR]: SupervisorDashboard,
  [ROLES.UIL_ADMIN]: UilAdminDashboard,
}

const EXPORT_ROLES = [ROLES.COORDINATOR, ROLES.UIL_ADMIN]

export default function DashboardPage() {
  const { user } = useAuth()
  const { loading, error, setError, metrics, placements, studentHighlights, refresh } =
    useDashboardData()
  const { exporting, notice, setNotice, exportPlacements, exportGrades } = useDashboardExport({
    setError,
  })

  const RoleDashboard = Object.hasOwn(DASHBOARDS_BY_ROLE, user?.role)
    ? DASHBOARDS_BY_ROLE[user.role]
    : null
  const canExport = EXPORT_ROLES.includes(user?.role)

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
                  onClick={exportPlacements}
                  disabled={Boolean(exporting)}
                >
                  {exporting === 'placements' ? 'Exporting…' : 'Export placements CSV'}
                </button>
                <button
                  type="button"
                  className="btn btn-outline-primary btn-sm"
                  onClick={exportGrades}
                  disabled={Boolean(exporting)}
                >
                  {exporting === 'grades' ? 'Exporting…' : 'Export grades CSV'}
                </button>
              </>
            )}
            <button
              type="button"
              className="btn btn-outline-secondary btn-sm"
              onClick={refresh}
              disabled={loading}
            >
              Refresh
            </button>
          </>
        }
      />

      <ErrorAlert message={error} onRetry={refresh} onDismiss={() => setError('')} />
      <SuccessAlert message={notice} onDismiss={() => setNotice('')} />

      {loading ? (
        <LoadingState label="Loading dashboard metrics…" />
      ) : RoleDashboard ? (
        <RoleDashboard
          metrics={metrics}
          placements={placements}
          studentHighlights={studentHighlights}
        />
      ) : (
        <>
          <MetricsGrid metrics={metrics} />
          <PlacementsSnapshot placements={placements} heading="Your scoped placements" />
        </>
      )}
    </div>
  )
}
