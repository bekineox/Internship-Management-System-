import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import ChangeRequestsPage from './ChangeRequestsPage.jsx'
import { usePlacementOptions } from '../../hooks/usePlacementOptions.js'
import { fetchAllPages } from '../../services/api.js'
import * as imsApi from '../../services/imsApi.js'
import { makePlacement, renderWithAuth, USERS } from '../../test/testUtils.jsx'

vi.mock('../../hooks/usePlacementOptions.js', () => ({
  usePlacementOptions: vi.fn(),
}))

vi.mock('../../services/api.js', async (importOriginal) => {
  const actual = await importOriginal()
  return {
    ...actual,
    fetchAllPages: vi.fn(),
  }
})

vi.mock('../../services/imsApi.js', () => ({
  listChangeRequests: vi.fn(),
  submitChangeRequest: vi.fn(),
  decideChangeRequestCoordinator: vi.fn(),
  decideChangeRequestUil: vi.fn(),
  withdrawChangeRequest: vi.fn(),
}))

function makeRequest(overrides = {}) {
  return {
    id: 44,
    placement: 101,
    status: 'PENDING',
    reason: 'Relocation to Addis Ababa',
    coordinator_decision: 'PENDING',
    coordinator_note: '',
    uil_decision: 'PENDING',
    uil_note: '',
    student: { full_name: 'Abebe Kebede', student_number: 'AMU/1001/15' },
    current_position: { title: 'Backend Intern', company: { id: 2, name: 'Blue Nile Tech' } },
    requested_position: { title: 'Cloud Intern', company: { id: 5, name: 'Ethio Cloud' } },
    appeal_document: { id: 70, original_filename: 'appeal.pdf', size_bytes: 1024 },
    ...overrides,
  }
}

describe('ChangeRequestsPage', () => {
  it('filters out same-company positions and lets Student submit and withdraw', async () => {
    usePlacementOptions.mockReturnValue({
      placements: [makePlacement()],
      loading: false,
      reload: vi.fn(),
    })
    fetchAllPages.mockResolvedValue({
      count: 2,
      results: [
        { id: 7, title: 'Same Co Role', available_slots: 2, company: { id: 2, name: 'Blue Nile Tech', is_active: true } },
        { id: 15, title: 'Cloud Intern', available_slots: 1, company: { id: 5, name: 'Ethio Cloud', is_active: true } },
      ],
      truncated: false,
    })
    imsApi.listChangeRequests.mockResolvedValue({ count: 1, results: [makeRequest()] })
    imsApi.submitChangeRequest.mockResolvedValue(makeRequest())
    imsApi.withdrawChangeRequest.mockResolvedValue(makeRequest({ status: 'WITHDRAWN' }))

    renderWithAuth(<ChangeRequestsPage />, { user: USERS.student, route: '/change-requests' })

    const targetSelect = await screen.findByLabelText('Requested target position')
    expect(screen.queryByRole('option', { name: /Same Co Role/i })).not.toBeInTheDocument()
    await userEvent.selectOptions(targetSelect, '15')
    await userEvent.type(screen.getByLabelText('Reason for change'), 'Need relocation')
    const appeal = new File(['%PDF-1.4'], 'appeal.pdf', { type: 'application/pdf' })
    await userEvent.upload(screen.getByLabelText('Signed appeal document (PDF/JPG/PNG)'), appeal)
    await userEvent.click(screen.getByRole('button', { name: 'Submit change request' }))

    expect(imsApi.submitChangeRequest).toHaveBeenCalledWith('101', {
      requestedPosition: '15',
      reason: 'Need relocation',
      file: appeal,
    })

    await userEvent.click(await screen.findByRole('button', { name: 'Withdraw request' }))
    expect(imsApi.withdrawChangeRequest).toHaveBeenCalledWith(44)
  })

  it('requires note to reject and forwards Coordinator/UIL approvals', async () => {
    usePlacementOptions.mockReturnValue({ placements: [], loading: false, reload: vi.fn() })
    imsApi.listChangeRequests.mockResolvedValue({ count: 1, results: [makeRequest()] })
    imsApi.decideChangeRequestCoordinator.mockResolvedValue(makeRequest({ status: 'AWAITING_UIL' }))

    const { unmount } = renderWithAuth(<ChangeRequestsPage />, {
      user: USERS.coordinator,
      route: '/change-requests',
    })

    await screen.findByText('Request #44 · Abebe Kebede')
    await userEvent.click(screen.getByRole('button', { name: 'Reject' }))
    expect(imsApi.decideChangeRequestCoordinator).not.toHaveBeenCalled()
    expect(await screen.findByRole('alert')).toHaveTextContent(/note is required/i)

    await userEvent.click(screen.getByRole('button', { name: 'Approve → UIL' }))
    expect(imsApi.decideChangeRequestCoordinator).toHaveBeenCalledWith(44, {
      decision: 'APPROVED',
      note: '',
    })
    unmount()

    imsApi.listChangeRequests.mockResolvedValue({
      count: 1,
      results: [makeRequest({ status: 'AWAITING_UIL', coordinator_decision: 'APPROVED' })],
    })
    imsApi.decideChangeRequestUil.mockResolvedValue(makeRequest({ status: 'APPROVED' }))

    renderWithAuth(<ChangeRequestsPage />, { user: USERS.uil, route: '/change-requests' })
    await screen.findByText('Request #44 · Abebe Kebede')
    await userEvent.click(screen.getByRole('button', { name: 'Approve & transfer' }))
    expect(imsApi.decideChangeRequestUil).toHaveBeenCalledWith(44, {
      decision: 'APPROVED',
      note: '',
    })
  })
})
