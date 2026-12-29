import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import FinalReportsPage from './FinalReportsPage.jsx'
import { usePlacementOptions } from '../../hooks/usePlacementOptions.js'
import * as imsApi from '../../services/imsApi.js'
import { makePlacement, renderWithAuth, USERS } from '../../test/testUtils.jsx'

vi.mock('../../hooks/usePlacementOptions.js', () => ({
  usePlacementOptions: vi.fn(),
}))

vi.mock('../../services/imsApi.js', () => ({
  listFinalReports: vi.fn(),
  uploadFinalReport: vi.fn(),
  acknowledgeLateReport: vi.fn(),
}))

describe('FinalReportsPage', () => {
  it('validates PDF-only upload for Student and calls uploadFinalReport', async () => {
    usePlacementOptions.mockReturnValue({
      placements: [makePlacement()],
      loading: false,
      reload: vi.fn(),
    })
    imsApi.listFinalReports.mockResolvedValue({ count: 0, results: [] })
    imsApi.uploadFinalReport.mockResolvedValue({ id: 12, is_late: true })

    renderWithAuth(<FinalReportsPage />, { user: USERS.student, route: '/reports' })

    const fileInput = await screen.findByLabelText('Report PDF (max 5 MB)')
    const pdfFile = new File(['%PDF-1.4 content'], 'final-report.pdf', { type: 'application/pdf' })
    await userEvent.upload(fileInput, pdfFile)
    await userEvent.click(screen.getByRole('button', { name: 'Upload PDF' }))

    expect(imsApi.uploadFinalReport).toHaveBeenCalledWith('101', pdfFile)
    expect(await screen.findByText(/flagged as late/i)).toBeInTheDocument()
  })

  it('allows Coordinator to acknowledge a late report with note', async () => {
    usePlacementOptions.mockReturnValue({
      placements: [makePlacement()],
      loading: false,
      reload: vi.fn(),
    })
    imsApi.listFinalReports.mockResolvedValue({
      count: 1,
      results: [
        {
          id: 21,
          placement: 101,
          student_name: 'Abebe Kebede',
          student_number: 'AMU/1001/15',
          company_name: 'Blue Nile Tech',
          submitted_at: '2027-01-27T10:00:00Z',
          submitted_local_date: '2027-01-27',
          is_late: true,
          late_acknowledged_at: null,
          late_acknowledged_by_name: null,
          document: { id: 60, original_filename: 'report.pdf', size_bytes: 2048 },
        },
      ],
    })
    imsApi.acknowledgeLateReport.mockResolvedValue({ id: 21, late_acknowledged_at: '2027-01-28T09:00:00Z' })

    renderWithAuth(<FinalReportsPage />, { user: USERS.coordinator, route: '/reports' })

    const noteInput = await screen.findByLabelText('Acknowledgement note (optional)')
    await userEvent.type(noteInput, 'Approved late due to power outage')
    await userEvent.click(screen.getByRole('button', { name: 'Acknowledge late report' }))

    expect(imsApi.acknowledgeLateReport).toHaveBeenCalledWith(
      21,
      'Approved late due to power outage',
    )
    expect(await screen.findByText('Late submission acknowledged for report #21.')).toBeInTheDocument()
  })
})
