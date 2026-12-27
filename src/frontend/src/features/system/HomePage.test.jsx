import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import HomePage from './HomePage.jsx'
import { fetchHealth } from '../../services/api.js'

vi.mock('../../services/api.js', () => ({
  fetchHealth: vi.fn(),
}))

describe('HomePage', () => {
  it('shows the service as online when the health endpoint responds', async () => {
    fetchHealth.mockResolvedValue({ status: 'ok', version: '0.1.0' })

    render(<HomePage />)

    expect(screen.getByRole('status')).toHaveTextContent('Checking service')
    expect(await screen.findByText('Service online')).toBeInTheDocument()
    expect(screen.getByText('0.1.0')).toBeInTheDocument()
  })

  it('shows the service as unreachable when the health request fails', async () => {
    fetchHealth.mockRejectedValue(new Error('network down'))

    render(<HomePage />)

    expect(await screen.findByText('Service unreachable')).toBeInTheDocument()
  })

  it('re-checks the service when the user presses Check again', async () => {
    fetchHealth
      .mockRejectedValueOnce(new Error('network down'))
      .mockResolvedValueOnce({ status: 'ok', version: '0.1.0' })

    render(<HomePage />)
    const button = screen.getByRole('button', { name: 'Check again' })

    expect(await screen.findByText('Service unreachable')).toBeInTheDocument()
    await userEvent.click(button)

    expect(await screen.findByText('Service online')).toBeInTheDocument()
    expect(fetchHealth).toHaveBeenCalledTimes(2)
  })
})
