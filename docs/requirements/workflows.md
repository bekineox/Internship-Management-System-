# Workflows, State Machines and Guards

This document is the authoritative reference for workflow transitions, guards and side effects implemented in services (`apps/*/services.py`). Sections are added milestone by milestone; every state transition runs in `transaction.atomic()` with the listed row locks and writes audit entries in the same transaction.

Status codes are stored as `VARCHAR` with database `CHECK` constraints; views never expose direct status PATCH endpoints.

## 1. Application workflow (Milestone 4 — FR-07, FR-08, FR-10, C-05)

States: `PENDING` (initial) · `APPROVED` · `REJECTED` · `PLACED` · `CANCELLED`.

| Transition | Actor / scope | Guards (all re-checked in the service) | Side effects |
|---|---|---|---|
| → `PENDING` (submit) | Authenticated Student with a student profile, for own student record | Lock position + student row. Position visible to students (`ACTIVE` status, `ACTIVE` company) else `404`. Deadline not passed in `Africa/Addis_Ababa` (`today <= application_deadline`, A-21/A-26). Eligibility not `INELIGIBLE` (A-25). Reserved slots `< slots`. No `APPROVED`/`PLACED` application for the student. No `PENDING`/`APPROVED` application for the same position. | Create `Application(PENDING)`, audit `application.submitted`, notify student and all active coordinators of the student's department. |
| `PENDING → APPROVED` | Coordinator of the student's department (other departments `404`) | Lock application → position → student row. Application is `PENDING`. Student account active and `ELIGIBLE`. Position `ACTIVE`, company active. Reserved slots `< slots`. No other `APPROVED`/`PLACED` application for the student. | Set `status`, `reviewed_by`, `reviewed_at`, `decision_note`. Generate request-letter PDF `Document(REQUEST_LETTER, is_generated=True)` (supersedes any previous letter), audit `document.generated`, audit `application.approved`, notify student. |
| `PENDING → REJECTED` | Coordinator of the student's department | Lock application. Application is `PENDING`. Non-empty reason (`note`). | Set `status`, `reviewed_by`, `reviewed_at`, `decision_note=reason`. Audit `application.rejected`, notify student with reason. |
| `PENDING → CANCELLED` (withdraw) | Owning Student | Lock application. Application is `PENDING`. | Set `status=CANCELLED`, `decision_note="Withdrawn by student."`. Audit `application.withdrawn`. Student may apply again (new row). |
| `APPROVED → CANCELLED` (release) | Coordinator of the student's department | Lock application. Application is `APPROVED`. No placement record exists for the application (if a `PENDING_ENDORSEMENT` placement exists, cancel the placement instead). Non-empty reason. | Set `status=CANCELLED`, `reviewed_by`, `reviewed_at`, `decision_note=reason` (slot released because reserved = count of `APPROVED`/`PLACED`). Audit `application.cancelled`, notify student. |
| `APPROVED → PLACED` | Coordinator verification of acceptance letter (or UIL endorsement when endorsement is required) | See placement workflow below. | Set `status=PLACED`. |
| `PLACED → CANCELLED` | Placement cancellation by Coordinator | Always happens together with `Placement → CANCELLED` (slot released). | Set `status=CANCELLED`, `decision_note=reason`. |
| `PENDING → CANCELLED` (auto) | System side effect when a placement becomes official (`PLACED`) | All other `PENDING` applications of the same student. | Set `status=CANCELLED`, `decision_note` with recorded reason, `reviewed_at`. Audit `application.cancelled` (`auto_cancelled: true`). |

Guards shared by writes:

- Only the owning Student may submit, withdraw, and upload/download their acceptance letter.
- Only a Coordinator with a profile in the student's department may approve, reject, release, verify or cancel; UIL Admin, Advisor and Supervisor receive `403`, and applications/placements of other departments return `404`.
- `reviewed_by` / `reviewed_at` record the coordinator decision that produced the current status; audit metadata preserves previous values on later transitions.

