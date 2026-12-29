import { useCallback, useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'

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
import { fetchAllPages, getApiErrorMessage, getFieldErrors } from '../../services/api.js'
import {
  enterProvisionalGrade,
  finalizeGrade,
  listFinalGrades,
  proposeFinalGrade,
} from '../../services/imsApi.js'
import { ROLES } from '../../utils/constants.js'
import { downloadCsv, formatDateTime, placementLabel, todayInAddis } from '../../utils/format.js'

export default function GradesPage() {
  const { user } = useAuth()
  const [searchParams] = useSearchParams()
  const [placementFilter, setPlacementFilter] = useState(searchParams.get('placement') || '')
  const [statusFilter, setStatusFilter] = useState(searchParams.get('status') || '')
  const [page, setPage] = useState(1)
  const [items, setItems] = useState([])
  const [count, setCount] = useState(0)
  const [hasNext, setHasNext] = useState(false)
  const [hasPrev, setHasPrev] = useState(false)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [fieldErrors, setFieldErrors] = useState({})
  const [notice, setNotice] = useState('')
  const [exporting, setExporting] = useState(false)

  const isCoordinator = user?.role === ROLES.COORDINATOR
  const isAdvisor = user?.role === ROLES.ADVISOR
  const isUilAdmin = user?.role === ROLES.UIL_ADMIN
  const canEnterProvisional = isCoordinator || isAdvisor

  const { placements } = usePlacementOptions()
  const officialPlacements = placements.filter((p) => p.status === 'OFFICIAL')

  const [entryMode, setEntryMode] = useState(isAdvisor ? 'propose' : 'provisional')
  const [form, setForm] = useState({
    placement: searchParams.get('placement') || '',
    letter_grade: '',
    numeric_score: '',
    remarks: '',
    provisional_reason: '',
  })
  const [saving, setSaving] = useState(false)
  const [finalizingId, setFinalizingId] = useState(null)
  const [refreshKey, setRefreshKey] = useState(0)

  const activeGradePlacement =
    form.placement || (officialPlacements[0] ? String(officialPlacements[0].id) : '')

  const loadGrades = useCallback(() => {
    setLoading(true)
    setRefreshKey((k) => k + 1)
  }, [])

  useEffect(() => {
    let active = true
    listFinalGrades({
      page,
      placement: placementFilter,
      status: statusFilter,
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
        if (active) setError(getApiErrorMessage(err, 'Unable to load final grades.'))
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [page, placementFilter, statusFilter, refreshKey])

  const handleGradeSubmit = async (event) => {
    event.preventDefault()
    setError('')
    setFieldErrors({})
    setNotice('')

    if (!activeGradePlacement || !form.letter_grade.trim()) {
      setError('Select an official placement and enter a letter grade.')
      return
    }
    const basePayload = {
      letter_grade: form.letter_grade.trim(),
      numeric_score: form.numeric_score === '' ? null : form.numeric_score,
      remarks: form.remarks.trim(),
    }

    setSaving(true)
    try {
      if (entryMode === 'provisional') {
        await enterProvisionalGrade(activeGradePlacement, {
          ...basePayload,
          provisional_reason: form.provisional_reason.trim(),
        })
        setNotice(
          'Provisional grade saved. This does not complete the placement or issue a certificate.',
        )
      } else {
        await proposeFinalGrade(activeGradePlacement, basePayload)
        setNotice('Final grade proposed for Coordinator review and finalization.')
      }
      setForm((prev) => ({
        ...prev,
        letter_grade: '',
        numeric_score: '',
        remarks: '',
        provisional_reason: '',
      }))
      await loadGrades()
    } catch (err) {
      setFieldErrors(getFieldErrors(err))
      setError(getApiErrorMessage(err, 'Unable to save grade. Check prerequisites below.'))
    } finally {
      setSaving(false)
    }
  }

  const handleFinalize = async (placementId) => {
    setFinalizingId(placementId)
    setError('')
    setFieldErrors({})
    setNotice('')
    try {
      const result = await finalizeGrade(placementId)
      const certNum = result.completion_certificate?.certificate_number
      setNotice(
        `Grade finalized and placement completed.${
          certNum ? ` Certificate ${certNum} issued.` : ''
        }`,
      )
      await loadGrades()
    } catch (err) {
      setFieldErrors(getFieldErrors(err))
      setError(getApiErrorMessage(err, 'Unable to finalize grade. Check prerequisites.'))
    } finally {
      setFinalizingId(null)
    }
  }

  const handleExport = async () => {
    setExporting(true)
    setError('')
    setNotice('')
    try {
      const { results, count: total, truncated } = await fetchAllPages('/final-grades/', {
        placement: placementFilter,
        status: statusFilter,
      })
      const exportedAt = new Date().toISOString()
      downloadCsv(
        `amu-ims-grades-${todayInAddis()}.csv`,
        [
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
        ],
        results.map((g) => [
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
        ]),
      )
      setNotice(
        `Exported ${results.length} of ${total} grade record(s).${
          truncated ? ' Export reached the 2,000-row client limit.' : ''
        }`,
      )
    } catch (err) {
      setError(getApiErrorMessage(err, 'Unable to export grades CSV.'))
    } finally {
      setExporting(false)
    }
  }

  const canExport = isCoordinator || isUilAdmin

  return (
    <div>
      <PageHeader
        eyebrow="Completion & certification"
        title="Grades & Certificates"
        subtitle="Provisional grades (missing supervisor evaluation), advisor grade proposals, coordinator finalization, and completion certificate PDFs."
        actions={
          canExport && (
            <button
              type="button"
              className="btn btn-outline-primary btn-sm"
              onClick={handleExport}
              disabled={exporting}
            >
              {exporting ? 'Exporting…' : 'Export CSV'}
            </button>
          )
        }
      />

      {canEnterProvisional && officialPlacements.length > 0 && (
        <section className="card shadow-sm mb-4" aria-labelledby="grade-form-heading">
          <div className="card-body p-4">
            <div className="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-3">
              <h2 id="grade-form-heading" className="h6 mb-0">
                {entryMode === 'provisional' ? 'Enter provisional grade' : 'Propose final grade'}
              </h2>
              {isAdvisor && (
                <div className="btn-group btn-group-sm" role="group" aria-label="Grade entry mode">
                  <button
                    type="button"
                    className={`btn ${
                      entryMode === 'propose' ? 'btn-primary' : 'btn-outline-primary'
                    }`}
                    onClick={() => {
                      setEntryMode('propose')
                      setFieldErrors({})
                    }}
                  >
                    Propose final
                  </button>
                  <button
                    type="button"
                    className={`btn ${
                      entryMode === 'provisional' ? 'btn-primary' : 'btn-outline-primary'
                    }`}
                    onClick={() => {
                      setEntryMode('provisional')
                      setFieldErrors({})
                    }}
                  >
                    Provisional
                  </button>
                </div>
              )}
            </div>

            <p className="small text-secondary mb-3">
              {entryMode === 'provisional'
                ? 'Allowed only when no supervisor evaluation has been submitted yet. Does not complete the placement or issue a certificate. Absence-failure flag requires letter F.'
                : 'Requires an official placement, submitted supervisor evaluation, and final report. Absence-failure flag requires letter F.'}
            </p>

            <form onSubmit={handleGradeSubmit} noValidate>
              <div className="row g-3">
                <div className="col-md-5">
                  <label htmlFor="grade-placement" className="form-label small mb-1">
                    Official placement
                  </label>
                  <select
                    id="grade-placement"
                    className={`form-select form-select-sm ${
                      fieldErrors.placement || fieldErrors.status ? 'is-invalid' : ''
                    }`}
                    value={activeGradePlacement}
                    onChange={(e) => setForm((prev) => ({ ...prev, placement: e.target.value }))}
                    required
                  >
                    {officialPlacements.map((p) => (
                      <option key={p.id} value={p.id}>
                        {placementLabel(p)}
                        {p.absence_failure_triggered ? ' [ABSENCE RULE: F]' : ''}
                      </option>
                    ))}
                  </select>
                  <FieldError
                    error={
                      fieldErrors.placement ||
                      fieldErrors.status ||
                      fieldErrors.supervisor_evaluation ||
                      fieldErrors.final_report
                    }
                  />
                </div>
                <div className="col-sm-4 col-md-2">
                  <label htmlFor="grade-letter" className="form-label small mb-1">
                    Letter grade
                  </label>
                  <input
                    id="grade-letter"
                    type="text"
                    maxLength={5}
                    placeholder="e.g., A, B+, F"
                    className={`form-control form-control-sm ${
                      fieldErrors.letter_grade ? 'is-invalid' : ''
                    }`}
                    value={form.letter_grade}
                    onChange={(e) => setForm((prev) => ({ ...prev, letter_grade: e.target.value }))}
                    required
                  />
                  <FieldError error={fieldErrors.letter_grade} />
                </div>
                <div className="col-sm-4 col-md-2">
                  <label htmlFor="grade-numeric" className="form-label small mb-1">
                    Numeric (0–100, opt.)
                  </label>
                  <input
                    id="grade-numeric"
                    type="number"
                    step="0.01"
                    min="0"
                    max="100"
                    className={`form-control form-control-sm ${
                      fieldErrors.numeric_score ? 'is-invalid' : ''
                    }`}
                    value={form.numeric_score}
                    onChange={(e) =>
                      setForm((prev) => ({ ...prev, numeric_score: e.target.value }))
                    }
                  />
                  <FieldError error={fieldErrors.numeric_score} />
                </div>
                <div className="col-sm-4 col-md-3">
                  <label htmlFor="grade-remarks" className="form-label small mb-1">
                    Remarks (optional)
                  </label>
                  <input
                    id="grade-remarks"
                    type="text"
                    maxLength={2000}
                    className="form-control form-control-sm"
                    value={form.remarks}
                    onChange={(e) => setForm((prev) => ({ ...prev, remarks: e.target.value }))}
                  />
                </div>
                {entryMode === 'provisional' && (
                  <div className="col-12">
                    <label htmlFor="grade-reason" className="form-label small mb-1">
                      Provisional reason (required)
                    </label>
                    <input
                      id="grade-reason"
                      type="text"
                      maxLength={2000}
                      className={`form-control form-control-sm ${
                        fieldErrors.provisional_reason ? 'is-invalid' : ''
                      }`}
                      placeholder="e.g., Pending delayed host-company supervisor evaluation"
                      value={form.provisional_reason}
                      onChange={(e) =>
                        setForm((prev) => ({ ...prev, provisional_reason: e.target.value }))
                      }
                      required
                    />
                    <FieldError error={fieldErrors.provisional_reason} />
                  </div>
                )}
                <div className="col-12">
                  <button type="submit" className="btn btn-primary btn-sm" disabled={saving}>
                    {saving
                      ? 'Saving…'
                      : entryMode === 'provisional'
                        ? 'Save provisional grade'
                        : 'Submit grade proposal'}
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
              <label htmlFor="grade-placement-filter" className="form-label small mb-1">
                Placement
              </label>
              <select
                id="grade-placement-filter"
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
              <label htmlFor="grade-status-filter" className="form-label small mb-1">
                Grade status
              </label>
              <select
                id="grade-status-filter"
                className="form-select form-select-sm"
                value={statusFilter}
                onChange={(e) => {
                  setStatusFilter(e.target.value)
                  setPage(1)
                }}
              >
                <option value="">All statuses</option>
                <option value="PROVISIONAL">Provisional</option>
                <option value="PROPOSED">Proposed</option>
                <option value="FINALIZED">Finalized</option>
              </select>
            </div>
          </div>
        </div>
      </div>

      <ErrorAlert message={error} onRetry={loadGrades} onDismiss={() => setError('')} />
      <SuccessAlert message={notice} onDismiss={() => setNotice('')} />

      {Object.keys(fieldErrors).length > 0 && (
        <div className="alert alert-warning small" role="alert">
          <strong>Prerequisite / validation details:</strong>{' '}
          {Object.entries(fieldErrors)
            .map(([k, v]) => `${k.replaceAll('_', ' ')}: ${v}`)
            .join(' · ')}
        </div>
      )}

      {loading ? (
        <LoadingState label="Loading grades…" />
      ) : items.length === 0 ? (
        <EmptyState
          title="No grade records found"
          description="Provisional, proposed, and finalized internship grades appear here."
        />
      ) : (
        <div className="d-flex flex-column gap-3">
          {items.map((grade) => {
            const cert = grade.completion_certificate
            return (
              <article key={grade.placement} className="card shadow-sm">
                <div className="card-body p-4">
                  <div className="d-flex flex-wrap justify-content-between align-items-start gap-2 mb-2">
                    <div>
                      <h2 className="h6 mb-1">
                        {grade.student?.full_name}{' '}
                        <span className="small text-secondary fw-normal">
                          ({grade.student?.student_number}) · Placement #{grade.placement}
                        </span>
                      </h2>
                      <p className="small text-secondary mb-0">
                        {grade.position?.company?.name} · {grade.position?.title}
                      </p>
                    </div>
                    <div className="d-flex flex-wrap align-items-center gap-2">
                      <span className="badge text-bg-dark fs-6">{grade.letter_grade}</span>
                      {grade.numeric_score !== null && grade.numeric_score !== undefined && (
                        <span className="small fw-semibold">{grade.numeric_score} / 100</span>
                      )}
                      <StatusBadge status={grade.status} />
                    </div>
                  </div>

                  <div className="row g-2 small text-secondary mb-2">
                    <div className="col-sm-6">
                      Entered by: <strong>{grade.entered_by_name || '—'}</strong> (
                      {formatDateTime(grade.entered_at)})
                    </div>
                    {grade.finalized_at && (
                      <div className="col-sm-6">
                        Finalized by: <strong>{grade.finalized_by_name || '—'}</strong> (
                        {formatDateTime(grade.finalized_at)})
                      </div>
                    )}
                  </div>

                  {grade.provisional_reason && (
                    <p className="small mb-2">
                      <strong>Provisional reason:</strong> {grade.provisional_reason}
                    </p>
                  )}
                  {grade.remarks && (
                    <p className="small mb-2">
                      <strong>Remarks:</strong> {grade.remarks}
                    </p>
                  )}

                  {isCoordinator && grade.status === 'PROPOSED' && (
                    <div className="inline-panel mt-3 d-flex flex-wrap justify-content-between align-items-center gap-2">
                      <div className="small">
                        Finalizing completes placement #{grade.placement} and automatically issues a
                        completion certificate PDF (requires submitted supervisor evaluation, final
                        report + late acknowledgement if late, passing latest defense, and absence
                        rule compliance).
                      </div>
                      <button
                        type="button"
                        className="btn btn-primary btn-sm text-nowrap"
                        onClick={() => handleFinalize(grade.placement)}
                        disabled={finalizingId === grade.placement}
                      >
                        {finalizingId === grade.placement
                          ? 'Finalizing…'
                          : 'Finalize & issue certificate'}
                      </button>
                    </div>
                  )}

                  {cert && (
                    <div className="inline-panel mt-3 d-flex flex-wrap justify-content-between align-items-center gap-2">
                      <div className="small">
                        <div className="fw-semibold">
                          Completion Certificate: {cert.certificate_number}
                        </div>
                        <div className="text-secondary">
                          Issued {formatDateTime(cert.issued_at)} by {cert.issued_by_name || '—'}{' '}
                          (placeholder template pending official AMU confirmation)
                        </div>
                      </div>
                      <DocumentDownloadButton
                        documentId={cert.document?.id}
                        filename={`${cert.certificate_number}.pdf`}
                        label="Download certificate PDF"
                        className="btn btn-primary btn-sm"
                        onError={setError}
                      />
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
