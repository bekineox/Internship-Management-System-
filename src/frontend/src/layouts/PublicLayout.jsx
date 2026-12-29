import { Link, Outlet } from 'react-router-dom'

import { useAuth } from '../auth/useAuth.js'

export default function PublicLayout() {
  const { isAuthenticated, loading } = useAuth()

  return (
    <div className="d-flex flex-column min-vh-100">
      <a className="skip-link" href="#main-content">
        Skip to main content
      </a>
      <header className="site-header border-bottom">
        <nav
          className="container py-3 d-flex flex-wrap align-items-center justify-content-between gap-3"
          aria-label="Primary"
        >
          <Link to="/" className="brand-link d-flex align-items-center gap-2 text-decoration-none">
            <span className="brand-mark" aria-hidden="true">
              AMU
            </span>
            <span className="d-flex flex-column lh-sm">
              <span className="brand-title">Internship Management System</span>
              <span className="brand-subtitle">Arba Minch University · FCSE</span>
            </span>
          </Link>

          {!loading && (
            <div className="d-flex align-items-center gap-2">
              {isAuthenticated ? (
                <Link to="/dashboard" className="btn btn-primary btn-sm">
                  Open workspace
                </Link>
              ) : (
                <Link to="/login" className="btn btn-primary btn-sm">
                  Sign in
                </Link>
              )}
            </div>
          )}
        </nav>
      </header>

      <main id="main-content" className="flex-grow-1 py-4 py-md-5" tabIndex={-1}>
        <div className="container">
          <Outlet />
        </div>
      </main>

      <footer className="site-footer border-top py-3">
        <div className="container small text-muted">
          Arba Minch University · Faculty of Computing and Software Engineering · Internship
          Management System
        </div>
      </footer>
    </div>
  )
}
