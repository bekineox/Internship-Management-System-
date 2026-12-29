import { useCallback, useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'

import { useAuth } from '../../auth/useAuth.js'
import {
  DocumentDownloadButton,
  EmptyState,
  ErrorAlert,
  FieldError,
  LoadingState,
  PageHeader,
  Pagination,
  StatusBadge,
  SuccessAlert,
} from '../../components/UiPrimitives.jsx'
import { usePlacementOptions } from '../../hooks/usePlacementOptions.js'
import { getApiErrorMessage, getFieldErrors } from '../../services/api.js'
import {
  acknowledgeLateReport,
  listFinalReports,
  uploadFinalReport,
} from '../../services/imsApi.js'
import { ROLES } from '../../utils/constants.js'
import { formatBytes, formatDate, formatDateTime, placementLabel } from '../../utils/format.js'

export default function FinalReportsPage() {
  const { user } = useAuth()
  const [searchParams] = useSearchParams()
  const [placementFilter, setPlacementFilter] = useState(searchParams.get('placement') || '')
  const [lateFilter, setLateFilter] = useState(searchParams.get('is_late') || '')
  const [ackFilter, setAckFilter] = useState(searchParams.get('acknowledged') || '')
  const [page, setPage] = useState(1)
  const [items, setItems] = useState([])
  const [count, setCount] = useState(0)
  const [hasNext, setHasNext] = useState(false)
  const [hasPrev, setHasPrev] = useState(false)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [fieldErrors, setFieldErrors] = useState({})
  const [notice, setNotice] = useState('')

  const { placements } = usePlacementOptions()
  const officialPlacements = placements.filter((p) => p.status === 'OFFICIAL')

  const isStudent = user?.role === ROLES.STUDENT
  const isCoordinator = user?.role === ROLES.COORDINATOR

  // Upload form (Student)
  const [uploadPlacementId, setUploadPlacementId] = useState(searchParams.get('placement') || '')
  const [selectedFile, setSelectedFile] = useState(null)
  const [uploading, setUploading] = useState(false)

  // Acknowledge note drafts (Coordinator)
  const [ackNotes, setAckNotes] = useState({})
  const [ackBusyId, setAckBusyId] = useState(null)
  const [refreshKey, setRefreshKey] = useState(0)

  const activeUploadPlacementId =
    uploadPlacementId || (officialPlacements[0] ? String(officialPlacements[0].id) : '')

  const loadReports = useCallback(() => {
    setLoading(true)
    setRefreshKey((k) => k + 1)
  }, [])

  useEffect(() => {
    let active = true
    listFinalReports({
      page,
      placement: placementFilter,
      is_late: lateFilter,
      acknowledged: ackFilter,
    })
      .then((data) => {
        if (!active) return
        setError('')
        setItems(data.results || [])
        setCount(data.count || 0)
        setHasNext(Boolean(data.next))
        setHasPrev(Boolean(data.previous))
      })
      .catch((err) => {
        if (active) setError(getApiErrorMessage(err, 'Unable to load final reports.'))
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [page, placementFilter, lateFilter, ackFilter, refreshKey])

  const handleUpload = async (event) => {
    event.preventDefault()
    setError('')
    setFieldErrors({})
    setNotice('')

    if (!activeUploadPlacementId) {
      setFieldErrors({ placement: 'Select an official placement.' })
      return
    }
    if (!selectedFile) {
      setFieldErrors({ file: 'Choose a PDF file to upload.' })
      return
    }
    if (!selectedFile.name.toLowerCase().endsWith('.pdf')) {
      setFieldErrors({ file: 'Only PDF files are accepted for final reports.' })
      return
    }

    setUploading(true)
    try {
      const result = await uploadFinalReport(activeUploadPlacementId, selectedFile)
      setSelectedFile(null)
      event.target.reset()
      setNotice(
        result.is_late
          ? 'Final report uploaded and flagged as late. Coordinator acknowledgement is required before grading.'
          : 'Final report uploaded on time.',
      )
      await loadReports()
    } catch (err) {
      setFieldErrors(getFieldErrors(err))
      setError(getApiErrorMessage(err, 'Unable to upload final report.'))
    } finally {
      setUploading(false)
    }
  }

  const handleAcknowledge = async (reportId) => {
    setAckBusyId(reportId)
    setError('')
    setNotice('')
    try {
      await acknowledgeLateReport(reportId, (ackNotes[reportId] || '').trim())
      setAckNotes((prev) => ({ ...prev, [reportId]: '' }))
      setNotice(`Late submission acknowledged for report #${reportId}.`)
      await loadReports()
    } catch (err) {
      setError(getApiErrorMessage(err, 'Unable to acknowledge late report.'))
    } finally {
      setAckBusyId(null)
    }
  }

  return (
    <div>
      <PageHeader
        eyebrow="Submission & review"
        title="Final Reports"
        subtitle="Upload PDF final internship reports, track deadline lateness in Africa/Addis_Ababa time, and acknowledge late submissions."
      />

      {isStudent && officialPlacements.length > 0 && (
        <section className="card shadow-sm mb-4" aria-labelledby="upload-report-heading">
          <div className="card-body p-4">
            <h2 id="upload-report-heading" className="h6 mb-2">
              Upload or replace final report (PDF only)
            </h2>
            <p className="small text-secondary mb-3">
              Your coordinator must set a report deadline before upload. Replacing a report keeps
              the prior PDF as history and resets any previous late acknowledgement.
            </p>
            <form onSubmit={handleUpload} noValidate>
              <div className="row g-3 align-items-end">
                <div className="col-md-5">
                  <label htmlFor="report-upload-placement" className="form-label small mb-1">
                    Placement
                  </label>
                  <select
                    id="report-upload-placement"
                    className={`form-select form-select-sm ${
                      fieldErrors.placement ? 'is-invalid' : ''
                    }`}
                    value={activeUploadPlacementId}
                    onChange={(e) => setUploadPlacementId(e.target.value)}
                    required
                  >
                    {officialPlacements.map((p) => (
                      <option key={p.id} value={p.id}>
                        {placementLabel(p)} — deadline: {formatDate(p.report_deadline)}
                      </option>
                    ))}
                  </select>
                  <FieldError error={fieldErrors.placement || fieldErrors.report_deadline} />
                </div>
                <div className="col-md-5">
                  <label htmlFor="report-file-input" className="form-label small mb-1">
                    Report PDF (max 5 MB)
                  </label>
                  <input
                    id="report-file-input"
                    type="file"
                    accept="application/pdf,.pdf"
                    className={`form-control form-control-sm ${
                      fieldErrors.file ? 'is-invalid' : ''
                    }`}
                    onChange={(e) => setSelectedFile(e.target.files?.[0] || null)}
                    required
                  />
                  <FieldError error={fieldErrors.file} />
                </div>
                <div className="col-md-2">
                  <button
                    type="submit"
                    className="btn btn-primary btn-sm w-100"
                    disabled={uploading}
                  >
                    {uploading ? 'Uploading…' : 'Upload PDF'}
                  </button>
                </div>
              </div>
            </form>
          </div>
        </section>
      )}

      {/* Filters */}
      <div className="card shadow-sm mb-3">
        <div className="card-body py-3">
          <div className="row g-2 align-items-end">
            <div className="col-md-5">
              <label htmlFor="report-placement-filter" className="form-label small mb-1">
                Placement
              </label>
              <select
                id="report-placement-filter"
                className="form-select form-select-sm"
                value={placementFilter}
                onChange={(e) => {
                  setPlacementFilter(e.target.value)
                  setPage(1)
                }}
              >
                <option value="">All scoped placements</option>
                {placements.map((p) => (
                  <option key={p.id} value={p.id}>
                    {placementLabel(p)}
                  </option>
                ))}
              </select>
            </div>
            <div className="col-sm-4 col-md-3">
              <label htmlFor="report-late-filter" className="form-label small mb-1">
                Timeliness
              </label>
              <select
                id="report-late-filter"
                className="form-select form-select-sm"
                value={lateFilter}
                onChange={(e) => {
                  setLateFilter(e.target.value)
                  setPage(1)
                }}
              >
                <option value="">All</option>
                <option value="true">Late only</option>
                <option value="false">On time only</option>
              </select>
            </div>
            <div className="col-sm-4 col-md-3">
              <label htmlFor="report-ack-filter" className="form-label small mb-1">
                Late acknowledgement
              </label>
              <select
                id="report-ack-filter"
                className="form-select form-select-sm"
                value={ackFilter}
                onChange={(e) => {
                  setAckFilter(e.target.value)
                  setPage(1)
                }}
              >
                <option value="">All</option>
                <option value="true">Acknowledged</option>
                <option value="false">Not acknowledged</option>
              </select>
            </div>
          </div>
        </div>
      </div>

      <ErrorAlert message={error} onRetry={loadReports} onDismiss={() => setError('')} />
      <SuccessAlert message={notice} onDismiss={() => setNotice('')} />

      {loading ? (
        <LoadingState label="Loading final reports…" />
      ) : items.length === 0 ? (
        <EmptyState
          title="No final reports found"
          description={
            isCoordinator
              ? 'Ensure students have report deadlines set on their placement detail page.'
              : 'Submitted final report PDFs appear here.'
          }
          action={
            isCoordinator && (
              <Link to="/placements?status=OFFICIAL" className="btn btn-outline-primary btn-sm">
                Manage placement deadlines
              </Link>
            )
          }
        />
      ) : (
        <div className="d-flex flex-column gap-3">
          {items.map((report) => {
            const needsAck = report.is_late && !report.late_acknowledged_at
            return (
              <article key={report.id} className="card shadow-sm">
                <div className="card-body p-4">
                  <div className="d-flex flex-wrap justify-content-between align-items-start gap-2 mb-2">
                    <div>
                      <h2 className="h6 mb-1">
                        {report.student_name}{' '}
                        <span className="small text-secondary fw-normal">
                          ({report.student_number}) · Placement #{report.placement}
                        </span>
                      </h2>
                      <p className="small text-secondary mb-0">
                        {report.company_name} · Submitted {formatDateTime(report.submitted_at)}{' '}
                        (local date: {formatDate(report.submitted_local_date)})
                      </p>
                    </div>
                    <div className="d-flex flex-wrap gap-2 align-items-center">
                      <StatusBadge
                        tone={report.is_late ? 'danger' : 'ok'}
                        label={report.is_late ? 'Late submission' : 'On time'}
                      />
                      {report.is_late && (
                        <StatusBadge
                          tone={report.late_acknowledged_at ? 'ok' : 'warn'}
                          label={
                            report.late_acknowledged_at
                              ? 'Late acknowledged'
                              : 'Awaiting acknowledgement'
                          }
                        />
                      )}
                    </div>
                  </div>

                  <div className="d-flex flex-wrap align-items-center justify-content-between gap-2 pt-2 border-top small">
                    <div>
                      <strong>File:</strong> {report.document?.original_filename || 'final-report.pdf'}{' '}
                      <span className="text-secondary">
                        ({formatBytes(report.document?.size_bytes)})
                      </span>
                      {report.late_acknowledged_at && (
                        <div className="text-secondary mt-1">
                          Acknowledged by {report.late_acknowledged_by_name} at{' '}
                          {formatDateTime(report.late_acknowledged_at)}
                        </div>
                      )}
                    </div>
                    <DocumentDownloadButton
                      documentId={report.document?.id}
                      filename={report.document?.original_filename || `report-${report.id}.pdf`}
                      label="Download PDF"
                      onError={setError}
                    />
                  </div>

                  {isCoordinator && needsAck && (
                    <div className="inline-panel mt-3">
                      <div className="row g-2 align-items-end">
                        <div className="col-md-8">
                          <label
                            htmlFor={`ack-note-${report.id}`}
                            className="form-label small mb-1"
                          >
                            Acknowledgement note (optional)
                          </label>
                          <input
                            id={`ack-note-${report.id}`}
                            type="text"
                            className="form-control form-control-sm"
                            maxLength={2000}
                            value={ackNotes[report.id] || ''}
                            onChange={(e) =>
                              setAckNotes((prev) => ({ ...prev, [report.id]: e.target.value }))
                            }
                            placeholder="e.g., Accepted late submission with department approval"
                          />
                        </div>
                        <div className="col-md-4">
                          <button
                            type="button"
                            className="btn btn-primary btn-sm w-100"
                            onClick={() => handleAcknowledge(report.id)}
                            disabled={ackBusyId === report.id}
                          >
                            {ackBusyId === report.id ? 'Saving…' : 'Acknowledge late report'}
                          </button>
                        </div>
                      </div>
                    </div>
                  )}
                </div>
              </article>
            )
          })}
        </div>
      )}

      <Pagination
        page={page}
        count={count}
        hasNext={hasNext}
        hasPrev={hasPrev}
        onPageChange={setPage}
      />
    </div>
  )
}
