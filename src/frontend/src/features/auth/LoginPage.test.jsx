import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { Route, Routes } from 'react-router-dom'
import { describe, expect, it, vi } from 'vitest'

import ChangePasswordPage from './ChangePasswordPage.jsx'
import LoginPage from './LoginPage.jsx'
import { renderWithAuth, USERS } from '../../test/testUtils.jsx'

describe('LoginPage and ChangePasswordPage', () => {
  it('submits credentials and navigates to dashboard on success', async () => {
    const login = vi.fn().mockResolvedValue(USERS.student)
    renderWithAuth(
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route path="/dashboard" element={<h1>Dashboard Landing</h1>} />
      </Routes>,
      { user: null, route: '/login', authOverrides: { login } },
    )

    await userEvent.type(screen.getByLabelText('Username'), 'student1')
    await userEvent.type(screen.getByLabelText('Password'), 'secret-pass-1')
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }))

    expect(login).toHaveBeenCalledWith('student1', 'secret-pass-1')
    expect(await screen.findByRole('heading', { name: 'Dashboard Landing' })).toBeInTheDocument()
  })

  it('redirects first-login temporary password users to change-password', async () => {
    const login = vi.fn().mockResolvedValue({ ...USERS.student, must_change_password: true })
    renderWithAuth(
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route path="/change-password" element={<h1>Force Password Screen</h1>} />
      </Routes>,
      { user: null, route: '/login', authOverrides: { login } },
    )

    await userEvent.type(screen.getByLabelText('Username'), 'student1')
    await userEvent.type(screen.getByLabelText('Password'), 'temp-pass')
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }))

    expect(await screen.findByRole('heading', { name: 'Force Password Screen' })).toBeInTheDocument()
  })

  it('displays API error when login fails', async () => {
    const login = vi.fn().mockRejectedValue({
      response: { data: { detail: 'Invalid username or password.' } },
    })
    renderWithAuth(<LoginPage />, { user: null, route: '/login', authOverrides: { login } })

    await userEvent.type(screen.getByLabelText('Username'), 'bad')
    await userEvent.type(screen.getByLabelText('Password'), 'wrong')
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('Invalid username or password.')
  })

  it('blocks mismatched password confirmation in ChangePasswordPage', async () => {
    const changePassword = vi.fn()
    renderWithAuth(<ChangePasswordPage />, {
      user: { ...USERS.student, must_change_password: true },
      route: '/change-password',
      authOverrides: { changePassword },
    })

    await userEvent.type(screen.getByLabelText('Current password'), 'old-pass')
    await userEvent.type(screen.getByLabelText('New password'), 'Str0ngPass!23')
    await userEvent.type(screen.getByLabelText('Confirm new password'), 'Different!23')
    await userEvent.click(screen.getByRole('button', { name: 'Update password' }))

    expect(changePassword).not.toHaveBeenCalled()
    expect(screen.getByText('New passwords do not match.')).toBeInTheDocument()
  })
})
