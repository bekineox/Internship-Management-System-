import { useCallback, useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'

import { useAuth } from '../../auth/useAuth.js'
import {
  EmptyState,
  ErrorAlert,
  LoadingState,
  PageHeader,
  Pagination,
  StatusBadge,
  SuccessAlert,
} from '../../components/UiPrimitives.jsx'
import { fetchAllPages, getApiErrorMessage } from '../../services/api.js'
import { listPlacements } from '../../services/imsApi.js'
import { ROLES } from '../../utils/constants.js'
import { downloadCsv, formatDate, todayInAddis } from '../../utils/format.js'

const PLACEMENT_STATUSES = ['PENDING_ENDORSEMENT', 'OFFICIAL', 'COMPLETED', 'CANCELLED']

export default function PlacementsPage() {
  const { user } = useAuth()
  const [searchParams, setSearchParams] = useSearchParams()
  const [statusFilter, setStatusFilter] = useState(searchParams.get('status') || '')
  const [searchInput, setSearchInput] = useState(searchParams.get('search') || '')
  const [searchQuery, setSearchQuery] = useState(searchParams.get('search') || '')
  const [page, setPage] = useState(1)
  const [items, setItems] = useState([])
  const [count, setCount] = useState(0)
  const [hasNext, setHasNext] = useState(false)
  const [hasPrev, setHasPrev] = useState(false)
  const [loading, setLoading] = useState(true)
  const [exporting, setExporting] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [refreshKey, setRefreshKey] = useState(0)

  const loadPlacements = useCallback(() => {
    setLoading(true)
    setRefreshKey((k) => k + 1)
  }, [])

  useEffect(() => {
    let active = true
    listPlacements({
      page,
      status: statusFilter,
      search: searchQuery,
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
        if (active) setError(getApiErrorMessage(err, 'Unable to load placements.'))
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [page, statusFilter, searchQuery, refreshKey])

  const updateParams = (nextStatus, nextSearch) => {
    const next = {}
    if (nextStatus) next.status = nextStatus
    if (nextSearch) next.search = nextSearch
    setSearchParams(next, { replace: true })
  }

  const handleSearchSubmit = (event) => {
    event.preventDefault()
    const trimmed = searchInput.trim()
    setSearchQuery(trimmed)
    setPage(1)
    updateParams(statusFilter, trimmed)
  }

  const handleExport = async () => {
    setExporting(true)
    setError('')
    setNotice('')
    try {
      const { results, count: total, truncated } = await fetchAllPages('/placements/', {
        status: statusFilter,
        search: searchQuery,
      })
      const exportedAt = new Date().toISOString()
      downloadCsv(
        `amu-ims-placements-${todayInAddis()}.csv`,
        [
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
        ],
        results.map((p) => [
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
        ]),
      )
      setNotice(
        `Exported ${results.length} of ${total} matching placements.${
          truncated ? ' Export reached the 2,000-row client limit.' : ''
        }`,
      )
    } catch (err) {
      setError(getApiErrorMessage(err, 'Unable to export placements CSV.'))
    } finally {
      setExporting(false)
    }
  }

  const canExport = [ROLES.COORDINATOR, ROLES.UIL_ADMIN].includes(user?.role)

  return (
    <div>
      <PageHeader
        eyebrow="Internship management"
        title="Placements"
        subtitle="Inspect placements in your scope, assign advisors, set report deadlines, endorse, or navigate to workflow records."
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

      <div className="card shadow-sm mb-3">
        <div className="card-body py-3">
          <form className="row g-2 align-items-end" onSubmit={handleSearchSubmit}>
            <div className="col-sm-4 col-md-3">
              <label htmlFor="placement-status-filter" className="form-label small mb-1">
                Status
              </label>
              <select
                id="placement-status-filter"
                className="form-select form-select-sm"
                value={statusFilter}
                onChange={(e) => {
                  const next = e.target.value
                  setStatusFilter(next)
                  setPage(1)
                  updateParams(next, searchQuery)
                }}
              >
                <option value="">All statuses</option>
                {PLACEMENT_STATUSES.map((st) => (
                  <option key={st} value={st}>
                    {st.replaceAll('_', ' ')}
                  </option>
                ))}
              </select>
            </div>
            <div className="col-sm-6 col-md-5">
              <label htmlFor="placement-search" className="form-label small mb-1">
                Search student, position, or company
              </label>
              <input
                id="placement-search"
                type="search"
                className="form-control form-control-sm"
                placeholder="e.g., AMU/1234 or Acme"
                value={searchInput}
                onChange={(e) => setSearchInput(e.target.value)}
              />
            </div>
            <div className="col-auto d-flex gap-2">
              <button type="submit" className="btn btn-primary btn-sm">
                Apply
              </button>
              <button
                type="button"
                className="btn btn-outline-secondary btn-sm"
                onClick={() => {
                  setStatusFilter('')
                  setSearchInput('')
                  setSearchQuery('')
                  setPage(1)
                  updateParams('', '')
                }}
              >
                Clear
              </button>
            </div>
          </form>
        </div>
      </div>

      <ErrorAlert message={error} onRetry={loadPlacements} onDismiss={() => setError('')} />
      <SuccessAlert message={notice} onDismiss={() => setNotice('')} />

      {loading ? (
        <LoadingState label="Loading placements…" />
      ) : items.length === 0 ? (
        <EmptyState
          title="No placements found"
          description="Try clearing your filters or verify an acceptance letter to create a placement."
        />
      ) : (
        <div className="card shadow-sm">
          <div className="table-responsive">
            <table className="table table-hover ims-table mb-0">
              <thead>
                <tr>
                  <th>ID</th>
                  <th>Student</th>
                  <th>Department</th>
                  <th>Company & Position</th>
                  <th>Dates</th>
                  <th>Report deadline</th>
                  <th>Advisor</th>
                  <th>Status</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {items.map((p) => (
                  <tr key={p.id}>
                    <td>#{p.id}</td>
                    <td>
                      <div className="fw-semibold">{p.student?.full_name}</div>
                      <div className="small text-secondary">{p.student?.student_number}</div>
                    </td>
                    <td className="small">{p.student?.department?.code || '—'}</td>
                    <td>
                      <div>{p.position?.company?.name}</div>
                      <div className="small text-secondary">{p.position?.title}</div>
                    </td>
                    <td className="small text-nowrap">
                      {formatDate(p.start_date)} → {formatDate(p.end_date)}
                    </td>
                    <td className="small text-nowrap">{formatDate(p.report_deadline)}</td>
                    <td className="small">
                      {p.advisor?.advisor_name || <span className="text-secondary">Unassigned</span>}
                    </td>
                    <td>
                      <div className="d-flex flex-wrap gap-1">
                        <StatusBadge status={p.status} />
                        {p.absence_failure_triggered && (
                          <StatusBadge status="FAILED" label="Absence alert" />
                        )}
                      </div>
                    </td>
                    <td className="text-end">
                      <Link
                        to={`/placements/${p.id}`}
                        className="btn btn-outline-primary btn-sm"
                      >
                        Manage
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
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
