import { useState } from 'react'

import { fetchAllPages, getApiErrorMessage } from '../../services/api.js'
import { downloadCsv, todayInAddis } from '../../utils/format.js'

const PLACEMENT_HEADERS = [
  'Placement ID',
  'Student Number',
  'Student Name',
  'Department',
  'Company',
  'Position',
  'Status',
  'Start Date',
  'End Date',
  'Report Deadline',
  'Advisor',
  'Absence Failure Flag',
  'Exported At (UTC)',
]

const GRADE_HEADERS = [
  'Placement ID',
  'Student Number',
  'Student Name',
  'Department',
  'Company',
  'Position',
  'Grade Status',
  'Letter Grade',
  'Numeric Score',
  'Entered By',
  'Finalized By',
  'Certificate Number',
  'Exported At (UTC)',
]

export function useDashboardExport({ setError }) {
  const [exporting, setExporting] = useState('')
  const [notice, setNotice] = useState('')

  const exportPlacements = async () => {
    setExporting('placements')
    setError('')
    setNotice('')
    try {
      const { results, count, truncated } = await fetchAllPages('/placements/')
      const exportedAt = new Date().toISOString()
      const rows = results.map((p) => [
        p.id,
        p.student?.student_number || '',
        p.student?.full_name || '',
        p.student?.department?.name || '',
        p.position?.company?.name || '',
        p.position?.title || '',
        p.status,
        p.start_date,
        p.end_date,
        p.report_deadline || '',
        p.advisor?.advisor_name || '',
        p.absence_failure_triggered ? 'YES' : 'NO',
        exportedAt,
      ])
      downloadCsv(`amu-ims-placements-${todayInAddis()}.csv`, PLACEMENT_HEADERS, rows)
      setNotice(
        `Exported ${results.length} of ${count} placements.${
          truncated ? ' Export reached the 2,000-row client limit.' : ''
        }`,
      )
    } catch (err) {
      setError(getApiErrorMessage(err, 'Unable to export placements CSV.'))
    } finally {
      setExporting('')
    }
  }

  const exportGrades = async () => {
    setExporting('grades')
    setError('')
    setNotice('')
    try {
      const { results, count, truncated } = await fetchAllPages('/final-grades/')
      const exportedAt = new Date().toISOString()
      const rows = results.map((g) => [
        g.placement,
        g.student?.student_number || '',
        g.student?.full_name || '',
        g.student?.department?.name || '',
        g.position?.company?.name || '',
        g.position?.title || '',
        g.status,
        g.letter_grade,
        g.numeric_score ?? '',
        g.entered_by_name || '',
        g.finalized_by_name || '',
        g.completion_certificate?.certificate_number || '',
        exportedAt,
      ])
      downloadCsv(`amu-ims-grades-${todayInAddis()}.csv`, GRADE_HEADERS, rows)
      setNotice(
        `Exported ${results.length} of ${count} grade records.${
          truncated ? ' Export reached the 2,000-row client limit.' : ''
        }`,
      )
    } catch (err) {
      setError(getApiErrorMessage(err, 'Unable to export grades CSV.'))
    } finally {
      setExporting('')
    }
  }

  return { exporting, notice, setNotice, exportPlacements, exportGrades }
}
