# Implementation Plan and Milestones

Development follows the ten milestones from the project brief, one at a time. A milestone is complete only when its acceptance criteria are verified with executed commands and the results are recorded in the milestone report.

## Milestone status

| # | Milestone | Status |
|---|---|---|
| 1 | Architecture, repository setup, database design, Docker, CI foundation | **Complete** (verified, see milestone 1 report) |
| 2 | Custom user model, session auth, five roles, RBAC | **Complete** (verified, see milestone 2 report) |
| 3 | Departments, students, companies, opportunities, eligibility | **Complete** (verified, see milestone 3 report) |
| 4 | Applications, coordinator approvals, official letters, placement confirmation | **Complete** (verified, see milestone 4 report) |
| 5 | Advisor assignment, logbooks, attendance, absence monitoring, notifications | **Complete** (verified, see milestone 5 report) |
| 6 | Supervisor evaluations, advisor feedback, final reports, documents | **Complete** (verified, see milestone 6 report) |
| 7 | Defense scheduling, final grading, completion certificates | **In Progress** |
| 8 | Frontend integration, reporting, dashboards | Planned |
| 9 | Testing, security review, performance validation, documentation | Planned |
| 10 | Staging deployment, demo preparation, final submission | Planned |

## Milestone 1 — Acceptance criteria

1. **Architecture confirmed and documented:** `docs/architecture.md` covers stack, layering, auth/session design, RBAC scoping, module boundaries and deployment topology.
2. **Requirements conflicts and assumptions recorded:** `docs/requirements/conflict-register.md` lists every contradiction with a resolution and every validation item, plus FR/NFR traceability.
3. **Database design finalized:** conceptual and logical ERD, keys/cardinalities, unique constraints, indexes, 3NF verification, transactional operation list, and data dictionary exist under `docs/database/`.
4. **Repository structure:** top-level `.github/workflows/`, `docs/`, `src/backend/`, `src/frontend/`, `tests/`, `.env.example`, `.gitignore`, `Dockerfile`, `docker-compose.yml`, `README.md`.
5. **Backend foundation:** Django 5.2 project with split settings (`dev`, `prod`, `test`), PostgreSQL via `DATABASE_URL`, Argon2 configured, DRF with session authentication defaults, CORS/CSRF/cookie/security settings driven by environment, drf-spectacular schema + Swagger UI, public `GET /api/health/` endpoint, and no models/migrations yet (custom user model arrives first in Milestone 2).
6. **Backend verification:** `ruff check` passes, `python manage.py check` passes for dev/prod/test (with dev env), pytest health tests pass.
7. **Frontend foundation:** Vite + React (JavaScript only) with React Router, Axios API client using `withCredentials` and CSRF header wiring, Bootstrap 5 + design tokens, mobile-first base styles, a minimal public landing page showing live backend health status, 404 route, ESLint, Vitest + React Testing Library smoke tests.
8. **Frontend verification:** `npm run lint`, `npm test`, and `npm run build` all succeed.
9. **Docker assets:** multi-stage production `Dockerfile` (Node build → Python runtime with Gunicorn, non-root user, entrypoint running migrate/collectstatic), development `docker-compose.yml` (PostgreSQL, backend, frontend), `.dockerignore`. Docker daemon is not available on the current development machine, so the image build is verified by CI; this limitation is reported honestly.
10. **CI pipeline:** `.github/workflows/ci.yml` runs on push/PR to `main` with backend (PostgreSQL service, lint, Django check, pytest), frontend (lint, test, build), and Docker build jobs.
11. **Repository hygiene:** no secrets or `.env` committed, original source documents preserved, work committed on a feature branch (no direct push to `main`).

## Milestone 2 — delivered scope (verified)

