import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import EvaluationsPage from './EvaluationsPage.jsx'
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
  listMidtermEvaluations: vi.fn(),
  createMidtermEvaluation: vi.fn(),
  listSupervisorEvaluations: vi.fn(),
  createSupervisorEvaluation: vi.fn(),
  updateSupervisorEvaluation: vi.fn(),
  submitSupervisorEvaluation: vi.fn(),
  listEvaluationCriteria: vi.fn(),
  createEvaluationCriterion: vi.fn(),
  updateEvaluationCriterion: vi.fn(),
}))

describe('EvaluationsPage', () => {
  it('allows Advisor to record a mid-term check-in note', async () => {
    usePlacementOptions.mockReturnValue({
      placements: [makePlacement()],
      loading: false,
      reload: vi.fn(),
    })
    imsApi.listMidtermEvaluations.mockResolvedValue({ count: 0, results: [] })
    imsApi.createMidtermEvaluation.mockResolvedValue({ id: 5 })

    renderWithAuth(<EvaluationsPage />, { user: USERS.advisor, route: '/evaluations?tab=midterm' })

    await screen.findByText('Record mid-term check-in note')
    await userEvent.type(screen.getByLabelText('Check-in comments'), 'Strong midpoint progress')
    await userEvent.click(screen.getByRole('button', { name: 'Record check-in' }))

    expect(imsApi.createMidtermEvaluation).toHaveBeenCalledWith(
      expect.objectContaining({
        placement: 101,
        comments: 'Strong midpoint progress',
      }),
    )
    expect(await screen.findByText('Mid-term check-in recorded.')).toBeInTheDocument()
  })

  it('allows Supervisor to submit and lock a draft evaluation', async () => {
    usePlacementOptions.mockReturnValue({
      placements: [makePlacement()],
      loading: false,
      reload: vi.fn(),
    })
    fetchAllPages.mockResolvedValue({
      count: 1,
      results: [{ id: 1, code: 'TECH', name: 'Technical Skills', max_score: '20.00', is_active: true }],
      truncated: false,
    })
    imsApi.listSupervisorEvaluations.mockResolvedValue({
      count: 1,
      results: [
        {
          id: 14,
          placement: 101,
          student_name: 'Abebe Kebede',
          student_number: 'AMU/1001/15',
          company_name: 'Blue Nile Tech',
          supervisor_name: 'Ms. Sara Tesfaye',
          status: 'DRAFT',
          evaluation_date: '2027-01-15',
          comments: 'Consistent quality.',
          scores: [
            {
              id: 2,
              criterion: 1,
              criterion_code: 'TECH',
              criterion_name: 'Technical Skills',
              criterion_max_score: '20.00',
              score: '18.00',
            },
          ],
          submitted_at: null,
        },
      ],
    })
    imsApi.submitSupervisorEvaluation.mockResolvedValue({ id: 14, status: 'SUBMITTED' })

    renderWithAuth(<EvaluationsPage />, { user: USERS.supervisor, route: '/evaluations' })

    expect(await screen.findByText('Sum of recorded scores')).toBeInTheDocument()
    expect(screen.getAllByText('18.00 / 20.00')).toHaveLength(2)
    await userEvent.click(screen.getByRole('button', { name: 'Submit & lock' }))

    expect(imsApi.submitSupervisorEvaluation).toHaveBeenCalledWith(14)
    expect(await screen.findByText('Supervisor evaluation submitted and locked.')).toBeInTheDocument()
  })

  it('allows UIL Admin to create an evaluation criterion', async () => {
    usePlacementOptions.mockReturnValue({ placements: [], loading: false, reload: vi.fn() })
    imsApi.listEvaluationCriteria.mockResolvedValue({ count: 0, results: [] })
    imsApi.createEvaluationCriterion.mockResolvedValue({ id: 3 })

    renderWithAuth(<EvaluationsPage />, { user: USERS.uil, route: '/evaluations?tab=criteria' })

    await screen.findByText('Add evaluation criterion')
    await userEvent.type(screen.getByLabelText('Code'), 'COMM')
    await userEvent.type(screen.getByLabelText('Name'), 'Communication')
    await userEvent.click(screen.getByRole('button', { name: 'Create criterion' }))

    expect(imsApi.createEvaluationCriterion).toHaveBeenCalledWith(
      expect.objectContaining({
        code: 'COMM',
        name: 'Communication',
        is_active: true,
      }),
    )
  })
})