Database backstops: CHECK `status IN (...)`, partial unique `(student, position)` WHERE `status IN ('PENDING','APPROVED')`, partial unique `(student)` WHERE `status IN ('APPROVED','PLACED')`.

Re-application (A-24): only active rows (`PENDING`/`APPROVED`) block a new application to the same position. A student whose application was `REJECTED`, `CANCELLED` (withdrawn, released or auto-cancelled), or a student whose placement was cancelled may apply again; the new application is a new row and history is preserved.

## 2. Placement workflow (Milestone 4 — FR-10, C-04, C-05)

States: `PENDING_ENDORSEMENT` (only when `REQUIRE_UIL_PLACEMENT_ENDORSEMENT=true`) · `OFFICIAL` · `COMPLETED` (Milestone 7) · `CANCELLED`.

| Transition | Actor / scope | Guards | Side effects |
|---|---|---|---|
| Create `OFFICIAL` placement + `Application → PLACED` (verify acceptance) | Coordinator of the student's department | Lock application → position → student. Application is `APPROVED`. No placement exists for the application. A current (non-superseded) `ACCEPTANCE_LETTER` document exists. Valid Gregorian dates with `end_date > start_date`. `REQUIRE_UIL_PLACEMENT_ENDORSEMENT=false`. | Create `Placement(application, start_date, end_date, status=OFFICIAL, verified_by, verified_at)`. Set application `PLACED`. Auto-cancel other `PENDING` applications of the student (recorded reason + audit each). Audit `placement.created`, notify student. |
| Create `PENDING_ENDORSEMENT` placement (verify acceptance) | Coordinator of the student's department | Same guards, but `REQUIRE_UIL_PLACEMENT_ENDORSEMENT=true`. | Create `Placement(..., status=PENDING_ENDORSEMENT)`. Application stays `APPROVED`; other pending applications are **not** cancelled yet. Audit `placement.created`, notify student and active UIL admins. |
| `PENDING_ENDORSEMENT → OFFICIAL` + `Application → PLACED` (endorse) | UIL Admin | Lock placement → application. Placement is `PENDING_ENDORSEMENT`, not already endorsed. | Set `status=OFFICIAL`, `uil_endorsed_by`, `uil_endorsed_at`. Set application `PLACED`. Auto-cancel other `PENDING` applications of the student. Audit `placement.endorsed`, notify student. |
| Record endorsement on `OFFICIAL` placement | UIL Admin | Placement is `OFFICIAL`, `uil_endorsed_at` is null. | Set `uil_endorsed_by`, `uil_endorsed_at`. Audit `placement.endorsed`, notify student. |
| `OFFICIAL / PENDING_ENDORSEMENT → CANCELLED` | Coordinator of the student's department | Lock placement → application. Placement is `OFFICIAL` or `PENDING_ENDORSEMENT`. Non-empty `reason`. | Set `status=CANCELLED`, `cancelled_at`, `cancellation_reason`. Set application `CANCELLED` with `decision_note=reason`; slot released. Close any active `AdvisorAssignment` (`is_active=False`, `ended_at=now`, A-33). Audit `placement.cancelled` (including ended assignment ids), notify student. |

Derived fields: `student`, `company` and `position` are never stored on `Placement`; they are reached through `application → student` and `application → position → company` (3NF, C-11). `COMPLETED` is set only when the final grade is finalized (Milestone 7).

## 3. Document workflow (Milestone 4 — FR-09, FR-10, NFR-08)