- `accounts.User` custom user model (`AUTH_USER_MODEL`) with exactly five roles, manager, admin registration; initial migration created before any persistent `migrate`.
- Profile models (`Student`, `Coordinator`, `Advisor`, `Supervisor`) with `Department`, `AcademicProgram`, `Company` dependencies.
- Session endpoints: CSRF cookie, login (CSRF enforced, throttled per IP and username), logout, me, change-password (keeps session).
- `must_change_password` gate middleware (FR-01) blocking business endpoints until a temporary password is replaced.
- RBAC permission classes; UIL Admin user management for all roles; Coordinator-scoped creation/listing/editing of own-department students and advisors; UIL-only password resets; role/username immutability; deactivation ends sessions.
- Immutable `AuditLog` and audit events for login, failed login, logout, password change/reset, and account create/update/deactivate/reactivate.
- Docker entrypoint and compose run migrations now that the custom user migration exists.
- Tests: 48 backend tests covering the above; verification details in `docs/milestone-2-report.md`.

## Milestone 3 — delivered scope (verified)

- Master data APIs for departments and academic programs (UIL Admin writes; Coordinators/Advisors read only their own department; case-insensitive uniqueness; program department immutable; deactivation does not cascade; audit on create/update).
- Host-organization APIs (UIL Admin writes; Coordinators/Advisors read all, Students read active companies only, Supervisors read their own company; case-insensitive unique name; deactivation never cascades; audit on create/update).
- Internship positions/opportunities with slots, optional `application_deadline` (A-21; enforced in M4), `ACTIVE`/`RETIRED` lifecycle actions, immutable company/status on PATCH, reserved/available slot fields, audit events for create/update/retire/activate, and role-scoped student search/filter/detail (FR-05, FR-06).
- Coordinator eligibility verification (`PENDING → ELIGIBLE/INELIGIBLE` with note requirements, verifier/timestamp metadata, row lock, audit with reclassification metadata, and an in-app notification to the student on every status change; A-01, A-23).
- In-app notification model, dedupe service, own-inbox API with read/read-all actions and filters (A-19).
- Supervisor company/job-title rebinding through the existing UIL user-management PATCH endpoint, with inactive-company and role checks and audit metadata.
- Database CHECK constraints for `Position` and `Student.eligibility_status` plus the notification partial unique dedupe constraint; verified locally on SQLite and in CI on PostgreSQL 16.
- OpenAPI documentation for all 16 new paths (`spectacular --validate` clean); 76 new backend tests (124 total, 97% app coverage); assumptions A-21/A-22/A-23 recorded in the conflict register; verification details in `docs/milestone-3-report.md`.

## Milestone 4 — delivered scope (verified)

- `Application` model with statuses `PENDING/APPROVED/REJECTED/PLACED/CANCELLED`, CHECK constraint, partial unique constraints (one active application per student+position; one APPROVED/PLACED application per student) and workflow indexes; `reserved_slots_for` now queries real `Application` rows.
- Student application submission (FR-07) with role/scope 404s, deadline enforcement in `Africa/Addis_Ababa` (`today <= application_deadline`, A-21/A-26), slot capacity, duplicate/approved/placed guards, `INELIGIBLE` block (A-25), withdrawal, and re-application as a new row after rejection/cancellation (A-24).
- Department Coordinator review (FR-08): approve (with request-letter generation, slot/eligibility/account/position/company guards), reject with required reason, release an approved application (`POST /api/applications/<id>/cancel/`, blocked once a placement exists), regenerate request letter (`POST /api/applications/<id>/request-letter/`); auto-cancel of other `PENDING` applications when a placement becomes official (C-05).
- Official request-letter PDF built with ReportLab (`apps/documents/pdf.py`): neutral AMU FCSE text header, explicit placeholder-template banner, student/company/position/duration details, placeholder signature block, and dual Gregorian/Ethiopian generation dates via `apps/common/ethiopian_date.py` (A-14, A-27).
- Scanned acceptance-letter upload (`multipart file`) with extension, MIME, magic-byte, non-empty and size validation; randomized private storage path; SHA-256 recorded; supersession of prior letters (A-28).
- Acceptance verification by the Coordinator creates a `Placement(OFFICIAL)` and places the application, or `Placement(PENDING_ENDORSEMENT)` when `REQUIRE_UIL_PLACEMENT_ENDORSEMENT=true` (C-04, A-29, A-30); UIL Admin endorsement (`POST /api/placements/<id>/endorse/`) promotes a pending placement and records optional endorsement on official placements; placement cancellation with reason releases the reserved slot and cancels the application (A-31); placement list/detail scoping and filters.
- Private document download (`GET /api/documents/<id>/download/`) with role scoping, `404` for out-of-scope/missing files, attachment disposition, `X-Content-Type-Options: nosniff`, `Cache-Control: private, no-store`; no static media route.
- Audit events (`application.*`, `placement.*`, `document.*`) and in-app notifications for every workflow transition; OpenAPI documentation validated with `spectacular --validate`; 50 new backend tests (174 total, 97% app coverage); assumptions A-21, A-24…A-32 recorded in the conflict register and workflow reference added in `docs/requirements/workflows.md`; verification details in `docs/milestone-4-report.md`.

