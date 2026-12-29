import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it, vi } from 'vitest'

import App from './App.jsx'
import { fetchHealth } from '../services/api.js'
import { fetchCurrentUser } from '../services/authService.js'

vi.mock('../services/api.js', async (importOriginal) => {
  const actual = await importOriginal()
  return {
    ...actual,
    fetchHealth: vi.fn(() => Promise.resolve({ status: 'ok', version: '0.1.0' })),
  }
})

vi.mock('../services/authService.js', () => ({
  fetchCurrentUser: vi.fn(),
  loginWithSession: vi.fn(),
  logoutSession: vi.fn(),
  changeOwnPassword: vi.fn(),
}))

vi.mock('../services/imsApi.js', async (importOriginal) => {
  const actual = await importOriginal()
  return {
    ...actual,
    listNotifications: vi.fn(() => Promise.resolve({ count: 0, results: [] })),
  }
})

function renderAt(path) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  )
}

describe('App routing and guards', () => {
  it('renders the landing page at the root route', async () => {
    fetchCurrentUser.mockRejectedValue({ response: { status: 403 } })
    renderAt('/')

    expect(
      screen.getByRole('heading', { level: 1, name: 'Internship Management System' }),
    ).toBeInTheDocument()
    expect(await screen.findByText('Service online')).toBeInTheDocument()
  })

  it('renders the not-found page for unknown routes', async () => {
    fetchCurrentUser.mockRejectedValue({ response: { status: 403 } })
    renderAt('/does-not-exist')

    expect(screen.getByRole('heading', { level: 1, name: 'Page not found' })).toBeInTheDocument()
    expect(fetchHealth).not.toHaveBeenCalled()
  })

  it('redirects unauthenticated users from protected routes to login', async () => {
    fetchCurrentUser.mockRejectedValue({ response: { status: 403 } })
    renderAt('/defenses')

    expect(await screen.findByRole('heading', { level: 1, name: 'Sign in' })).toBeInTheDocument()
  })

  it('redirects users with must_change_password to change-password', async () => {
    fetchCurrentUser.mockResolvedValue({
      id: 9,
      username: 'newuser',
      full_name: 'New Student',
      role: 'STUDENT',
      must_change_password: true,
    })
    renderAt('/dashboard')

    expect(
      await screen.findByRole('heading', { level: 1, name: 'Change password' }),
    ).toBeInTheDocument()
    expect(screen.getByText(/Action required \(FR-01\)/i)).toBeInTheDocument()
  })

  it('shows access restricted when a Supervisor opens defenses', async () => {
    fetchCurrentUser.mockResolvedValue({
      id: 4,
      username: 'sup1',
      full_name: 'Ms. Sara',
      role: 'SUPERVISOR',
      must_change_password: false,
      profile: { kind: 'supervisor', id: 40, company_name: 'Blue Nile Tech' },
    })
    renderAt('/defenses')

    expect(
      await screen.findByRole('heading', {
        level: 1,
        name: 'You do not have permission to view this page',
      }),
    ).toBeInTheDocument()
  })
})
