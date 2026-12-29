import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import GradesPage from './GradesPage.jsx'
import { usePlacementOptions } from '../../hooks/usePlacementOptions.js'
import * as imsApi from '../../services/imsApi.js'
import { makePlacement, renderWithAuth, USERS } from '../../test/testUtils.jsx'

vi.mock('../../hooks/usePlacementOptions.js', () => ({
  usePlacementOptions: vi.fn(),
}))

vi.mock('../../services/imsApi.js', () => ({
  listFinalGrades: vi.fn(),
  enterProvisionalGrade: vi.fn(),
  proposeFinalGrade: vi.fn(),
  finalizeGrade: vi.fn(),
}))

describe('GradesPage', () => {
  it('allows Coordinator to enter provisional grade and finalize a proposed grade', async () => {
    usePlacementOptions.mockReturnValue({
      placements: [makePlacement()],
      loading: false,
      reload: vi.fn(),
    })
    imsApi.listFinalGrades.mockResolvedValue({
      count: 1,
      results: [
        {
          placement: 101,
          status: 'PROPOSED',
          letter_grade: 'A-',
          numeric_score: '88.50',
          provisional_reason: '',
          remarks: 'Strong performance',
          entered_by_name: 'Mr. Dawit Bekele',
          entered_at: '2027-02-03T10:00:00Z',
          finalized_at: null,
          student: { full_name: 'Abebe Kebede', student_number: 'AMU/1001/15' },
          position: { title: 'Backend Intern', company: { name: 'Blue Nile Tech' } },
          completion_certificate: null,
        },
      ],
    })
    imsApi.enterProvisionalGrade.mockResolvedValue({ placement: 101, status: 'PROVISIONAL' })
    imsApi.finalizeGrade.mockResolvedValue({
      placement: 101,
      status: 'FINALIZED',
      completion_certificate: {
        certificate_number: 'AMU-IMS-CERT-2027-000001',
        document: { id: 81 },
      },
    })

    renderWithAuth(<GradesPage />, { user: USERS.coordinator, route: '/grades' })

    await screen.findByText('A-')
    await userEvent.type(screen.getByLabelText('Letter grade'), 'I')
    await userEvent.type(
      screen.getByLabelText('Provisional reason (required)'),
      'Supervisor form pending',
    )
    await userEvent.click(screen.getByRole('button', { name: 'Save provisional grade' }))

    expect(imsApi.enterProvisionalGrade).toHaveBeenCalledWith('101', {
      letter_grade: 'I',
      numeric_score: null,
      remarks: '',
      provisional_reason: 'Supervisor form pending',
    })

    await userEvent.click(
      await screen.findByRole('button', { name: 'Finalize & issue certificate' }),
    )
    expect(imsApi.finalizeGrade).toHaveBeenCalledWith(101)
    expect(
      await screen.findByText(/Certificate AMU-IMS-CERT-2027-000001 issued\./i),
    ).toBeInTheDocument()
  })

  it('surfaces backend prerequisite errors when Advisor proposes a grade', async () => {
    usePlacementOptions.mockReturnValue({
      placements: [makePlacement()],
      loading: false,
      reload: vi.fn(),
    })
    imsApi.listFinalGrades.mockResolvedValue({ count: 0, results: [] })
    imsApi.proposeFinalGrade.mockRejectedValue({
      response: {
        data: { supervisor_evaluation: ['A submitted supervisor evaluation is required.'] },
      },
    })

    renderWithAuth(<GradesPage />, { user: USERS.advisor, route: '/grades' })

    await screen.findByText('Propose final grade')
    await userEvent.type(screen.getByLabelText('Letter grade'), 'B+')
    await userEvent.click(screen.getByRole('button', { name: 'Submit grade proposal' }))

    const messages = await screen.findAllByText(/A submitted supervisor evaluation is required\./i)
    expect(messages.length).toBeGreaterThanOrEqual(1)
  })
})