## Milestone 5 — delivered scope (verified)

- `AdvisorAssignment` model (`placements.0002_advisorassignment`) with partial unique active row per placement, state CHECK constraint, history indexes; `POST /api/placements/<id>/advisor/` (assign/reassign by the department Coordinator with active same-department advisor, reason required on reassignment, same-advisor and non-`OFFICIAL` rejections, audit `placement.advisor_assigned`, notifications to new advisor, previous advisor and student); `GET /api/placements/<id>/advisor-assignments/`; active advisor summary embedded in placement responses; cancellation closes active assignments; advisor read scope (any assignment row, active or historical) across placements, applications and documents (FR-11, A-33).
- New `logbooks` app (`0001_initial`, `0002_attendance_attendance_hours_absence`): `LogEntry` (`DAILY` default / `WEEKLY`, positive hours, daily ≤ 24 / weekly ≤ 168, non-empty activities, no delete), `GET/POST /api/log-entries/`, `GET/PATCH /api/log-entries/<id>/` with role scoping, date window (`today <= end_date`, `entry_date <= min(end_date, today)`) and changed-field audit; append-only advisor feedback `POST /api/log-entries/<id>/feedback/` (active advisor only, audit `logbook.feedback_added`, student notification) (FR-11/FR-12/FR-13, A-34).
- Attendance: `Attendance` model with unique `(placement, date)` and status/hours CHECK constraints, `GET/POST /api/attendance/`, `GET/PATCH /api/attendance/<id>/` (student `PRESENT`/`ABSENT_UNEXCUSED` only, edit lock once excused or staff-classified), `POST /api/attendance/<id>/classify/` (active advisor or department Coordinator, differing target, optional remarks replacement, audit `attendance.classified`, student notification), and dynamic absence-threshold recomputation (`UNEXCUSED_ABSENCE_LIMIT`, default 10) with per-generation dedupe notifications to the active advisor and active department coordinators and trigger/clear audits (FR-12/FR-15, A-35).
- Supervisor read-only summary `GET /api/supervisor/log-summary/` for `OFFICIAL`/`COMPLETED` own-company placements (placement/student/position basics, log entry count, total hours, latest entry date, entries only; other roles `403`; never attendance, feedback, documents, grades or applications) (C-03, A-35).
- New `evaluations` app (`0001_initial`) with `MidTermEvaluation` and `GET/POST /api/midterm-evaluations/`, `GET /api/midterm-evaluations/<id>/`: created only by the active assigned advisor on `OFFICIAL` placements (date within placement and ≤ today, non-empty comments, multiple notes, no update/delete), read-scoped for student, assigned advisor, department Coordinator and UIL Admin, supervisors `403`; audit `evaluation.midterm_created` and student notification (FR-14, A-36).
- Docs-first commit `3e1a4c7` recorded assumptions A-33…A-36 and workflow sections 4–8 in `docs/requirements/workflows.md`; all new endpoints documented with validated OpenAPI schema; 28 new backend tests (202 total, 98% app coverage); verification details in `docs/milestone-5-report.md`.

## Milestone 6 — delivered scope (verified)

