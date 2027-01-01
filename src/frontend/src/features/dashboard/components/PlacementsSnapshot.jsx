import { Link } from 'react-router-dom'

import { EmptyState, StatusBadge } from '../../../components/index.js'
import { formatDate } from '../../../utils/format.js'

export default function PlacementsSnapshot({ placements, heading }) {
  return (
    <section className="card shadow-sm" aria-labelledby="recent-placements-heading">
      <div className="card-body p-4">
        <div className="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-3">
          <h2 id="recent-placements-heading" className="h5 mb-0">
            {heading}
          </h2>
          <Link to="/placements" className="btn btn-outline-primary btn-sm">
            View all placements
          </Link>
        </div>

        {placements.length === 0 ? (
          <EmptyState
            title="No placements found"
            description="Placements appear here once an acceptance letter is verified."
          />
        ) : (
          <div className="table-responsive">
            <table className="table table-hover ims-table mb-0">
              <thead>
                <tr>
                  <th>ID</th>
                  <th>Student</th>
                  <th>Company / Position</th>
                  <th>Dates</th>
                  <th>Advisor</th>
                  <th>Status</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {placements.map((placement) => (
                  <tr key={placement.id}>
                    <td>#{placement.id}</td>
                    <td>
                      <div className="fw-semibold">{placement.student?.full_name}</div>
                      <div className="small text-secondary">
                        {placement.student?.student_number}
                      </div>
                    </td>
                    <td>
                      <div>{placement.position?.company?.name}</div>
                      <div className="small text-secondary">{placement.position?.title}</div>
                    </td>
                    <td className="small">
                      {formatDate(placement.start_date)} → {formatDate(placement.end_date)}
                    </td>
                    <td className="small">
                      {placement.advisor?.advisor_name || (
                        <span className="text-secondary">Unassigned</span>
                      )}
                    </td>
                    <td>
                      <div className="d-flex flex-wrap gap-1">
                        <StatusBadge status={placement.status} />
                        {placement.absence_failure_triggered && (
                          <StatusBadge status="FAILED" label="Absence alert" />
                        )}
                      </div>
                    </td>
                    <td className="text-end">
                      <Link
                        to={`/placements/${placement.id}`}
                        className="btn btn-outline-primary btn-sm"
                      >
                        Open
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </section>
  )
}
