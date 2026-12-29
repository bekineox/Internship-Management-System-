import { useState } from 'react'
import { Link, NavLink, Outlet, useNavigate } from 'react-router-dom'

import { useAuth } from '../auth/useAuth.js'
import { NON_SUPERVISOR_ROLES, ROLE_LABELS, ROLES } from '../utils/constants.js'

const NAV_ITEMS = [
  { to: '/dashboard', label: 'Dashboard', roles: Object.values(ROLES) },
  { to: '/placements', label: 'Placements', roles: Object.values(ROLES) },
  { to: '/logbooks', label: 'Logbooks & Attendance', roles: NON_SUPERVISOR_ROLES },
  { to: '/supervisor/log-summary', label: 'Intern Log Summaries', roles: [ROLES.SUPERVISOR] },
  { to: '/evaluations', label: 'Evaluations', roles: Object.values(ROLES) },
  { to: '/reports', label: 'Final Reports', roles: NON_SUPERVISOR_ROLES },
  { to: '/defenses', label: 'Defenses', roles: NON_SUPERVISOR_ROLES },
  { to: '/grades', label: 'Grades & Certificates', roles: NON_SUPERVISOR_ROLES },
  { to: '/change-requests', label: 'Change Requests', roles: NON_SUPERVISOR_ROLES },
  { to: '/notifications', label: 'Notifications', roles: Object.values(ROLES), isNotif: true },
]

export default function AppLayout() {
  const { user, unreadCount, logout } = useAuth()
  const navigate = useNavigate()
  const [menuOpen, setMenuOpen] = useState(false)
  const [signingOut, setSigningOut] = useState(false)

  const handleLogout = async () => {
    setSigningOut(true)
    try {
      await logout()
    } finally {
      setSigningOut(false)
      navigate('/login', { replace: true })
    }
  }

  const visibleItems = NAV_ITEMS.filter((item) => user && item.roles.includes(user.role))
  const scopeSubtitle =
    user?.profile?.department_name ||
    user?.profile?.company_name ||
    (user?.role === ROLES.UIL_ADMIN ? 'All Departments' : '')

  return (
    <div className="app-shell">
      <a className="skip-link" href="#workspace-main">
        Skip to main content
      </a>

      <header className="app-topbar">
        <div className="container-fluid px-3 px-md-4 py-2 d-flex flex-wrap align-items-center justify-content-between gap-2">
          <div className="d-flex align-items-center gap-2">
            <button
              type="button"
              className="btn btn-outline-secondary btn-sm d-lg-none"
              aria-expanded={menuOpen}
              aria-controls="workspace-sidebar"
              onClick={() => setMenuOpen((prev) => !prev)}
            >
              {menuOpen ? 'Close menu' : 'Menu'}
            </button>
            <Link to="/dashboard" className="d-flex align-items-center gap-2 text-decoration-none">
              <span className="brand-mark" aria-hidden="true">
                AMU
              </span>
              <span className="d-flex flex-column lh-sm">
                <span className="brand-title">Internship Management System</span>
                <span className="brand-subtitle d-none d-sm-inline">
                  Arba Minch University · FCSE
                </span>
              </span>
            </Link>
          </div>

          <div className="d-flex flex-wrap align-items-center gap-2">
            <Link
              to="/notifications"
              className="btn btn-outline-secondary btn-sm position-relative"
              aria-label={`Notifications (${unreadCount} unread)`}
            >
              Inbox
              {unreadCount > 0 && (
                <span className="badge text-bg-danger ms-1" aria-hidden="true">
                  {unreadCount}
                </span>
              )}
            </Link>
            <div className="text-end lh-sm d-none d-md-block px-1">
              <div className="small fw-semibold">{user?.full_name || user?.username}</div>
              <div className="brand-subtitle">
                {ROLE_LABELS[user?.role] || user?.role}
                {scopeSubtitle ? ` · ${scopeSubtitle}` : ''}
              </div>
            </div>
            <button
              type="button"
              className="btn btn-outline-primary btn-sm"
              onClick={handleLogout}
              disabled={signingOut}
            >
              {signingOut ? 'Signing out…' : 'Sign out'}
            </button>
          </div>
        </div>
      </header>

      <div className="app-body">
        <aside
          id="workspace-sidebar"
          className={`app-sidebar ${menuOpen ? '' : 'app-sidebar--closed'}`}
          aria-label="Workspace navigation"
        >
          <div className="d-md-none pb-2 mb-2 border-bottom px-2">
            <div className="small fw-semibold">{user?.full_name || user?.username}</div>
            <div className="brand-subtitle">
              {ROLE_LABELS[user?.role] || user?.role}
              {scopeSubtitle ? ` · ${scopeSubtitle}` : ''}
            </div>
          </div>

          <nav aria-label="Sections">
            {visibleItems.map((item) => (
              <NavLink
                key={item.to}
                to={item.to}
                onClick={() => setMenuOpen(false)}
                className={({ isActive }) =>
                  `app-nav-link ${isActive ? 'app-nav-link--active' : ''}`
                }
              >
                <span>{item.label}</span>
                {item.isNotif && unreadCount > 0 && (
                  <span className="badge text-bg-danger rounded-pill">{unreadCount}</span>
                )}
              </NavLink>
            ))}

            <hr className="my-3" />
            <NavLink
              to="/change-password"
              onClick={() => setMenuOpen(false)}
              className={({ isActive }) =>
                `app-nav-link small ${isActive ? 'app-nav-link--active' : ''}`
              }
            >
              Change password
            </NavLink>
            <Link to="/" className="app-nav-link small text-secondary">
              System status
            </Link>
          </nav>
        </aside>

        <main id="workspace-main" className="app-main" tabIndex={-1}>
          <Outlet />
        </main>
      </div>

      <footer className="site-footer border-top py-2 px-3 px-md-4 small text-muted">
        Arba Minch University · Faculty of Computing and Software Engineering · Times shown in
        Africa/Addis_Ababa (UTC+3)
      </footer>
    </div>
  )
}