- `evaluations` migration `0002_evaluationcriterion_supervisorevaluation_and_more`: `EvaluationCriterion` master data (`code` case-insensitive unique, `max_score > 0`, `display_order >= 0`, `is_active`; no DELETE), `SupervisorEvaluation` (one per placement, `DRAFT`/`SUBMITTED` state CHECK, supervisor/status index) and `EvaluationScore` (unique per evaluation+criterion, `score >= 0`, `0 <= score <= criterion.max_score` service validation).
- Criteria APIs `GET/POST /api/evaluation-criteria/`, `GET/PATCH /api/evaluation-criteria/<id>/`: readable by UIL Admin, Coordinator, Advisor and Supervisor (Students `403`); writes UIL Admin only; filters `is_active`, `search`; audits `evaluation.criterion_created`/`_updated`; idempotent `seed_demo_criteria` management command creates explicitly `[PLACEHOLDER]` rows without overwriting existing criteria (FR-16, A-02, A-37).
- Supervisor evaluation APIs `GET/POST /api/supervisor-evaluations/`, `GET/PATCH /api/supervisor-evaluations/<id>/`, `POST /api/supervisor-evaluations/<id>/submit/`: active own-company supervisor creates the placement's single form for `OFFICIAL`/`COMPLETED` placements; drafts support partial scores and are visible only to the owner; update replaces the score set when supplied (no-op no audit); submit requires evaluation date and a score for every active criterion with no inactive-criterion scores, locks the form (`400` on later edits/submit, `PUT`/`DELETE` `405`), audits `evaluation.supervisor_draft_created`/`_updated`/`_submitted` and notifies the active assigned advisor and active department coordinators; submitted forms are read-scoped for student, advisor (any assignment row), coordinator and UIL Admin (FR-16, A-38).
- Final report and deadline APIs: `PATCH /api/placements/<id>/report-deadline/` (department Coordinator, `OFFICIAL` placement, deadline ≥ start date, rejected once a report exists, same-date no-op, audit, student notification); `POST /api/placements/<id>/final-report/` (owning Student, PDF-only via shared validator, private `Document(FINAL_REPORT, is_late)` storage, lateness in `Africa/Addis_Ababa`, previous report PDFs superseded, `FinalReport` upsert resetting late acknowledgement, audit, advisor/coordinator notifications); `GET /api/final-reports/`, `GET /api/final-reports/<id>/` scoped with filters `placement`, `is_late`, `acknowledged`; `POST /api/final-reports/<id>/acknowledge-late/` (department Coordinator, late + unacknowledged only, optional note ≤ 2000 chars, audit, student notification) (FR-17, C-08, A-06, A-39, A-40).
- `reports` app (`0001_initial`) with `FinalReport` model; protected storage/download pipeline now handles `FINAL_REPORT` uploads (and existing `COMPLETION_CERTIFICATE` type remains available for Milestone 7).
- Missing supervisor evaluation alerts: `python manage.py check_missing_supervisor_evaluations` (`OFFICIAL`/`COMPLETED`, `end_date + grace < today` in `Africa/Addis_Ababa`, `SUPERVISOR_EVALUATION_GRACE_DAYS` default 0) notifies active department coordinators with per-placement dedupe keys and `SYSTEM` audit only on new notifications; prints `checked`, `notified_placements`, `duplicates_skipped` (A-05, A-41).
- Docs-first commit `0d920f6` recorded assumptions A-37…A-41 and workflow sections 8–10 in `docs/requirements/workflows.md`; all new endpoints documented with validated OpenAPI schema; 13 new backend tests (215 total, 98% app coverage); verification details in `docs/milestone-6-report.md`.

## Milestone 7 — next scope

- Defense scheduling and outcome (FR-18, A-07) with at most one `SCHEDULED` defense per placement and history of attempts.
- Grading: advisor proposed/provisional grade (allowed when supervisor evaluation is missing with reason, A-08), Coordinator finalization requiring submitted supervisor evaluation, final report present (late acknowledged when late) and passing defense; placement completion and completion certificate PDF/generation (FR-19, FR-20).
- Company change requests (A-13), notification/audit coverage, tests, OpenAPI documentation and PostgreSQL verification in CI.