| Action | Actor / scope | Guards | Result |
|---|---|---|---|
| Request letter generated | System, triggered by Coordinator approval or regeneration | On approval: application becomes/remains `APPROVED`/`PLACED`. On regeneration: application is `APPROVED` or `PLACED`. | `Document(REQUEST_LETTER, is_generated=True)`. Previous non-superseded request letters for the application get `superseded_at` / `superseded_by`. Audit `document.generated`. |
| Upload acceptance letter | Owning Student | Application is `APPROVED` and has no placement record. Multipart field `file`: extension `pdf`/`jpg`/`jpeg`/`png`, matching allow-listed MIME type, matching magic bytes, non-empty, ≤ `MAX_UPLOAD_SIZE_MB` (default 5 MB). | New `Document(ACCEPTANCE_LETTER, application, uploaded_by)`, stored under a randomized private path with SHA-256 recorded. Previous current acceptance letter is marked superseded. Audit `document.uploaded`, notify active coordinators of the student's department. |
| Download document | Scoped reader | UIL Admin: any. Coordinator: documents of own-department students. Student: own documents. Advisor: documents belonging to a placement with an advisor assignment row (active or historical) for the advisor (A-33). Supervisor: none. Out-of-scope or missing → `404`. | Streams the stored file as an attachment (`Content-Disposition: attachment`, `X-Content-Type-Options: nosniff`, `Cache-Control: private, no-store`). `GET /api/documents/{id}/download/`. |

Storage rules: files live under `MEDIA_ROOT` (never exposed as a static URL), stored names are `documents/<YYYY>/<MM>/<uuid>.<ext>`; original filenames are basenames only and used only for download. Uploaded files are re-read and validated by content, not just by client-supplied type.

PDF request letter template (A-14, A-27): generated with ReportLab; neutral text header ("Arba Minch University — Faculty of Computing and Software Engineering"), explicit placeholder banner stating that official letterhead/reference/signature are to be supplied by the UIL office, student/company/position/duration details, a placeholder signature line, and the generation date in both Gregorian and Ethiopian calendars (dual date formatting from `apps.common.ethiopian_date`).

## 4. Advisor assignment workflow (Milestone 5 — FR-11, FR-13, A-33)

One active row per placement via partial unique `(placement_id)` WHERE `is_active = true`; reassignment closes the old row and inserts a new row; historical rows are never deleted.

