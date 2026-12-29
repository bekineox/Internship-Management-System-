import { useCallback, useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'

import { useAuth } from '../../auth/useAuth.js'
import {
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
  createEvaluationCriterion,
  createMidtermEvaluation,
  createSupervisorEvaluation,
  listEvaluationCriteria,
  listMidtermEvaluations,
  listSupervisorEvaluations,
  submitSupervisorEvaluation,
  updateEvaluationCriterion,
  updateSupervisorEvaluation,
} from '../../services/imsApi.js'
import { ROLES } from '../../utils/constants.js'
import { formatDate, formatDateTime, placementLabel, todayInAddis } from '../../utils/format.js'

export default function EvaluationsPage() {
  const { user } = useAuth()
  const [searchParams, setSearchParams] = useSearchParams()

  const isStudent = user?.role === ROLES.STUDENT
  const isAdvisor = user?.role === ROLES.ADVISOR
  const isSupervisor = user?.role === ROLES.SUPERVISOR
  const isUilAdmin = user?.role === ROLES.UIL_ADMIN

  const allowedTabs = isSupervisor
    ? ['supervisor', 'criteria']
    : isStudent
      ? ['midterm', 'supervisor']
      : ['midterm', 'supervisor', 'criteria']

  const requestedTab = searchParams.get('tab')
  const [tab, setTab] = useState(
    allowedTabs.includes(requestedTab) ? requestedTab : allowedTabs[0],
  )
  const [placementFilter, setPlacementFilter] = useState(searchParams.get('placement') || '')
  const [statusFilter, setStatusFilter] = useState(searchParams.get('status') || '')
  const [criteriaSearch, setCriteriaSearch] = useState('')
  const [criteriaActiveFilter, setCriteriaActiveFilter] = useState('')
  const [page, setPage] = useState(1)

  const [midterms, setMidterms] = useState([])
  const [supEvaluations, setSupEvaluations] = useState([])
  const [criteria, setCriteria] = useState([])
  const [activeCriteriaAll, setActiveCriteriaAll] = useState([])
  const [count, setCount] = useState(0)
  const [hasNext, setHasNext] = useState(false)
  const [hasPrev, setHasPrev] = useState(false)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [fieldErrors, setFieldErrors] = useState({})
  const [notice, setNotice] = useState('')

  const { placements } = usePlacementOptions()
  const officialPlacements = placements.filter((p) => p.status === 'OFFICIAL')
  const evaluablePlacements = placements.filter((p) =>
    ['OFFICIAL', 'COMPLETED'].includes(p.status),
  )
  const firstOfficialId = officialPlacements[0] ? String(officialPlacements[0].id) : ''
  const firstEvaluableId = evaluablePlacements[0] ? String(evaluablePlacements[0].id) : ''

  // Mid-term create form (Advisor)
  const [midtermForm, setMidtermForm] = useState({
    placement: searchParams.get('placement') || '',
    evaluation_date: todayInAddis(),
    comments: '',
  })
  const [savingMidterm, setSavingMidterm] = useState(false)

  // Supervisor evaluation create/edit form
  const [editingEvalId, setEditingEvalId] = useState(null)
  const [evalForm, setEvalForm] = useState({
    placement: searchParams.get('placement') || '',
    evaluation_date: '',
    comments: '',
    scores: {},
  })
  const [savingEval, setSavingEval] = useState(false)
  const [submittingEvalId, setSubmittingEvalId] = useState(null)

  // Criteria create/edit form (UIL Admin)
  const [editingCriterionId, setEditingCriterionId] = useState(null)
  const [criterionForm, setCriterionForm] = useState({
    code: '',
    name: '',
    description: '',
    max_score: '10.00',
    display_order: '0',
    is_active: true,
  })
  const [savingCriterion, setSavingCriterion] = useState(false)
  const [refreshKey, setRefreshKey] = useState(0)

  const activeMidtermPlacement = midtermForm.placement || firstOfficialId
  const activeEvalPlacement = evalForm.placement || firstEvaluableId

  useEffect(() => {
    if (!isSupervisor) return
    let active = true
    fetchAllPages('/evaluation-criteria/', { is_active: true })
      .then(({ results }) => {
        if (active) setActiveCriteriaAll(results)
      })
      .catch(() => {
        if (active) setActiveCriteriaAll([])
      })
    return () => {
      active = false
    }
  }, [isSupervisor])

  const loadData = useCallback(() => {
    setLoading(true)
    setRefreshKey((k) => k + 1)
  }, [])

  useEffect(() => {
    let active = true
    const request =
      tab === 'midterm'
        ? listMidtermEvaluations({ page, placement: placementFilter })
        : tab === 'supervisor'
          ? listSupervisorEvaluations({
              page,
              placement: placementFilter,
              status: statusFilter,
            })
          : listEvaluationCriteria({
              page,
              search: criteriaSearch.trim(),
              is_active: criteriaActiveFilter,
            })

    request
      .then((data) => {
        if (!active) return
        setError('')
        if (tab === 'midterm') {
          setMidterms(data.results || [])
        } else if (tab === 'supervisor') {
          setSupEvaluations(data.results || [])
        } else {
          setCriteria(data.results || [])
        }
        setCount(data.count || 0)
        setHasNext(Boolean(data.next))
        setHasPrev(Boolean(data.previous))
      })
      .catch((err) => {
        if (active) setError(getApiErrorMessage(err, 'Unable to load evaluation records.'))
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [tab, page, placementFilter, statusFilter, criteriaSearch, criteriaActiveFilter, refreshKey])

  const switchTab = (nextTab) => {
    setTab(nextTab)
    setPage(1)
    setError('')
    setFieldErrors({})
    setNotice('')
    const next = { tab: nextTab }
    if (placementFilter) next.placement = placementFilter
    setSearchParams(next, { replace: true })
  }

  const handleMidtermSubmit = async (event) => {
    event.preventDefault()
    setError('')
    setFieldErrors({})
    setNotice('')
    setSavingMidterm(true)
    try {
      await createMidtermEvaluation({
        placement: Number(activeMidtermPlacement),
        evaluation_date: midtermForm.evaluation_date,
        comments: midtermForm.comments,
      })
      setMidtermForm((prev) => ({ ...prev, comments: '' }))
      setNotice('Mid-term check-in recorded.')
      await loadData()
    } catch (err) {
      setFieldErrors(getFieldErrors(err))
      setError(getApiErrorMessage(err, 'Unable to record mid-term check-in.'))
    } finally {
      setSavingMidterm(false)
    }
  }

  const buildScoresPayload = () =>
    Object.entries(evalForm.scores)
      .filter(([, value]) => value !== '' && value !== null && value !== undefined)
      .map(([criterionId, score]) => ({
        criterion: Number(criterionId),
        score: String(score),
      }))

  const resetEvalForm = () => {
    setEditingEvalId(null)
    setEvalForm({
      placement: evaluablePlacements[0] ? String(evaluablePlacements[0].id) : '',
      evaluation_date: '',
      comments: '',
      scores: {},
    })
  }

  const handleEvalSave = async (event) => {
    event.preventDefault()
    setError('')
    setFieldErrors({})
    setNotice('')
    setSavingEval(true)
    const scores = buildScoresPayload()
    try {
      if (editingEvalId) {
        await updateSupervisorEvaluation(editingEvalId, {
          evaluation_date: evalForm.evaluation_date || null,
          comments: evalForm.comments,
          scores,
        })
        setNotice('Supervisor evaluation draft updated.')
      } else {
        await createSupervisorEvaluation({
          placement: Number(activeEvalPlacement),
          evaluation_date: evalForm.evaluation_date || null,
          comments: evalForm.comments,
          scores,
        })
        setNotice('Supervisor evaluation draft created.')
      }
      resetEvalForm()
      await loadData()
    } catch (err) {
      setFieldErrors(getFieldErrors(err))
      setError(getApiErrorMessage(err, 'Unable to save supervisor evaluation draft.'))
    } finally {
      setSavingEval(false)
    }
  }

  const startEditEval = (evaluation) => {
    const scoreMap = {}
    ;(evaluation.scores || []).forEach((item) => {
      scoreMap[item.criterion] = String(item.score)
    })
    setEditingEvalId(evaluation.id)
    setEvalForm({
      placement: String(evaluation.placement),
      evaluation_date: evaluation.evaluation_date || '',
      comments: evaluation.comments || '',
      scores: scoreMap,
    })
    setFieldErrors({})
    setError('')
    setNotice('')
  }

  const handleSubmitEval = async (evaluationId) => {
    setSubmittingEvalId(evaluationId)
    setError('')
    setFieldErrors({})
    setNotice('')
    try {
      await submitSupervisorEvaluation(evaluationId)
      setNotice('Supervisor evaluation submitted and locked.')
      if (editingEvalId === evaluationId) resetEvalForm()
      await loadData()
    } catch (err) {
      setFieldErrors(getFieldErrors(err))
      setError(getApiErrorMessage(err, 'Unable to submit evaluation. Check date and scores.'))
    } finally {
      setSubmittingEvalId(null)
    }
  }

  const resetCriterionForm = () => {
    setEditingCriterionId(null)
    setCriterionForm({
      code: '',
      name: '',
      description: '',
      max_score: '10.00',
      display_order: '0',
      is_active: true,
    })
  }

  const handleCriterionSubmit = async (event) => {
    event.preventDefault()
    setError('')
    setFieldErrors({})
    setNotice('')
    setSavingCriterion(true)
    const payload = {
      code: criterionForm.code.trim(),
      name: criterionForm.name.trim(),
      description: criterionForm.description.trim(),
      max_score: criterionForm.max_score,
      display_order: Number(criterionForm.display_order || 0),
      is_active: criterionForm.is_active,
    }
    try {
      if (editingCriterionId) {
        await updateEvaluationCriterion(editingCriterionId, payload)
        setNotice('Evaluation criterion updated.')
      } else {
        await createEvaluationCriterion(payload)
        setNotice('Evaluation criterion created.')
      }
      resetCriterionForm()
      await loadData()
    } catch (err) {
      setFieldErrors(getFieldErrors(err))
      setError(getApiErrorMessage(err, 'Unable to save evaluation criterion.'))
    } finally {
      setSavingCriterion(false)
    }
  }

  const startEditCriterion = (item) => {
    setEditingCriterionId(item.id)
    setCriterionForm({
      code: item.code,
      name: item.name,
      description: item.description || '',
      max_score: String(item.max_score),
      display_order: String(item.display_order ?? 0),
      is_active: Boolean(item.is_active),
    })
    setFieldErrors({})
    setNotice('')
  }

  return (
    <div>
      <PageHeader
        eyebrow="Performance assessment"
        title="Evaluations"
        subtitle="Mid-term advisor check-ins, company supervisor evaluations, and evaluation criteria master data."
      />

      <div className="ims-tabs" role="tablist" aria-label="Evaluation sections">
        {allowedTabs.includes('midterm') && (
          <button
            type="button"
            role="tab"
            aria-selected={tab === 'midterm'}
            className={`ims-tab ${tab === 'midterm' ? 'ims-tab--active' : ''}`}
            onClick={() => switchTab('midterm')}
          >
            Mid-term Check-ins
          </button>
        )}
        {allowedTabs.includes('supervisor') && (
          <button
            type="button"
            role="tab"
            aria-selected={tab === 'supervisor'}
            className={`ims-tab ${tab === 'supervisor' ? 'ims-tab--active' : ''}`}
            onClick={() => switchTab('supervisor')}
          >
            Supervisor Evaluations
          </button>
        )}
        {allowedTabs.includes('criteria') && (
          <button
            type="button"
            role="tab"
            aria-selected={tab === 'criteria'}
            className={`ims-tab ${tab === 'criteria' ? 'ims-tab--active' : ''}`}
            onClick={() => switchTab('criteria')}
          >
            Evaluation Criteria
          </button>
        )}
      </div>

      {/* Filters */}
      <div className="card shadow-sm mb-3">
        <div className="card-body py-3">
          {tab === 'criteria' ? (
            <div className="row g-2 align-items-end">
              <div className="col-sm-6 col-md-4">
                <label htmlFor="criteria-search" className="form-label small mb-1">
                  Search criteria
                </label>
                <input
                  id="criteria-search"
                  type="search"
                  className="form-control form-control-sm"
                  value={criteriaSearch}
                  onChange={(e) => {
                    setCriteriaSearch(e.target.value)
                    setPage(1)
                  }}
                />
              </div>
              <div className="col-sm-4 col-md-3">
                <label htmlFor="criteria-active-filter" className="form-label small mb-1">
                  Active state
                </label>
                <select
                  id="criteria-active-filter"
                  className="form-select form-select-sm"
                  value={criteriaActiveFilter}
                  onChange={(e) => {
                    setCriteriaActiveFilter(e.target.value)
                    setPage(1)
                  }}
                >
                  <option value="">All</option>
                  <option value="true">Active only</option>
                  <option value="false">Inactive only</option>
                </select>
              </div>
            </div>
          ) : (
            <div className="row g-2 align-items-end">
              <div className="col-md-5">
                <label htmlFor="eval-placement-filter" className="form-label small mb-1">
                  Placement
                </label>
                <select
                  id="eval-placement-filter"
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
              {tab === 'supervisor' && !isStudent && (
                <div className="col-sm-4 col-md-3">
                  <label htmlFor="eval-status-filter" className="form-label small mb-1">
                    Status
                  </label>
                  <select
                    id="eval-status-filter"
                    className="form-select form-select-sm"
                    value={statusFilter}
                    onChange={(e) => {
                      setStatusFilter(e.target.value)
                      setPage(1)
                    }}
                  >
                    <option value="">All</option>
                    <option value="DRAFT">Draft</option>
                    <option value="SUBMITTED">Submitted</option>
                  </select>
                </div>
              )}
            </div>
          )}
        </div>
      </div>

      <ErrorAlert message={error} onRetry={loadData} onDismiss={() => setError('')} />
      <SuccessAlert message={notice} onDismiss={() => setNotice('')} />

      {tab === 'midterm' && (
        <>
          {isAdvisor && officialPlacements.length > 0 && (
            <section className="card shadow-sm mb-4" aria-labelledby="midterm-form-heading">
              <div className="card-body p-4">
                <h2 id="midterm-form-heading" className="h6 mb-3">
                  Record mid-term check-in note
                </h2>
                <form onSubmit={handleMidtermSubmit} noValidate>
                  <div className="row g-3">
                    <div className="col-md-6">
                      <label htmlFor="midterm-placement" className="form-label small mb-1">
                        Placement
                      </label>
                      <select
                        id="midterm-placement"
                        className={`form-select form-select-sm ${
                          fieldErrors.placement ? 'is-invalid' : ''
                        }`}
                        value={activeMidtermPlacement}
                        onChange={(e) =>
                          setMidtermForm((prev) => ({ ...prev, placement: e.target.value }))
                        }
                        required
                      >
                        {officialPlacements.map((p) => (
                          <option key={p.id} value={p.id}>
                            {placementLabel(p)}
                          </option>
                        ))}
                      </select>
                      <FieldError error={fieldErrors.placement} />
                    </div>
                    <div className="col-md-3">
                      <label htmlFor="midterm-date" className="form-label small mb-1">
                        Evaluation date
                      </label>
                      <input
                        id="midterm-date"
                        type="date"
                        className={`form-control form-control-sm ${
                          fieldErrors.evaluation_date ? 'is-invalid' : ''
                        }`}
                        value={midtermForm.evaluation_date}
                        onChange={(e) =>
                          setMidtermForm((prev) => ({ ...prev, evaluation_date: e.target.value }))
                        }
                        required
                      />
                      <FieldError error={fieldErrors.evaluation_date} />
                    </div>
                    <div className="col-12">
                      <label htmlFor="midterm-comments" className="form-label small mb-1">
                        Check-in comments
                      </label>
                      <textarea
                        id="midterm-comments"
                        rows={3}
                        className={`form-control form-control-sm ${
                          fieldErrors.comments ? 'is-invalid' : ''
                        }`}
                        value={midtermForm.comments}
                        onChange={(e) =>
                          setMidtermForm((prev) => ({ ...prev, comments: e.target.value }))
                        }
                        required
                      />
                      <FieldError error={fieldErrors.comments} />
                    </div>
                    <div className="col-12">
                      <button
                        type="submit"
                        className="btn btn-primary btn-sm"
                        disabled={savingMidterm}
                      >
                        {savingMidterm ? 'Saving…' : 'Record check-in'}
                      </button>
                    </div>
                  </div>
                </form>
              </div>
            </section>
          )}

          {loading ? (
            <LoadingState label="Loading mid-term check-ins…" />
          ) : midterms.length === 0 ? (
            <EmptyState
              title="No mid-term check-ins recorded"
              description="Active advisors can record check-in notes during official placements."
            />
          ) : (
            <div className="d-flex flex-column gap-3">
              {midterms.map((item) => (
                <article key={item.id} className="card shadow-sm">
                  <div className="card-body p-4">
                    <div className="d-flex flex-wrap justify-content-between gap-2 mb-2">
                      <span className="fw-semibold">
                        Placement #{item.placement} · {item.student_number}
                      </span>
                      <span className="small text-secondary">
                        {formatDate(item.evaluation_date)} · by {item.advisor_name}
                      </span>
                    </div>
                    <p className="small mb-0" style={{ whiteSpace: 'pre-wrap' }}>
                      {item.comments}
                    </p>
                  </div>
                </article>
              ))}
            </div>
          )}
        </>
      )}

      {tab === 'supervisor' && (
        <>
          {isSupervisor && evaluablePlacements.length > 0 && (
            <section className="card shadow-sm mb-4" aria-labelledby="sup-eval-form-heading">
              <div className="card-body p-4">
                <h2 id="sup-eval-form-heading" className="h6 mb-2">
                  {editingEvalId
                    ? `Edit evaluation draft #${editingEvalId}`
                    : 'Create supervisor evaluation draft'}
                </h2>
                <p className="small text-secondary mb-3">
                  Drafts stay private until you submit. Submitting requires an evaluation date and a
                  score for every active criterion, and locks the evaluation permanently.
                </p>

                <form onSubmit={handleEvalSave} noValidate>
                  <div className="row g-3 mb-3">
                    {!editingEvalId && (
                      <div className="col-md-6">
                        <label htmlFor="sup-eval-placement" className="form-label small mb-1">
                          Placement
                        </label>
                        <select
                          id="sup-eval-placement"
                          className={`form-select form-select-sm ${
                            fieldErrors.placement ? 'is-invalid' : ''
                          }`}
                          value={activeEvalPlacement}
                          onChange={(e) =>
                            setEvalForm((prev) => ({ ...prev, placement: e.target.value }))
                          }
                          required
                        >
                          {evaluablePlacements.map((p) => (
                            <option key={p.id} value={p.id}>
                              {placementLabel(p)}
                            </option>
                          ))}
                        </select>
                        <FieldError error={fieldErrors.placement} />
                      </div>
                    )}
                    <div className="col-md-3">
                      <label htmlFor="sup-eval-date" className="form-label small mb-1">
                        Evaluation date
                      </label>
                      <input
                        id="sup-eval-date"
                        type="date"
                        className={`form-control form-control-sm ${
                          fieldErrors.evaluation_date ? 'is-invalid' : ''
                        }`}
                        value={evalForm.evaluation_date}
                        onChange={(e) =>
                          setEvalForm((prev) => ({ ...prev, evaluation_date: e.target.value }))
                        }
                      />
                      <FieldError error={fieldErrors.evaluation_date} />
                    </div>
                  </div>

                  <div className="mb-3">
                    <h3 className="h6 small text-uppercase text-secondary mb-2">
                      Criteria scores
                    </h3>
                    {activeCriteriaAll.length === 0 ? (
                      <p className="small text-secondary mb-0">
                        No active evaluation criteria found. Ask the UIL Admin to configure them.
                      </p>
                    ) : (
                      <div className="row g-2">
                        {activeCriteriaAll.map((criterion) => (
                          <div key={criterion.id} className="col-md-6">
                            <div className="inline-panel py-2 px-3">
                              <label
                                htmlFor={`criterion-score-${criterion.id}`}
                                className="form-label small fw-semibold mb-1"
                              >
                                {criterion.name}{' '}
                                <span className="fw-normal text-secondary">
                                  ({criterion.code} · max {criterion.max_score})
                                </span>
                              </label>
                              <input
                                id={`criterion-score-${criterion.id}`}
                                type="number"
                                step="0.01"
                                min="0"
                                max={criterion.max_score}
                                className="form-control form-control-sm"
                                value={evalForm.scores[criterion.id] ?? ''}
                                onChange={(e) =>
                                  setEvalForm((prev) => ({
                                    ...prev,
                                    scores: {
                                      ...prev.scores,
                                      [criterion.id]: e.target.value,
                                    },
                                  }))
                                }
                              />
                            </div>
                          </div>
                        ))}
                      </div>
                    )}
                    <FieldError error={fieldErrors.scores} />
                  </div>

                  <div className="mb-3">
                    <label htmlFor="sup-eval-comments" className="form-label small mb-1">
                      Overall supervisor comments (optional)
                    </label>
                    <textarea
                      id="sup-eval-comments"
                      rows={3}
                      className="form-control form-control-sm"
                      value={evalForm.comments}
                      onChange={(e) =>
                        setEvalForm((prev) => ({ ...prev, comments: e.target.value }))
                      }
                    />
                  </div>

                  <div className="d-flex gap-2">
                    <button type="submit" className="btn btn-primary btn-sm" disabled={savingEval}>
                      {savingEval
                        ? 'Saving…'
                        : editingEvalId
                          ? 'Update draft'
                          : 'Save draft'}
                    </button>
                    {editingEvalId && (
                      <button
                        type="button"
                        className="btn btn-outline-secondary btn-sm"
                        onClick={resetEvalForm}
                      >
                        Cancel edit
                      </button>
                    )}
                  </div>
                </form>
              </div>
            </section>
          )}

          {loading ? (
            <LoadingState label="Loading supervisor evaluations…" />
          ) : supEvaluations.length === 0 ? (
            <EmptyState
              title="No supervisor evaluations found"
              description={
                isStudent
                  ? 'Submitted evaluations appear here once your company supervisor completes and locks the form.'
                  : 'Create a draft evaluation or wait for a supervisor submission.'
              }
            />
          ) : (
            <div className="d-flex flex-column gap-3">
              {supEvaluations.map((ev) => {
                const totalScore = (ev.scores || []).reduce(
                  (sum, s) => sum + Number(s.score || 0),
                  0,
                )
                const totalMax = (ev.scores || []).reduce(
                  (sum, s) => sum + Number(s.criterion_max_score || 0),
                  0,
                )
                return (
                  <article key={ev.id} className="card shadow-sm">
                    <div className="card-body p-4">
                      <div className="d-flex flex-wrap justify-content-between align-items-start gap-2 mb-2">
                        <div>
                          <h3 className="h6 mb-1">
                            {ev.student_name}{' '}
                            <span className="small text-secondary fw-normal">
                              ({ev.student_number}) · Placement #{ev.placement}
                            </span>
                          </h3>
                          <p className="small text-secondary mb-0">
                            {ev.company_name} · Supervisor: {ev.supervisor_name} · Date:{' '}
                            {formatDate(ev.evaluation_date)}
                          </p>
                        </div>
                        <div className="d-flex align-items-center gap-2">
                          <StatusBadge status={ev.status} />
                          {isSupervisor && ev.status === 'DRAFT' && (
                            <>
                              <button
                                type="button"
                                className="btn btn-outline-secondary btn-sm"
                                onClick={() => startEditEval(ev)}
                              >
                                Edit draft
                              </button>
                              <button
                                type="button"
                                className="btn btn-primary btn-sm"
                                onClick={() => handleSubmitEval(ev.id)}
                                disabled={submittingEvalId === ev.id}
                              >
                                {submittingEvalId === ev.id ? 'Submitting…' : 'Submit & lock'}
                              </button>
                            </>
                          )}
                        </div>
                      </div>

                      {ev.comments && (
                        <p className="small mb-3" style={{ whiteSpace: 'pre-wrap' }}>
                          {ev.comments}
                        </p>
                      )}

                      {ev.scores?.length > 0 && (
                        <div className="table-responsive">
                          <table className="table table-sm ims-table mb-0">
                            <thead>
                              <tr>
                                <th>Code</th>
                                <th>Criterion</th>
                                <th className="text-end">Score</th>
                              </tr>
                            </thead>
                            <tbody>
                              {ev.scores.map((score) => (
                                <tr key={score.id}>
                                  <td className="small">{score.criterion_code}</td>
                                  <td>{score.criterion_name}</td>
                                  <td className="text-end">
                                    {score.score} / {score.criterion_max_score}
                                  </td>
                                </tr>
                              ))}
                              <tr className="table-light fw-semibold">
                                <td colSpan={2}>Sum of recorded scores</td>
                                <td className="text-end">
                                  {totalScore.toFixed(2)} / {totalMax.toFixed(2)}
                                </td>
                              </tr>
                            </tbody>
                          </table>
                        </div>
                      )}

                      {ev.submitted_at && (
                        <p className="small text-secondary mt-2 mb-0">
                          Submitted at {formatDateTime(ev.submitted_at)}
                        </p>
                      )}
                    </div>
                  </article>
                )
              })}
            </div>
          )}
        </>
      )}

      {tab === 'criteria' && (
        <>
          <div className="alert alert-light border small" role="note">
            Evaluation criteria are master-data rows managed by the UIL Admin (A-02, A-37). Existing
            criteria are deactivated rather than deleted to preserve historical evaluation scores.
          </div>

          {isUilAdmin && (
            <section className="card shadow-sm mb-4" aria-labelledby="criterion-form-heading">
              <div className="card-body p-4">
                <h2 id="criterion-form-heading" className="h6 mb-3">
                  {editingCriterionId
                    ? `Edit criterion #${editingCriterionId}`
                    : 'Add evaluation criterion'}
                </h2>
                <form onSubmit={handleCriterionSubmit} noValidate>
                  <div className="row g-3">
                    <div className="col-sm-4 col-md-2">
                      <label htmlFor="crit-code" className="form-label small mb-1">
                        Code
                      </label>
                      <input
                        id="crit-code"
                        type="text"
                        className={`form-control form-control-sm ${
                          fieldErrors.code ? 'is-invalid' : ''
                        }`}
                        value={criterionForm.code}
                        onChange={(e) =>
                          setCriterionForm((prev) => ({ ...prev, code: e.target.value }))
                        }
                        required
                      />
                      <FieldError error={fieldErrors.code} />
                    </div>
                    <div className="col-sm-8 col-md-4">
                      <label htmlFor="crit-name" className="form-label small mb-1">
                        Name
                      </label>
                      <input
                        id="crit-name"
                        type="text"
                        className={`form-control form-control-sm ${
                          fieldErrors.name ? 'is-invalid' : ''
                        }`}
                        value={criterionForm.name}
                        onChange={(e) =>
                          setCriterionForm((prev) => ({ ...prev, name: e.target.value }))
                        }
                        required
                      />
                      <FieldError error={fieldErrors.name} />
                    </div>
                    <div className="col-sm-4 col-md-2">
                      <label htmlFor="crit-max" className="form-label small mb-1">
                        Max score
                      </label>
                      <input
                        id="crit-max"
                        type="number"
                        step="0.01"
                        min="0.01"
                        className={`form-control form-control-sm ${
                          fieldErrors.max_score ? 'is-invalid' : ''
                        }`}
                        value={criterionForm.max_score}
                        onChange={(e) =>
                          setCriterionForm((prev) => ({ ...prev, max_score: e.target.value }))
                        }
                        required
                      />
                      <FieldError error={fieldErrors.max_score} />
                    </div>
                    <div className="col-sm-4 col-md-2">
                      <label htmlFor="crit-order" className="form-label small mb-1">
                        Order
                      </label>
                      <input
                        id="crit-order"
                        type="number"
                        min="0"
                        className="form-control form-control-sm"
                        value={criterionForm.display_order}
                        onChange={(e) =>
                          setCriterionForm((prev) => ({ ...prev, display_order: e.target.value }))
                        }
                      />
                    </div>
                    <div className="col-sm-4 col-md-2 d-flex align-items-end">
                      <div className="form-check mb-1">
                        <input
                          id="crit-active"
                          type="checkbox"
                          className="form-check-input"
                          checked={criterionForm.is_active}
                          onChange={(e) =>
                            setCriterionForm((prev) => ({ ...prev, is_active: e.target.checked }))
                          }
                        />
                        <label htmlFor="crit-active" className="form-check-label small">
                          Active
                        </label>
                      </div>
                    </div>
                    <div className="col-12">
                      <label htmlFor="crit-desc" className="form-label small mb-1">
                        Description (optional)
                      </label>
                      <input
                        id="crit-desc"
                        type="text"
                        className="form-control form-control-sm"
                        value={criterionForm.description}
                        onChange={(e) =>
                          setCriterionForm((prev) => ({ ...prev, description: e.target.value }))
                        }
                      />
                    </div>
                    <div className="col-12 d-flex gap-2">
                      <button
                        type="submit"
                        className="btn btn-primary btn-sm"
                        disabled={savingCriterion}
                      >
                        {savingCriterion
                          ? 'Saving…'
                          : editingCriterionId
                            ? 'Save criterion'
                            : 'Create criterion'}
                      </button>
                      {editingCriterionId && (
                        <button
                          type="button"
                          className="btn btn-outline-secondary btn-sm"
                          onClick={resetCriterionForm}
                        >
                          Cancel edit
                        </button>
                      )}
                    </div>
                  </div>
                </form>
              </div>
            </section>
          )}

          {loading ? (
            <LoadingState label="Loading evaluation criteria…" />
          ) : criteria.length === 0 ? (
            <EmptyState
              title="No evaluation criteria found"
              description="UIL Admin can create evaluation criteria or run the placeholder seed command."
            />
          ) : (
            <div className="card shadow-sm">
              <div className="table-responsive">
                <table className="table table-hover ims-table mb-0">
                  <thead>
                    <tr>
                      <th>Order</th>
                      <th>Code</th>
                      <th>Name & description</th>
                      <th>Max score</th>
                      <th>State</th>
                      {isUilAdmin && <th />}
                    </tr>
                  </thead>
                  <tbody>
                    {criteria.map((c) => (
                      <tr key={c.id}>
                        <td>{c.display_order}</td>
                        <td className="small fw-semibold">{c.code}</td>
                        <td>
                          <div className="fw-semibold">{c.name}</div>
                          {c.description && (
                            <div className="small text-secondary">{c.description}</div>
                          )}
                        </td>
                        <td>{c.max_score}</td>
                        <td>
                          <StatusBadge
                            tone={c.is_active ? 'ok' : 'neutral'}
                            label={c.is_active ? 'Active' : 'Inactive'}
                          />
                        </td>
                        {isUilAdmin && (
                          <td className="text-end">
                            <button
                              type="button"
                              className="btn btn-outline-primary btn-sm"
                              onClick={() => startEditCriterion(c)}
                            >
                              Edit
                            </button>
                          </td>
                        )}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </>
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
