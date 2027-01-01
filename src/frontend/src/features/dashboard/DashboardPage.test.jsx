import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import DashboardPage from './DashboardPage.jsx'
import { fetchAllPages } from '../../services/api.js'
import * as imsApi from '../../services/imsApi.js'
import { makePlacement, renderWithAuth, USERS } from '../../test/testUtils.jsx'
import { downloadCsv } from '../../utils/format.js'

vi.mock('../../services/api.js', async (importOriginal) => {
  const actual = await importOriginal()
  return {
    ...actual,
    fetchAllPages: vi.fn(),
  }
})

vi.mock('../../utils/format.js', async (importOriginal) => {
  const actual = await importOriginal()
  return {
    ...actual,
    downloadCsv: vi.fn(),
  }
})

vi.mock('../../services/imsApi.js', () => ({
  listPlacements: vi.fn(),
  listApplications: vi.fn(),
  listLogEntries: vi.fn(),
  listFinalReports: vi.fn(),
  listDefenses: vi.fn(),
  listFinalGrades: vi.fn(),
  listChangeRequests: vi.fn(),
  listNotifications: vi.fn(),
  listStudents: vi.fn(),
  listMidtermEvaluations: vi.fn(),
  listSupervisorEvaluations: vi.fn(),
  listEvaluationCriteria: vi.fn(),
}))

describe('DashboardPage', () => {
  it('renders student progress summary with certificate download button', async () => {
    const placement = makePlacement({ status: 'COMPLETED' })
    imsApi.listPlacements.mockResolvedValue({ count: 1, results: [placement] })
    imsApi.listApplications.mockResolvedValue({ count: 2, results: [] })
    imsApi.listLogEntries.mockResolvedValue({ count: 8, results: [] })
    imsApi.listFinalReports.mockResolvedValue({
      count: 1,
      results: [{ id: 3, is_late: false, late_acknowledged_at: null }],
    })
    imsApi.listDefenses.mockResolvedValue({
      count: 1,
      results: [{ id: 4, status: 'COMPLETED', outcome: 'PASSED' }],
    })
    imsApi.listFinalGrades.mockResolvedValue({
      count: 1,
      results: [
        {
          placement: 101,
          letter_grade: 'A',
          status: 'FINALIZED',
          completion_certificate: {
            certificate_number: 'AMU-IMS-CERT-2027-000001',
            document: { id: 99 },
          },
        },
      ],
    })
    imsApi.listChangeRequests.mockResolvedValue({ count: 0, results: [] })
    imsApi.listNotifications.mockResolvedValue({ count: 2, results: [] })

    renderWithAuth(<DashboardPage />, { user: USERS.student, route: '/dashboard' })

    expect(await screen.findByText('Current internship placement')).toBeInTheDocument()
    expect(screen.getByText('Submitted on time')).toBeInTheDocument()
    expect(screen.getByText('Completed · Passed')).toBeInTheDocument()
    expect(screen.getByText('A (Finalized)')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Certificate' })).toBeInTheDocument()
  })

  it('loads Coordinator queues and exports placements CSV', async () => {
    const placement = makePlacement()
    imsApi.listStudents.mockResolvedValue({ count: 12, results: [] })
    imsApi.listApplications.mockResolvedValue({ count: 4, results: [] })
    imsApi.listPlacements.mockResolvedValue({ count: 6, results: [placement] })
    imsApi.listFinalReports.mockResolvedValue({ count: 1, results: [] })
    imsApi.listDefenses.mockResolvedValue({ count: 2, results: [] })
    imsApi.listFinalGrades.mockResolvedValue({ count: 3, results: [] })
    imsApi.listChangeRequests.mockResolvedValue({ count: 1, results: [] })
    imsApi.listNotifications.mockResolvedValue({ count: 5, results: [] })
    fetchAllPages.mockResolvedValue({ count: 1, results: [placement], truncated: false })

    renderWithAuth(<DashboardPage />, { user: USERS.coordinator, route: '/dashboard' })

    expect(await screen.findByText('Department students')).toBeInTheDocument()
    expect(screen.getByText('Late reports awaiting ack')).toBeInTheDocument()

    await userEvent.click(screen.getByRole('button', { name: 'Export placements CSV' }))

    expect(fetchAllPages).toHaveBeenCalledWith('/placements/')
    expect(downloadCsv).toHaveBeenCalledTimes(1)
    expect(await screen.findByText('Exported 1 of 1 placements.')).toBeInTheDocument()
  })

  it('renders the supervisor dashboard with evaluation queues', async () => {
    const placement = makePlacement()
    imsApi.listPlacements.mockResolvedValue({ count: 2, results: [placement] })
    imsApi.listSupervisorEvaluations.mockResolvedValue({ count: 1, results: [] })
    imsApi.listNotifications.mockResolvedValue({ count: 0, results: [] })

    renderWithAuth(<DashboardPage />, { user: USERS.supervisor, route: '/dashboard' })

    expect(await screen.findByText('Company interns')).toBeInTheDocument()
    expect(screen.getByText('Draft evaluations')).toBeInTheDocument()
    expect(screen.getByText('Your scoped placements')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Export placements CSV' })).not.toBeInTheDocument()
  })
})