| Action | Actor / scope | Guards | Side effects |
|---|---|---|---|
| Assign advisor (initial) | Coordinator of the student's department (other departments `404`) | Lock placement row. Placement is `OFFICIAL`. Advisor profile belongs to the coordinator's (and student's) department, advisor user is active and has role `ADVISOR` (else field-keyed `400`). No active assignment exists for the placement. | Insert `AdvisorAssignment(placement, advisor, assigned_by, assigned_at=now, is_active=True, change_reason=reason or "")`. Audit `placement.advisor_assigned` (`reassigned: false`). Notify advisor and student. |
| Reassign advisor | Coordinator of the student's department | Same placement/advisor guards. An active assignment exists for a **different** advisor. Non-empty `reason` required. Assigning the currently active advisor is rejected (`400`). | Lock active assignment row; set `is_active=False`, `ended_at=now`. Insert new active assignment row with `change_reason=reason`. Audit `placement.advisor_assigned` (`reassigned: true`, previous/new advisor ids). Notify new advisor, previous advisor (if account active) and student. |
| Read assignment history | Any role that can see the placement (UIL Admin all, Coordinator own department, Student own, Supervisor own company, Advisor assigned historically/actively) | Placement must be in the caller's placement scope else `404`. | `GET /api/placements/{id}/advisor-assignments/` returns all rows ordered by `assigned_at` (history preserved). Placement responses include an embedded `advisor` active summary (or `null`). |
| Placement cancelled | Coordinator of the student's department | Placement cancellation guards (Section 2). | Active assignment row(s) closed (`is_active=False`, `ended_at=now`); assignment ids recorded in `placement.cancelled` audit metadata. No advisor write access remains because placement is no longer `OFFICIAL`. |

Advisor read scope: placements, applications and documents filtered by `AdvisorAssignment` rows for the advisor profile (active or historical). Write actions (logbook feedback, absence classification, mid-term check-in) require an **active** assignment (Section 5/6/7).

## 5. Logbook workflow (Milestone 5 — FR-11, FR-13, A-34)

No direct status PATCH; entries are created/edited by the owning student; feedback is append-only by the currently assigned advisor.

| Action | Actor / scope | Guards | Side effects |
|---|---|---|---|
| Create log entry | Owning Student, placement in own scope else `404` | Lock placement row. Placement is `OFFICIAL`. Local date `today <= placement.end_date` in `Africa/Addis_Ababa`. `entry_type` is `DAILY` (default) or `WEEKLY`. `entry_date` within `[placement.start_date, placement.end_date]` and `<= today`. `hours_worked > 0`; `<= 24` for `DAILY`, `<= 168` for `WEEKLY`. `activities` non-empty; `issues` optional. | Insert `LogEntry(placement, entry_type, entry_date, hours_worked, activities, issues)`. Audit `logbook.created`. Notify active assigned advisor (if any and active user). |
| Edit log entry | Owning Student of the entry's placement; other students `404` | Lock placement row. Placement is `OFFICIAL`. Local `today <= placement.end_date`. Same field validation for the resulting entry (`entry_date` within placement and `<= today`). | Update fields (`entry_type`, `entry_date`, `hours_worked`, `activities`, `issues`, `updated_at`). Audit `logbook.updated` with changed field names. No delete endpoint. |
| Add advisor feedback | Advisor with an **active** assignment on the entry's placement; advisors with only historical/other rows `403`/`404`; non-advisors `403` | Lock log entry row. Placement is `OFFICIAL`. Comment non-empty (trimmed). | Insert `LogEntryFeedback(log_entry, author=advisor_profile, comment)`. Audit `logbook.feedback_added`. Notify the student. Multiple feedback rows allowed. |
| List/detail log entries | Student own placements; Advisor placements with any assignment row; Coordinator own department; UIL Admin all; Supervisor `403` | Out-of-scope detail → `404`. Filters: `placement`, `entry_type`, `date_from`, `date_to`. | Entry responses include nested feedback list ordered by creation. |
| Supervisor log summary | Supervisor only, placements at own company (`OFFICIAL` or `COMPLETED`) | Other roles `403`. Never exposes attendance, feedback, documents, grades or applications. | `GET /api/supervisor/log-summary/` returns placement/student/position basics, log entries, entry count, total hours and latest entry date. Read-only (GET only). |

## 6. Attendance and absence monitoring workflow (Milestone 5 — FR-12, FR-15, A-35)

States: `PRESENT` · `ABSENT_EXCUSED` · `ABSENT_UNEXCUSED`. Unique `(placement_id, attendance_date)`.

| Action | Actor / scope | Guards | Side effects |
|---|---|---|---|
| Record attendance | Owning Student, placement in own scope else `404` | Lock placement row. Placement is `OFFICIAL`. `today <= placement.end_date` (`Africa/Addis_Ababa`). `attendance_date` within `[start_date, end_date]` and `<= today`. No record exists for `(placement, date)`. `status` is `PRESENT` or `ABSENT_UNEXCUSED` only. `PRESENT` requires `0 < hours_worked <= 24`; absence requires `hours_worked = NULL`. `remarks` optional. | Insert `Attendance(placement, attendance_date, status, hours_worked, remarks, recorded_by=student user)`. Recompute absence flag (below). Audit `attendance.recorded`. |
| Edit attendance | Owning Student of the record's placement; other students `404` | Lock placement row; lock attendance row. Placement is `OFFICIAL`; same date/edit window. Record is not `ABSENT_EXCUSED` and `classified_by` is null. Status remains `PRESENT` or `ABSENT_UNEXCUSED`; same field rules. | Update fields, clear `classified_by`/`classified_at` (already null), recompute absence flag, audit `attendance.updated`. |
| Classify absence | Active assigned Advisor OR department Coordinator | Lock placement row; lock attendance row. Placement is `OFFICIAL`. Record is an absence (`ABSENT_EXCUSED`/`ABSENT_UNEXCUSED`), not `PRESENT`. Target status is `ABSENT_EXCUSED` or `ABSENT_UNEXCUSED` and differs from current status. Optional `remarks` replaces the absence reason when supplied. | Set `status`, `classified_by=actor`, `classified_at=now`, optional `remarks`; recompute absence flag; audit `attendance.classified` (`from`/`to`); notify student. |
| Absence failure flag recomputation | System, inside every attendance write | Threshold read dynamically from `UNEXCUSED_ABSENCE_LIMIT` (default 10). Count = `Attendance` rows for placement with status `ABSENT_UNEXCUSED`. New flag = `count >= threshold`. | If `false → true`: set `absence_failure_triggered=True`; audit `placement.absence_threshold_triggered` with count/threshold; notify active assigned advisor and all active coordinators of the student's department with dedupe key `absence-threshold-p<placement_id>-g<generation>` (`generation` = prior trigger audits + 1). If `true → false`: set flag `False`; audit `placement.absence_threshold_cleared`. Unchanged flag: no extra audit/notification. |
| List/detail attendance | Student own; Advisor placements with any assignment row; Coordinator own department; UIL Admin all; Supervisor `403` | Filters: `placement`, `status`, `date_from`, `date_to`. Out-of-scope detail → `404`. | Attendance records include classification metadata. |

## 7. Mid-term check-in workflow (Milestone 5 — FR-14, A-36)

| Action | Actor / scope | Guards | Side effects |
|---|---|---|---|
| Create mid-term check-in | Advisor with an **active** assignment on the placement; non-advisors `403`; advisors without active assignment `403`/`404` | Lock placement row. Placement is `OFFICIAL`. `evaluation_date` within `[start_date, end_date]` and `<= today` (`Africa/Addis_Ababa`). `comments` non-empty. Multiple notes allowed. | Insert `MidTermEvaluation(placement, advisor, evaluation_date, comments)`. Audit `evaluation.midterm_created`. Notify student. |
| List/detail mid-term check-ins | Student own; Advisor placements with any assignment row; Coordinator own department; UIL Admin all; Supervisor `403` | Out-of-scope detail → `404`. No update/delete endpoints. | Ordered by `-evaluation_date, -id`. |

## 8. Evaluation criteria and supervisor evaluation workflow (Milestone 6 — FR-16, A-02, A-37, A-38)

`EvaluationCriterion` master data (`evaluations_evaluationcriterion`): `code` UNIQUE (case-insensitive service check), `name`, `description`, `max_score > 0` (`NUMERIC(5,2)`), `display_order >= 0`, `is_active`; ordering `display_order, id`. `SupervisorEvaluation` has UNIQUE `placement_id`, owner `supervisor`, `status` `DRAFT`/`SUBMITTED`, nullable `evaluation_date`, `comments` default empty, `submitted_at` set once; one `EvaluationScore` per `(evaluation_id, criterion_id)` with `score >= 0` and service-validated `score <= criterion.max_score`.

| Action | Actor / scope | Guards | Side effects |
|---|---|---|---|
| List/read criteria | UIL Admin, Coordinator, Advisor, Supervisor (Student `403`, unauthenticated `403`) | `GET /api/evaluation-criteria/` supports `is_active`, `search`; `GET /api/evaluation-criteria/<id>/` unknown → `404`. | Ordered `display_order, id`. |
| Create/update criterion | UIL Admin only (`POST /api/evaluation-criteria/`, `PATCH /api/evaluation-criteria/<id>/`) | Non-UIL `403`. `code`/`name` non-empty, `code` unique case-insensitively, `max_score > 0` (two decimals), `display_order >= 0`; lowering `max_score` below an existing score rejected `400`. No DELETE; deactivate via `is_active`. | Insert/update `EvaluationCriterion`; audit `evaluation.criterion_created` / `evaluation.criterion_updated` with changes. The optional `seed_demo_criteria` command inserts idempotent `[PLACEHOLDER]` rows and never overwrites existing codes. |
| Create evaluation draft | Active Supervisor for a placement at own company (`POST /api/supervisor-evaluations/`) | Non-supervisor `403`; other-company/unknown placement `404`; placement must be `OFFICIAL`/`COMPLETED` (`400` on `placement`); one evaluation per placement (`400` on `placement`). Lock placement row. Optional `evaluation_date` (within placement and `<= today` in `Africa/Addis_Ababa`), `comments` (trimmed, optional), `scores` list (`criterion`, `score`; criterion must exist and be active, unique in payload, `0 <= score <= max_score`). | Insert `SupervisorEvaluation(status=DRAFT, supervisor, placement)` and supplied `EvaluationScore` rows. Audit `evaluation.supervisor_draft_created`. No notification. |
| Update evaluation draft | Owning Supervisor only (`PATCH /api/supervisor-evaluations/<id>/`) | Non-supervisor `403`; other supervisor's/unknown evaluation `404`. Lock evaluation + placement. Status must be `DRAFT` (`400` on `status` once submitted). Same field/date/score validation; when `scores` is supplied it replaces the entire draft score set. No-op returns `200` without audit. | Update fields/scores; audit `evaluation.supervisor_draft_updated` with changed field names and score count. No delete/PUT (`405`). |
| Submit evaluation | Owning Supervisor (`POST /api/supervisor-evaluations/<id>/submit/`) | Non-supervisor `403`; other/unknown `404`; must be `DRAFT` (`400` on `status` if already submitted). Lock evaluation + placement. `evaluation_date` required, within placement dates and `<= today`. At least one active criterion must exist; every active criterion must have a score; scores on inactive criteria are rejected (`400` on `scores`); ranges revalidated against current `max_score`. | Set `status=SUBMITTED`, `submitted_at=now`; audit `evaluation.supervisor_submitted` (scores/total metadata); notify active assigned Advisor (if account active) and all active Coordinators of student's department (category `EVALUATION`, title `Supervisor evaluation submitted`). Submitted form is locked. |
| List/detail evaluations | Supervisor: own forms (draft + submitted). Student: own submitted only. Advisor: submitted for placements with any assignment row. Coordinator: submitted in own department. UIL Admin: all submitted. Others `403`; out-of-scope `404`. | `GET /api/supervisor-evaluations/` filters `placement`, `status`, `date_from`, `date_to`; `GET /api/supervisor-evaluations/<id>/`. | Response embeds nested `scores` ordered by criterion display order; includes supervisor/student/company summaries, `status`, `evaluation_date`, `comments`, `submitted_at`. |

## 9. Final report and late acknowledgement workflow (Milestone 6 — FR-17, C-08, A-06, A-39, A-40)

`FinalReport` (`reports_finalreport`) is one row per placement with current `Document(FINAL_REPORT)` link, `submitted_at`, `is_late`, `late_acknowledged_by`/`late_acknowledged_at`; superseded report PDFs remain in `documents_document` with `superseded_at`/`superseded_by`.

| Action | Actor / scope | Guards | Side effects |
|---|---|---|---|
| Set/update report deadline | Department Coordinator of the student (`PATCH /api/placements/<id>/report-deadline/`) | Non-coordinator `403`; other department/unknown placement `404`; placement `OFFICIAL` (`400` on `status`); deadline required and `>= placement.start_date`; rejected `400` on `report_deadline` if a `FinalReport` already exists; same date no-op. Lock placement row. | Set `Placement.report_deadline`; audit `placement.report_deadline_set` (previous/new deadline); notify owning Student (category `REPORT`). |
| Upload / replace final report | Owning Student (`POST /api/placements/<id>/final-report/`, multipart `file`) | Non-student `403`; other/unknown placement `404`. Lock placement row (and existing report row). Placement `OFFICIAL`; `report_deadline` set (`400` on `report_deadline`). File validated as PDF only (`.pdf`, `application/pdf`, `%PDF-` magic, non-empty, `<= MAX_UPLOAD_SIZE_MB`); JPG/PNG rejected (`400` on `file`). | Create `Document(FINAL_REPORT, placement, uploaded_by, is_late)` via private storage helper; supersede previous current `FINAL_REPORT` documents; create/update `FinalReport` with `submitted_at=now` and `is_late = local_date(submitted_at in Africa/Addis_Ababa) > report_deadline`; resubmission resets `late_acknowledged_by`/`late_acknowledged_at`. Audit `report.submitted` (lateness, deadline, superseded ids, resubmission/reset). Notify active assigned Advisor + all active Coordinators of student's department on every submission; late ones use title `Late final report submitted`. Returns `201`. |
| Acknowledge late report | Department Coordinator of the student (`POST /api/final-reports/<id>/acknowledge-late/`, optional `note`) | Non-coordinator `403`; other department/unknown report `404`. Lock placement then report. `is_late=True` (`400` on `is_late` otherwise); not already acknowledged (`400` on `late_acknowledged_at`); `note` max 2000 chars. | Set `late_acknowledged_by=actor`, `late_acknowledged_at=now`; audit `report.late_acknowledged` (note, timestamps); notify owning Student (`REPORT`, title `Late final report acknowledged`). No un-acknowledge; replacement report resets acknowledgement. |
| List/detail final reports | Student own; Advisor placements with any assignment row; Coordinator own department; UIL Admin all; Supervisor `403`; unauthenticated `403` | Out-of-scope/unknown `404`. Filters: `placement`, `is_late`, `acknowledged` (invalid boolean → `400`). | `GET /api/final-reports/`, `GET /api/final-reports/<id>/`; embeds current `Document` metadata + download URL and late-acknowledgement fields. Superseded PDFs remain downloadable through `GET /api/documents/<id>/download/` under existing scoping. |

Lateness example: deadline `2027-01-15`; submission at any instant whose `Africa/Addis_Ababa` local date is `2027-01-15` is on time; from local midnight `2027-01-16` onward it is late.

## 10. Missing supervisor evaluation alerts (Milestone 6 — A-05, A-41)

`python manage.py check_missing_supervisor_evaluations` (safe to schedule daily):

- Eligible: placements with status `OFFICIAL` or `COMPLETED`, `end_date + grace < today` where `today = localdate()` in `Africa/Addis_Ababa` and `grace = max(0, SUPERVISOR_EVALUATION_GRACE_DAYS)` (default `0`), and no `SupervisorEvaluation` in `SUBMITTED` status (missing or `DRAFT` counts as missing). `CANCELLED` and `PENDING_ENDORSEMENT` placements are excluded.
- Recipients: every active Coordinator of the student's department (inactive coordinators, other departments, advisors, students and supervisors are not notified).
- Notification: category `EVALUATION`, title `Missing supervisor evaluation`, message naming student, student number, company, placement id and end date; dedupe key `missing-supervisor-evaluation-p<placement_id>-e<YYYY-MM-DD>` using the placement `end_date` (partial unique `(recipient, dedupe_key)` prevents duplicates on re-runs).
- Audit: when at least one new notification is created for a placement, insert `evaluation.missing_alert_sent` (`actor_role="SYSTEM"`) with placement/student/company/end date/grace days/newly notified coordinator ids; repeated runs with no new notifications create no audit.
- Command prints summary counts: `checked`, `notified_placements`, `duplicates_skipped`. It changes no placement or evaluation state.

## 11. Later workflows (to be completed with their milestones)

The remaining rows from `docs/database/erd.md` §7 are implemented in later milestones:

- **Milestone 7:** defense scheduling/outcome, provisional/proposed/final grades (requiring `SUBMITTED` evaluation and final report, with late acknowledgement when late), placement completion, completion certificate, company change requests (A-13).

Until a workflow is implemented, its tables/models are not created, so no half-enforced transitions can occur.
