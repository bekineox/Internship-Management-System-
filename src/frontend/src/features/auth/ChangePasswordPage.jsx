import { useState } from 'react'
import { useNavigate } from 'react-router-dom'

import { useAuth } from '../../auth/useAuth.js'
import { ErrorAlert, FieldError, PageHeader, SuccessAlert } from '../../components/UiPrimitives.jsx'
import { getApiErrorMessage, getFieldErrors } from '../../services/api.js'

export default function ChangePasswordPage() {
  const { user, changePassword } = useAuth()
  const navigate = useNavigate()
  const [currentPassword, setCurrentPassword] = useState('')
  const [newPassword, setNewPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')
  const [fieldErrors, setFieldErrors] = useState({})
  const [success, setSuccess] = useState('')

  const handleSubmit = async (event) => {
    event.preventDefault()
    setError('')
    setFieldErrors({})
    setSuccess('')

    if (!currentPassword || !newPassword) {
      setError('Enter your current password and a new password.')
      return
    }
    if (newPassword !== confirmPassword) {
      setFieldErrors({ confirm_password: 'New passwords do not match.' })
      return
    }

    setSubmitting(true)
    try {
      await changePassword(currentPassword, newPassword)
      setCurrentPassword('')
      setNewPassword('')
      setConfirmPassword('')
      setSuccess('Password updated successfully.')
      if (user?.must_change_password) {
        navigate('/dashboard', { replace: true })
      }
    } catch (err) {
      setFieldErrors(getFieldErrors(err))
      setError(getApiErrorMessage(err, 'Unable to update your password.'))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="container py-3" style={{ maxWidth: '34rem' }}>
      <PageHeader
        eyebrow="Account security"
        title="Change password"
        subtitle="Update your password. Your active session stays signed in."
      />

      {user?.must_change_password && (
        <div className="alert alert-warning" role="alert">
          <strong>Action required (FR-01):</strong> You signed in with a temporary password. Set a
          new password before accessing the rest of the system.
        </div>
      )}

      <ErrorAlert message={error} onDismiss={() => setError('')} />
      <SuccessAlert message={success} onDismiss={() => setSuccess('')} />

      <div className="card shadow-sm">
        <div className="card-body p-4">
          <form onSubmit={handleSubmit} noValidate>
            <div className="mb-3">
              <label htmlFor="current-password" className="form-label">
                Current password
              </label>
              <input
                id="current-password"
                type="password"
                className={`form-control ${fieldErrors.current_password ? 'is-invalid' : ''}`}
                autoComplete="current-password"
                value={currentPassword}
                onChange={(e) => setCurrentPassword(e.target.value)}
                required
              />
              <FieldError error={fieldErrors.current_password} />
            </div>

            <div className="mb-3">
              <label htmlFor="new-password" className="form-label">
                New password
              </label>
              <input
                id="new-password"
                type="password"
                className={`form-control ${fieldErrors.new_password ? 'is-invalid' : ''}`}
                autoComplete="new-password"
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                required
              />
              <FieldError error={fieldErrors.new_password} />
            </div>

            <div className="mb-4">
              <label htmlFor="confirm-password" className="form-label">
                Confirm new password
              </label>
              <input
                id="confirm-password"
                type="password"
                className={`form-control ${fieldErrors.confirm_password ? 'is-invalid' : ''}`}
                autoComplete="new-password"
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                required
              />
              <FieldError error={fieldErrors.confirm_password} />
            </div>

            <button type="submit" className="btn btn-primary" disabled={submitting}>
              {submitting ? 'Updating…' : 'Update password'}
            </button>
          </form>
        </div>
      </div>
    </div>
  )
}
