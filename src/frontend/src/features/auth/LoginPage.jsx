import { useState } from 'react'
import { Link, Navigate, useLocation, useNavigate } from 'react-router-dom'

import { useAuth } from '../../auth/useAuth.js'
import { ErrorAlert } from '../../components/UiPrimitives.jsx'
import { getApiErrorMessage } from '../../services/api.js'

export default function LoginPage() {
  const { user, login } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')

  if (user) {
    return (
      <Navigate to={user.must_change_password ? '/change-password' : '/dashboard'} replace />
    )
  }

  const handleSubmit = async (event) => {
    event.preventDefault()
    setError('')
    const trimmedUser = username.trim()
    if (!trimmedUser || !password) {
      setError('Enter both your username and password.')
      return
    }
    setSubmitting(true)
    try {
      const signedIn = await login(trimmedUser, password)
      if (signedIn.must_change_password) {
        navigate('/change-password', { replace: true })
        return
      }
      const targetPath = location.state?.from?.pathname
      const safeTarget =
        targetPath && targetPath !== '/login' && targetPath.startsWith('/')
          ? `${targetPath}${location.state?.from?.search || ''}`
          : '/dashboard'
      navigate(safeTarget, { replace: true })
    } catch (err) {
      setError(getApiErrorMessage(err, 'Unable to sign in. Please check your credentials.'))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="py-2 py-md-4">
      <div className="card shadow-sm auth-card">
        <div className="card-body p-4 p-md-5">
          <p className="eyebrow mb-1">AMU FCSE Portal</p>
          <h1 className="h4 fw-semibold mb-2">Sign in</h1>
          <p className="small text-secondary mb-4">
            Use the username and password issued by your department coordinator or UIL office.
            Authentication uses secure HTTP-only sessions with CSRF protection.
          </p>

          <ErrorAlert message={error} onDismiss={() => setError('')} />

          <form onSubmit={handleSubmit} noValidate>
            <div className="mb-3">
              <label htmlFor="login-username" className="form-label">
                Username
              </label>
              <input
                id="login-username"
                name="username"
                type="text"
                className="form-control"
                autoComplete="username"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                required
              />
            </div>

            <div className="mb-4">
              <label htmlFor="login-password" className="form-label">
                Password
              </label>
              <input
                id="login-password"
                name="password"
                type="password"
                className="form-control"
                autoComplete="current-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
              />
            </div>

            <button type="submit" className="btn btn-primary w-100" disabled={submitting}>
              {submitting ? 'Signing in…' : 'Sign in'}
            </button>
          </form>

          <p className="small text-secondary mt-4 mb-0">
            First time signing in? You will be asked to replace your temporary password before
            opening the workspace. <Link to="/">View system status</Link>.
          </p>
        </div>
      </div>
    </div>
  )
}
