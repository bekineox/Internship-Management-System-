import { Link, Navigate, Outlet, useLocation } from 'react-router-dom'

import { LoadingState } from '../components/UiPrimitives.jsx'
import { useAuth } from './useAuth.js'

export function ProtectedRoute({ allowPasswordChange = false }) {
  const { user, loading } = useAuth()
  const location = useLocation()

  if (loading) {
    return (
      <div className="container py-5">
        <LoadingState label="Checking your session…" />
      </div>
    )
  }

  if (!user) {
    return <Navigate to="/login" state={{ from: location }} replace />
  }

  if (user.must_change_password && !allowPasswordChange) {
    return <Navigate to="/change-password" replace />
  }

  return <Outlet />
}

export function RoleRoute({ roles, children }) {
  const { user } = useAuth()
  if (!user || !roles.includes(user.role)) {
    return (
      <section className="card shadow-sm" aria-labelledby="access-denied-heading">
        <div className="card-body p-4">
          <p className="eyebrow mb-1">Access restricted</p>
          <h1 id="access-denied-heading" className="h4 mb-2">
            You do not have permission to view this page
          </h1>
          <p className="text-secondary mb-3">
            Your current role does not have access to this workspace. Access rules are enforced by
            the backend API.
          </p>
          <Link to="/dashboard" className="btn btn-primary btn-sm">
            Back to dashboard
          </Link>
        </div>
      </section>
    )
  }
  return children || <Outlet />
}
