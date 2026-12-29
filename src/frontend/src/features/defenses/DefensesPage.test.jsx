import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import DefensesPage from './DefensesPage.jsx'
import { usePlacementOptions } from '../../hooks/usePlacementOptions.js'
import * as imsApi from '../../services/imsApi.js'
import { makePlacement, renderWithAuth, USERS } from '../../test/testUtils.jsx'

vi.mock('../../hooks/usePlacementOptions.js', () => ({
  usePlacementOptions: vi.fn(),
}))

vi.mock('../../services/imsApi.js', () => ({
  listDefenses: vi.fn(),
  scheduleDefense: vi.fn(),
  completeDefense: vi.fn(),
  cancelDefense: vi.fn(),
}))

describe('DefensesPage', () => {
  it('allows Coordinator to schedule a defense, record outcome, and cancel', async () => {
    usePlacementOptions.mockReturnValue({
      placements: [makePlacement()],
      loading: false,
      reload: vi.fn(),
    })
    imsApi.listDefenses.mockResolvedValue({
      count: 1,
      results: [
        {
          id: 31,
          placement: 101,
          status: 'SCHEDULED',
          outcome: null,
          venue: 'Room 204',
          notes: 'Bring slides',
          scheduled_at: '2027-02-02T06:00:00Z',
          scheduled_local_at: '2027-02-02T09:00:00+03:00',
          scheduled_by_name: 'Dr. Tigist Alemu',
          student: { full_name: 'Abebe Kebede', student_number: 'AMU/1001/15' },
          position: { title: 'Backend Intern', company: { name: 'Blue Nile Tech' } },
        },
      ],
    })
    imsApi.scheduleDefense.mockResolvedValue({ id: 32 })
    imsApi.completeDefense.mockResolvedValue({ id: 31, status: 'COMPLETED', outcome: 'PASSED' })
    imsApi.cancelDefense.mockResolvedValue({ id: 31, status: 'CANCELLED' })

    renderWithAuth(<DefensesPage />, { user: USERS.coordinator, route: '/defenses' })

    await screen.findByText('Defense #31 · Abebe Kebede')

    await userEvent.type(screen.getByLabelText('Date & time (UTC+3)'), '2027-02-05T10:30')
    await userEvent.type(screen.getByLabelText('Venue'), 'FCSE Hall B')
    await userEvent.click(screen.getByRole('button', { name: 'Schedule defense' }))

    expect(imsApi.scheduleDefense).toHaveBeenCalledWith('101', {
      scheduled_at: '2027-02-05T10:30:00+03:00',
      venue: 'FCSE Hall B',
      notes: '',
    })

    await userEvent.click(await screen.findByRole('button', { name: 'Save outcome' }))
    expect(imsApi.completeDefense).toHaveBeenCalledWith(31, { outcome: 'PASSED' })

    const reasonInput = await screen.findByLabelText('Reason (optional)')
    await userEvent.type(reasonInput, 'Room conflict')
    await userEvent.click(screen.getByRole('button', { name: 'Cancel' }))
    expect(imsApi.cancelDefense).toHaveBeenCalledWith(31, 'Room conflict')
  })
})
