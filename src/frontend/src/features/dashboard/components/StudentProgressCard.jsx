import { Link } from 'react-router-dom'

import { DocumentDownloadButton, StatusBadge } from '../../../components/index.js'
import { formatDate, humanizeCode } from '../../../utils/format.js'

export default function StudentProgressCard({ highlights }) {
  if (!highlights?.activePlacement) return null
  const { activePlacement, report, defense, grade, openChange } = highlights

  return (
    <section className="card shadow-sm mb-4" aria-labelledby="student-progress-heading">
      <div className="card-body p-4">
        <div className="d-flex flex-wrap justify-content-between align-items-start gap-2 mb-3">
          <div>
            <h2 id="student-progress-heading" className="h5 mb-1">
              Current internship placement
            </h2>
            <p className="small text-secondary mb-0">
              {activePlacement.position?.title} · {activePlacement.position?.company?.name}
            </p>
          </div>
          <StatusBadge status={activePlacement.status} />
        </div>

        {activePlacement.absence_failure_triggered && (
          <div className="alert alert-danger py-2 small" role="alert">
            <strong>Absence threshold reached:</strong> Unexcused absences triggered the failure
            rule on this placement. Contact your advisor or coordinator.
          </div>
        )}

        <div className="row g-3 small">
          <div className="col-sm-6 col-lg-3">
            <div className="text-secondary">Period</div>
            <div className="fw-semibold">
              {formatDate(activePlacement.start_date)} → {formatDate(activePlacement.end_date)}
            </div>
          </div>
          <div className="col-sm-6 col-lg-3">
            <div className="text-secondary">Advisor</div>
            <div className="fw-semibold">
              {activePlacement.advisor?.advisor_name || 'Not assigned yet'}
            </div>
          </div>
          <div className="col-sm-6 col-lg-3">
            <div className="text-secondary">Report deadline</div>
            <div className="fw-semibold">{formatDate(activePlacement.report_deadline)}</div>
          </div>
          <div className="col-sm-6 col-lg-3">
            <div className="text-secondary">Final report</div>
            <div className="fw-semibold">
              {report
                ? report.is_late
                  ? report.late_acknowledged_at
                    ? 'Submitted late (acknowledged)'
                    : 'Submitted late (pending ack)'
                  : 'Submitted on time'
                : 'Not submitted'}
            </div>
          </div>
          <div className="col-sm-6 col-lg-3">
            <div className="text-secondary">Latest defense</div>
            <div className="fw-semibold">
              {defense
                ? `${humanizeCode(defense.status)}${
                    defense.outcome ? ` · ${humanizeCode(defense.outcome)}` : ''
                  }`
                : 'Not scheduled'}
            </div>
          </div>
          <div className="col-sm-6 col-lg-3">
            <div className="text-secondary">Final grade</div>
            <div className="fw-semibold">
              {grade
                ? `${grade.letter_grade} (${humanizeCode(grade.status)})`
                : 'Not recorded'}
            </div>
          </div>
          <div className="col-sm-6 col-lg-3">
            <div className="text-secondary">Open change request</div>
            <div className="fw-semibold">
              {openChange ? humanizeCode(openChange.status) : 'None'}
            </div>
          </div>
          <div className="col-sm-6 col-lg-3 d-flex align-items-end gap-2">
            <Link to={`/placements/${activePlacement.id}`} className="btn btn-outline-primary btn-sm">
              Open placement
            </Link>
            {grade?.completion_certificate?.document?.id && (
              <DocumentDownloadButton
                documentId={grade.completion_certificate.document.id}
                filename={`${grade.completion_certificate.certificate_number}.pdf`}
                label="Certificate"
                className="btn btn-primary btn-sm"
              />
            )}
          </div>
        </div>
      </div>
    </section>
  )
}
