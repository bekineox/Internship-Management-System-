import { Route, Routes } from 'react-router-dom'

import { AuthProvider } from '../auth/AuthProvider.jsx'
import { ProtectedRoute, RoleRoute } from '../auth/RouteGuards.jsx'
import { useAuth } from '../auth/useAuth.js'
import ChangePasswordPage from '../features/auth/ChangePasswordPage.jsx'
import LoginPage from '../features/auth/LoginPage.jsx'
import ChangeRequestsPage from '../features/changeRequests/ChangeRequestsPage.jsx'
import DashboardPage from '../features/dashboard/DashboardPage.jsx'
import DefensesPage from '../features/defenses/DefensesPage.jsx'
import EvaluationsPage from '../features/evaluations/EvaluationsPage.jsx'
import GradesPage from '../features/grading/GradesPage.jsx'
import LogbooksPage from '../features/logbooks/LogbooksPage.jsx'
import SupervisorLogSummaryPage from '../features/logbooks/SupervisorLogSummaryPage.jsx'
import NotificationsPage from '../features/notifications/NotificationsPage.jsx'
import PlacementDetailPage from '../features/placements/PlacementDetailPage.jsx'
import PlacementsPage from '../features/placements/PlacementsPage.jsx'
import FinalReportsPage from '../features/reports/FinalReportsPage.jsx'
import HomePage from '../features/system/HomePage.jsx'
import NotFoundPage from '../features/system/NotFoundPage.jsx'
import AppLayout from '../layouts/AppLayout.jsx'
import PublicLayout from '../layouts/PublicLayout.jsx'
import { NON_SUPERVISOR_ROLES, ROLES } from '../utils/constants.js'

function PasswordChangeShell() {
  const { user } = useAuth()
  return user?.must_change_password ? <PublicLayout /> : <AppLayout />
}

export default function App() {
  return (
    <AuthProvider>
      <Routes>
        {/* Public pages */}
        <Route element={<PublicLayout />}>
          <Route index element={<HomePage />} />
          <Route path="login" element={<LoginPage />} />
        </Route>

        {/* Password change (reachable when must_change_password is true) */}
        <Route element={<ProtectedRoute allowPasswordChange />}>
          <Route element={<PasswordChangeShell />}>
            <Route path="change-password" element={<ChangePasswordPage />} />
          </Route>
        </Route>

        {/* Authenticated role-scoped workspace */}
        <Route element={<ProtectedRoute />}>
          <Route element={<AppLayout />}>
            <Route path="dashboard" element={<DashboardPage />} />
            <Route path="placements" element={<PlacementsPage />} />
            <Route path="placements/:id" element={<PlacementDetailPage />} />
            <Route path="evaluations" element={<EvaluationsPage />} />
            <Route path="notifications" element={<NotificationsPage />} />

            <Route element={<RoleRoute roles={NON_SUPERVISOR_ROLES} />}>
              <Route path="logbooks" element={<LogbooksPage />} />
              <Route path="reports" element={<FinalReportsPage />} />
              <Route path="defenses" element={<DefensesPage />} />
              <Route path="grades" element={<GradesPage />} />
              <Route path="change-requests" element={<ChangeRequestsPage />} />
            </Route>

            <Route element={<RoleRoute roles={[ROLES.SUPERVISOR]} />}>
              <Route path="supervisor/log-summary" element={<SupervisorLogSummaryPage />} />
            </Route>
          </Route>
        </Route>

        <Route element={<PublicLayout />}>
          <Route path="*" element={<NotFoundPage />} />
        </Route>
      </Routes>
    </AuthProvider>
  )
}
