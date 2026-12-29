import { useCallback, useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'

import {
  EmptyState,
  ErrorAlert,
  LoadingState,
  PageHeader,
  Pagination,
  StatusBadge,
} from '../../components/UiPrimitives.jsx'
import { getApiErrorMessage } from '../../services/api.js'
import { getSupervisorLogSummary } from '../../services/imsApi.js'
import { formatDate, formatDecimal } from '../../utils/format.js'

export default function SupervisorLogSummaryPage() {
  const [searchParams] = useSearchParams()
  const [placementFilter, setPlacementFilter] = useState(searchParams.get('placement') || '')
  const [page, setPage] = useState(1)
  const [items, setItems] = useState([])
  const [count, setCount] = useState(0)
  const [hasNext, setHasNext] = useState(false)
  const [hasPrev, setHasPrev] = useState(false)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [refreshKey, setRefreshKey] = useState(0)

  const loadSummaries = useCallback(() => {
    setLoading(true)
    setRefreshKey((k) => k + 1)
  }, [])

  useEffect(() => {
    let active = true
    getSupervisorLogSummary({
      page,
      placement: placementFilter,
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
        if (active) setError(getApiErrorMessage(err, 'Unable to load intern log summaries.'))
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [page, placementFilter, refreshKey])

  return (
    <div>
      <PageHeader
        eyebrow="Host supervisor view"
        title="Intern Log Summaries"
        subtitle="Read-only summary of submitted logbook entries for interns placed at your company."
        actions={
          placementFilter && (
            <button
              type="button"
              className="btn btn-outline-secondary btn-sm"
              onClick={() => {
                setPlacementFilter('')
                setPage(1)
              }}
            >
              Show all interns
            </button>
          )
        }
      />

      <ErrorAlert message={error} onRetry={loadSummaries} onDismiss={() => setError('')} />

      {loading ? (
        <LoadingState label="Loading log summaries…" />
      ) : items.length === 0 ? (
        <EmptyState
          title="No intern log summaries available"
          description="Official and completed placements at your company appear here."
        />
      ) : (
        <div className="d-flex flex-column gap-4">
          {items.map((summary) => (
            <section key={summary.id} className="card shadow-sm">
              <div className="card-body p-4">
                <div className="d-flex flex-wrap justify-content-between align-items-start gap-2 mb-3">
                  <div>
                    <h2 className="h5 mb-1">
                      {summary.student?.full_name}{' '}
                      <span className="small text-secondary fw-normal">
                        ({summary.student?.student_number})
                      </span>
                    </h2>
                    <p className="small text-secondary mb-0">
                      Placement #{summary.id} · {summary.position?.title} ·{' '}
                      {formatDate(summary.start_date)} → {formatDate(summary.end_date)}
                    </p>
                  </div>
                  <StatusBadge status={summary.status} />
                </div>

                <div className="row g-3 mb-3 small">
                  <div className="col-sm-4">
                    <div className="text-secondary">Log entries</div>
                    <div className="fw-semibold">{summary.log_entry_count}</div>
                  </div>
                  <div className="col-sm-4">
                    <div className="text-secondary">Total hours logged</div>
                    <div className="fw-semibold">{formatDecimal(summary.total_hours, ' hrs')}</div>
                  </div>
                  <div className="col-sm-4">
                    <div className="text-secondary">Latest entry date</div>
                    <div className="fw-semibold">{formatDate(summary.latest_entry_date)}</div>
                  </div>
                </div>

                {summary.entries?.length > 0 ? (
                  <div className="table-responsive">
                    <table className="table table-sm ims-table mb-0">
                      <thead>
                        <tr>
                          <th>Date</th>
                          <th>Type</th>
                          <th>Hours</th>
                          <th>Activities</th>
                          <th>Issues</th>
                        </tr>
                      </thead>
                      <tbody>
                        {summary.entries.map((entry) => (
                          <tr key={entry.id}>
                            <td className="text-nowrap">{formatDate(entry.entry_date)}</td>
                            <td>{entry.entry_type}</td>
                            <td>{formatDecimal(entry.hours_worked, ' h')}</td>
                            <td className="small">{entry.activities}</td>
                            <td className="small">{entry.issues || '—'}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                ) : (
                  <p className="small text-secondary mb-0">No log entries submitted yet.</p>
                )}
              </div>
            </section>
          ))}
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
