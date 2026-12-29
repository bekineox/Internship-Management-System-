import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import LogbooksPage from './LogbooksPage.jsx'
import SupervisorLogSummaryPage from './SupervisorLogSummaryPage.jsx'
import { usePlacementOptions } from '../../hooks/usePlacementOptions.js'
import * as imsApi from '../../services/imsApi.js'
import { makePlacement, renderWithAuth, USERS } from '../../test/testUtils.jsx'

vi.mock('../../hooks/usePlacementOptions.js', () => ({
  usePlacementOptions: vi.fn(),
}))

vi.mock('../../services/imsApi.js', () => ({
  listLogEntries: vi.fn(),
  createLogEntry: vi.fn(),
  updateLogEntry: vi.fn(),
  addLogEntryFeedback: vi.fn(),
  listAttendance: vi.fn(),
  createAttendance: vi.fn(),
  updateAttendance: vi.fn(),
  classifyAttendance: vi.fn(),
  getSupervisorLogSummary: vi.fn(),
}))

describe('LogbooksPage and SupervisorLogSummaryPage', () => {
  it('allows Student to create a log entry and Advisor to post feedback', async () => {
    const placement = makePlacement()
    usePlacementOptions.mockReturnValue({ placements: [placement], loading: false, reload: vi.fn() })
    imsApi.listLogEntries.mockResolvedValue({
      count: 1,
      next: null,
      previous: null,
      results: [
        {
          id: 50,
          placement: 101,
          entry_type: 'DAILY',
          entry_date: '2026-10-05',
          hours_worked: '8.0',
          activities: 'Built Django serializers',
          issues: '',
          feedback: [],
        },
      ],
    })
    imsApi.createLogEntry.mockResolvedValue({ id: 51 })
    imsApi.addLogEntryFeedback.mockResolvedValue({ id: 9 })

    const { unmount } = renderWithAuth(<LogbooksPage />, {
      user: USERS.student,
      route: '/logbooks',
    })
    await screen.findByText('Built Django serializers')
    await userEvent.type(screen.getByLabelText('Activities completed'), 'Tested API endpoints')
    await userEvent.click(screen.getByRole('button', { name: 'Submit log entry' }))

    expect(imsApi.createLogEntry).toHaveBeenCalledWith(
      expect.objectContaining({
        placement: 101,
        entry_type: 'DAILY',
        activities: 'Tested API endpoints',
      }),
    )
    unmount()

    renderWithAuth(<LogbooksPage />, { user: USERS.advisor, route: '/logbooks' })
    const fbInput = await screen.findByLabelText('Feedback for log entry 50')
    await userEvent.type(fbInput, 'Good progress on serializers.')
    await userEvent.click(screen.getByRole('button', { name: 'Post feedback' }))

    expect(imsApi.addLogEntryFeedback).toHaveBeenCalledWith(50, 'Good progress on serializers.')
  })

  it('allows Coordinator to classify an unexcused absence as excused', async () => {
    usePlacementOptions.mockReturnValue({
      placements: [makePlacement()],
      loading: false,
      reload: vi.fn(),
    })
    imsApi.listAttendance.mockResolvedValue({
      count: 1,
      next: null,
      previous: null,
      results: [
        {
          id: 77,
          placement: 101,
          attendance_date: '2026-10-10',
          status: 'ABSENT_UNEXCUSED',
          hours_worked: null,
          remarks: 'Medical clinic',
          classified_by: null,
          classified_by_name: null,
          classified_at: null,
        },
      ],
    })
    imsApi.classifyAttendance.mockResolvedValue({ id: 77, status: 'ABSENT_EXCUSED' })

    renderWithAuth(<LogbooksPage />, {
      user: USERS.coordinator,
      route: '/logbooks?tab=attendance',
    })

    await screen.findByText('Medical clinic')
    await userEvent.click(screen.getByRole('button', { name: 'Mark excused' }))

    expect(imsApi.classifyAttendance).toHaveBeenCalledWith(77, { status: 'ABSENT_EXCUSED' })
  })

  it('renders read-only supervisor log summaries', async () => {
    imsApi.getSupervisorLogSummary.mockResolvedValue({
      count: 1,
      next: null,
      previous: null,
      results: [
        {
          id: 101,
          status: 'OFFICIAL',
          start_date: '2026-10-01',
          end_date: '2027-01-31',
          student: { id: 10, student_number: 'AMU/1001/15', full_name: 'Abebe Kebede' },
          position: { id: 7, title: 'Backend Intern' },
          log_entry_count: 3,
          total_hours: '24.0',
          latest_entry_date: '2026-10-07',
          entries: [
            {
              id: 1,
              entry_date: '2026-10-07',
              entry_type: 'DAILY',
              hours_worked: '8.0',
              activities: 'Database indexing task',
              issues: '',
            },
          ],
        },
      ],
    })

    renderWithAuth(<SupervisorLogSummaryPage />, {
      user: USERS.supervisor,
      route: '/supervisor/log-summary',
    })

    expect(await screen.findByText('Database indexing task')).toBeInTheDocument()
    expect(screen.getByText('24.0 hrs')).toBeInTheDocument()
  })
})
