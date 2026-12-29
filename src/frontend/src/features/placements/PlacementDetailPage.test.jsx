import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { Route, Routes } from 'react-router-dom'
import { describe, expect, it, vi } from 'vitest'

import PlacementDetailPage from './PlacementDetailPage.jsx'
import { fetchAllPages } from '../../services/api.js'
import * as imsApi from '../../services/imsApi.js'
import { makePlacement, renderWithAuth, USERS } from '../../test/testUtils.jsx'

vi.mock('../../services/api.js', async (importOriginal) => {
  const actual = await importOriginal()
  return {
    ...actual,
    fetchAllPages: vi.fn(),
  }
})

vi.mock('../../services/imsApi.js', () => ({
  getPlacement: vi.fn(),
  getAdvisorAssignments: vi.fn(),
  assignAdvisor: vi.fn(),
  setReportDeadline: vi.fn(),
  endorsePlacement: vi.fn(),
  cancelPlacement: vi.fn(),
}))

function renderDetail(user) {
  return renderWithAuth(
    <Routes>
      <Route path="/placements/:id" element={<PlacementDetailPage />} />
    </Routes>,
    { user, route: '/placements/101' },
  )
}

describe('PlacementDetailPage', () => {
  it('allows Coordinator to reassign advisor using advisor profile id and save deadline', async () => {
    const placement = makePlacement()
    imsApi.getPlacement.mockResolvedValue(placement)
    imsApi.getAdvisorAssignments.mockResolvedValue({
      count: 1,
      results: [
        {
          id: 1,
          advisor: 30,
          advisor_name: 'Mr. Dawit Bekele',
          advisor_department: 'Computer Science',
          assigned_by_name: 'Dr. Tigist Alemu',
          assigned_at: '2026-10-02T08:00:00Z',
          ended_at: null,
          is_active: true,
          change_reason: '',
        },
      ],
    })
    fetchAllPages.mockResolvedValue({
      count: 1,
      results: [
        {
          id: 88,
          username: 'adv2',
          full_name: 'Ms. Hanna Girma',
          profile: { kind: 'advisor', id: 42 },
        },
      ],
      truncated: false,
    })
    imsApi.assignAdvisor.mockResolvedValue({
      ...placement,
      advisor: { advisor: 42, advisor_name: 'Ms. Hanna Girma', is_active: true },
    })
    imsApi.setReportDeadline.mockResolvedValue({ ...placement, report_deadline: '2027-01-29' })

    renderDetail(USERS.coordinator)

    expect(await screen.findByText('Advisor assignment & history')).toBeInTheDocument()
    const select = await screen.findByLabelText('Department advisor')
    await userEvent.selectOptions(select, '42')
    await userEvent.type(
      screen.getByLabelText('Reason (required for reassignment)'),
      'Workload rebalancing',
    )
    await userEvent.click(screen.getByRole('button', { name: 'Reassign' }))

    expect(imsApi.assignAdvisor).toHaveBeenCalledWith('101', {
      advisor: 42,
      reason: 'Workload rebalancing',
    })
    expect(await screen.findByText('Advisor assignment saved.')).toBeInTheDocument()

    const deadlineInput = screen.getByLabelText('Deadline date (Gregorian)')
    await userEvent.clear(deadlineInput)
    await userEvent.type(deadlineInput, '2027-01-29')
    await userEvent.click(screen.getByRole('button', { name: 'Save deadline' }))

    expect(imsApi.setReportDeadline).toHaveBeenCalledWith('101', '2027-01-29')
    expect(await screen.findByText('Final report deadline updated.')).toBeInTheDocument()
  })
})
