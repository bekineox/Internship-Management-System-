import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it, vi } from 'vitest'

import App from './App.jsx'
import { fetchHealth } from '../services/api.js'

vi.mock('../services/api.js', () => ({
  fetchHealth: vi.fn(() => Promise.resolve({ status: 'ok', version: '0.1.0' })),
}))

function renderAt(path) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  )
}

describe('App routing', () => {
  it('renders the landing page at the root route', async () => {
    renderAt('/')

    expect(
      screen.getByRole('heading', { level: 1, name: 'Internship Management System' }),
    ).toBeInTheDocument()
    expect(await screen.findByText('Service online')).toBeInTheDocument()
  })

  it('renders the not-found page for unknown routes', () => {
    renderAt('/does-not-exist')

    expect(screen.getByRole('heading', { level: 1, name: 'Page not found' })).toBeInTheDocument()
    expect(fetchHealth).not.toHaveBeenCalled()
  })
})
