# Milestone 5 Report — Advisor Assignment, Logbooks, Attendance, Absence Monitoring and Mid-term Check-ins

Date: 2026-12-28
Branch: `feat/logbooks-attendance` (Issue [#12](https://github.com/bekineox/Internship-Management-System-/issues/12), PR [#13](https://github.com/bekineox/Internship-Management-System-/pull/13))
Docs-first commit: `3e1a4c7` (`docs/requirements/workflows.md` §4–§8, conflict-register assumptions A-33…A-36)

## What was implemented

### 1. Schema additions and migrations

| App | Model / change | Migration |
|---|---|---|
| `placements` | New `AdvisorAssignment` history model with partial unique active row, state CHECK and history indexes | `placements.0002_advisorassignment` |
| `logbooks` | New `LogEntry` and `LogEntryFeedback` models | `logbooks.0001_initial` |
| `logbooks` | New `Attendance` model with unique `(placement, date)` and status/hours CHECK constraints | `logbooks.0002_attendance_attendance_hours_absence` |
| `evaluations` | New `MidTermEvaluation` model (remaining `evaluations` tables deferred to Milestone 6) | `evaluations.0001_initial` |

- **`placements.AdvisorAssignment`** (FR-11, FR-13, A-33): `placement` (FK → `Placement`, `PROTECT`), `advisor` (FK → `accounts.Advisor`, `PROTECT`), `assigned_by` (FK → `User`, `SET_NULL`, nullable), `assigned_at` (default `timezone.now`), `ended_at` (nullable), `is_active` (default `True`), `change_reason` (blank text).
  - Partial unique `uniq_active_advisor_assignment` on `(placement_id)` WHERE `is_active = true`.
  - CHECK `advisor_assignment_state_valid`: `(is_active AND ended_at IS NULL) OR (NOT is_active AND ended_at IS NOT NULL)`.
  - Indexes `advisor_assign_active_idx` on `(advisor_id, is_active)` and `advisor_assign_hist_idx` on `(placement_id, assigned_at)`.
- **`logbooks.LogEntry`** (FR-11/FR-12/FR-13, A-34, C-02): `placement` (FK → `Placement`, `PROTECT`), `entry_type` (`DAILY` default / `WEEKLY`), `entry_date`, `hours_worked` (`NUMERIC(5,1)`), `activities`, `issues` (blank), `created_at`/`updated_at`.
  - CHECKs `logentry_type_valid` and `logentry_hours_positive`; index `logentry_placement_date_idx` on `(placement_id, entry_date)`; ordering `-entry_date, -id`. Multiple daily/weekly entries may share a date.
- **`logbooks.LogEntryFeedback`** (FR-13, A-34): `log_entry` (FK → `LogEntry`, `PROTECT`), `author` (FK → `accounts.Advisor`, `PROTECT`), `comment`, `created_at` (`auto_now_add`); ordering `created_at, id`; append-only.
- **`logbooks.Attendance`** (FR-12/FR-15, A-35): `placement` (FK → `Placement`, `PROTECT`), `attendance_date`, `status` (`PRESENT`, `ABSENT_EXCUSED`, `ABSENT_UNEXCUSED`; default `ABSENT_UNEXCUSED`), `hours_worked` (`NUMERIC(4,1)`, nullable), `remarks` (blank), `recorded_by` (FK → `User`, `SET_NULL`, nullable), `classified_by` (FK → `User`, `SET_NULL`, nullable), `classified_at` (nullable), `created_at`/`updated_at`.
  - Unique `uniq_attendance_placement_date` on `(placement_id, attendance_date)`.
  - CHECKs `attendance_status_valid`, `attendance_hours_valid` (`hours_worked IS NULL OR (hours_worked > 0 AND hours_worked <= 24)`), `attendance_hours_presence` (PRESENT requires non-null hours), `attendance_hours_absence` (non-PRESENT requires NULL hours); index `attendance_place_status_idx` on `(placement_id, status)`; ordering `-attendance_date, -id`.
- **`evaluations.MidTermEvaluation`** (FR-14, A-36): `placement` (FK → `Placement`, `PROTECT`), `advisor` (FK → `accounts.Advisor`, `PROTECT`), `evaluation_date`, `comments`, `created_at`/`updated_at`.
  - CHECK `midterm_comments_nonempty` (`NOT (comments = '')`), index `midterm_place_date_idx` on `(placement_id, evaluation_date)`; ordering `-evaluation_date, -id`. Multiple notes per placement are allowed.
- Existing migrations were not edited; new migrations were generated with `manage.py makemigrations`, checked with `makemigrations --check --dry-run`, and applied cleanly on a fresh database.

### 2. Advisor assignment workflow (FR-11/FR-13, A-33)

New model/service/endpoints in `apps/placements`. Transition table in `docs/requirements/workflows.md` §4.

| Method | Endpoint | Access / behaviour |
|---|---|---|
| POST | `/api/placements/<id>/advisor/` | Department Coordinator only (other roles `403`; other department `404`). Body `advisor` (advisor profile id), optional `reason`. Placement must be `OFFICIAL` (`400` with `status` otherwise). Advisor profile must belong to the coordinator's (student's) department and its user must be active (`400` with `advisor` otherwise). Initial assignment optional reason; reassignment requires non-empty `reason`, rejects assigning the already-active advisor (`400` with `advisor`). Closes the old active row (`is_active=False`, `ended_at=now`) and inserts a new active row (`change_reason=reason`). Audits `placement.advisor_assigned` (`reassigned`, previous/new advisor ids, reason); notifies the new advisor, the previous advisor (when the account is active) and the student. Returns the updated placement with embedded active `advisor`. |
| GET | `/api/placements/<id>/advisor-assignments/` | Any viewer of the placement (UIL Admin all, Coordinator own department, Student own, Supervisor own company, Advisor with any assignment row); out-of-scope `404`. Paginated history ordered by `assigned_at, id`. |
| POST | `/api/placements/<id>/cancel/` | Existing cancellation now also locks and closes active `AdvisorAssignment` rows and records `ended_advisor_assignment_ids` in the `placement.cancelled` audit metadata. |
| GET | `/api/placements/`, `/api/placements/<id>/` | Advisors now see placements with any assignment row (active or historical) and placement responses include the embedded active `advisor` summary (`AdvisorAssignmentSerializer` or `null`). |

- **Advisor read scope (A-33):** `apps/placements/selectors.py`, `apps/applications/selectors.py` and `apps/documents/selectors.py` filter by any `AdvisorAssignment` row (active or historical) for the advisor profile. Advisors with no assignment rows still see empty lists / `404`, so the Milestone 3–4 "empty until assignments exist" expectations remain valid.
- `assign_advisor` runs in `transaction.atomic()` with row locks on the placement, advisor profile and active assignment rows.

### 3. Logbook workflow and advisor feedback (FR-11/FR-12/FR-13, A-34, C-02)

New app modules: `apps/logbooks/{models,selectors,serializers,services,views,urls,admin}.py`. Transition table in `docs/requirements/workflows.md` §5.

| Method | Endpoint | Access / behaviour |
|---|---|---|
| GET | `/api/log-entries/` | Student own; Advisor placements with any assignment row; Coordinator own department; UIL Admin all; Supervisor `403`; unauthenticated `403`. Filters: `placement`, `entry_type`, `date_from`, `date_to` (invalid value → field-keyed `400`). Paginated; entries include nested `feedback` ordered by `created_at, id`. |
| POST | `/api/log-entries/` | Owning Student only (other roles `403`; other student's/unknown placement `404`). Placement must be `OFFICIAL` and `today <= end_date` (`Africa/Addis_Ababa`, else `400` on `placement`). `entry_type` `DAILY` (default) or `WEEKLY`; `entry_date` within `[start_date, end_date]` and `<= today`; `hours_worked` > 0, ≤ 24 daily, ≤ 168 weekly, one decimal; `activities` non-empty (trimmed); `issues` optional (trimmed). Creates entry, audits `logbook.created`, notifies active assigned advisor (if account active). Returns `201`. |
| GET | `/api/log-entries/<id>/` | Same role scoping; out-of-scope/unknown `404`; Supervisor `403`. |
| PATCH | `/api/log-entries/<id>/` | Owning Student only; same placement/date/field rules on the resulting entry; partial updates; no-op returns `200` without audit; real changes audit `logbook.updated` with sorted `changed_fields`; invalid input leaves the row unchanged. |
| DELETE | `/api/log-entries/<id>/` | Not implemented (`405`); retention policy. |
| POST | `/api/log-entries/<id>/feedback/` | Currently assigned Advisor only (non-advisors `403`; unassigned/other advisor `404`; historical-only advisor `403`). Placement must be `OFFICIAL`; non-empty trimmed `comment`. Creates append-only `LogEntryFeedback`, audits `logbook.feedback_added`, notifies the student. Returns `201`. |

### 4. Attendance recording, absence classification and threshold flag (FR-12/FR-15, A-35)

| Method | Endpoint | Access / behaviour |
|---|---|---|
| GET | `/api/attendance/` | Student own; Advisor any assignment row; Coordinator own department; UIL Admin all; Supervisor `403`; unauthenticated `403`. Filters: `placement`, `status`, `date_from`, `date_to` (invalid → field-keyed `400`). Paginated. |
| POST | `/api/attendance/` | Owning Student only (other roles `403`; out-of-scope/unknown placement `404`). Placement `OFFICIAL`, `today <= end_date`; date within placement and `<= today`; one row per `(placement, date)`; student may set only `PRESENT` (hours required, `0 < h <= 24`) or `ABSENT_UNEXCUSED` (NULL hours). Trims `remarks`; audits `attendance.recorded`; recomputes absence flag. Returns `201`. |
| GET | `/api/attendance/<id>/` | Same role scoping; out-of-scope/unknown `404`; Supervisor `403`. Includes `recorded_by_name`, `classified_by_name`, `classified_at`. |
| PATCH | `/api/attendance/<id>/` | Owning Student only; record must not be `ABSENT_EXCUSED` and `classified_by` must be null (`400` on `status` otherwise). Status stays `PRESENT`/`ABSENT_UNEXCUSED`; same field rules and uniqueness check on date change; audits `attendance.updated` with changed fields; recomputes absence flag. |
| POST | `/api/attendance/<id>/classify/` | Active assigned Advisor or department Coordinator (other roles `403`; out-of-scope `404`; historical-only advisor `403`). Placement must be `OFFICIAL`; record must be an absence (`PRESENT` → `400` on `status`); target status `ABSENT_EXCUSED`/`ABSENT_UNEXCUSED` must differ from current; supplied `remarks` replaces the stored text (omitted preserves it). Sets `classified_by`/`classified_at`, audits `attendance.classified` (`from_status`, `to_status`, `remarks`), notifies the student (title `Absence classified`), recomputes absence flag. |

- **Absence threshold recomputation:** `_recompute_absence_flag` counts `ABSENT_UNEXCUSED` rows for the placement and compares with `settings.UNEXCUSED_ABSENCE_LIMIT` (read dynamically, default `10` from environment).
  - `false → true`: sets `Placement.absence_failure_triggered=True`, audits `placement.absence_threshold_triggered` with `unexcused_absent_days`, `threshold`, `generation` (count of prior trigger audits for the placement + 1), and notifies the active assigned advisor (if account active) plus every active Coordinator of the student's department (deduplicated, inactive coordinators excluded) with category `ATTENDANCE`, title `Absence limit exceeded`, and dedupe key `absence-threshold-p<placement_id>-g<generation>`.
  - `true → false`: sets flag `False` and audits `placement.absence_threshold_cleared` (no extra threshold notification; student classification notices are separate).
  - Unchanged flag: no extra audit/notification. Further absences while flagged do not re-trigger; clearing and crossing again produces generation 2 and a new dedupe key.

### 5. Supervisor read-only log summary (C-03, A-35)

| Method | Endpoint | Access / behaviour |
|---|---|---|
| GET | `/api/supervisor/log-summary/` | Supervisors only (`IsSupervisor`; other roles and unauthenticated `403`; POST/PATCH `405`). Lists placements at the supervisor's own company with status `OFFICIAL` or `COMPLETED`; optional `placement` filter (non-integer → `400`). Paginated. |

Response fields per placement: `id`, `status`, `start_date`, `end_date`, `student` (`id`, `student_number`, `full_name`), `position` (`id`, `title`), `log_entry_count`, `total_hours` (`Coalesce(Sum, 0.0)`), `latest_entry_date`, and `entries` (`id`, `entry_date`, `entry_type`, `hours_worked`, `activities`, `issues`, `created_at`, `updated_at`) ordered newest first. The payload never includes attendance, advisor feedback, documents, grades or applications. Placements without entries show count `0`, total `0.0`, `latest_entry_date: null`, empty entries; cancelled placements are excluded.

### 6. Mid-term check-ins (FR-14, A-36)

New app modules: `apps/evaluations/{models,selectors,serializers,services,views,urls,admin}.py`. Transition table in `docs/requirements/workflows.md` §7.

| Method | Endpoint | Access / behaviour |
|---|---|---|
| GET | `/api/midterm-evaluations/` | Student own; Advisor placements with any assignment row (active or historical); Coordinator own department; UIL Admin all; Supervisor `403`; unauthenticated `403`. Filters: `placement`, `date_from`, `date_to` (invalid → field-keyed `400`). Ordered `-evaluation_date, -id`; paginated. |
| POST | `/api/midterm-evaluations/` | Currently assigned Advisor only (other roles `403`; advisor without assignment row `404`; historical-only advisor `403`). Placement must be `OFFICIAL` (`400` on `placement`); `evaluation_date` within placement dates and `<= today`; non-empty `comments` (trimmed). Multiple notes allowed. Audits `evaluation.midterm_created`, notifies student (`EVALUATION`, title `Mid-term check-in added`). Returns `201`. |
| GET | `/api/midterm-evaluations/<id>/` | Same role scoping; out-of-scope/unknown `404`; Supervisor `403`. |
| PUT/PATCH/DELETE | `/api/midterm-evaluations/<id>/` | Not allowed (`405`); check-in notes are immutable history. |

Serializer fields: `id`, `placement`, `advisor` (advisor profile id), `advisor_user_id`, `advisor_name`, `student_number`, `evaluation_date`, `comments`, `created_at`, `updated_at`.

### 7. Audit, notifications and scoping

- Audit actions added: `placement.advisor_assigned`, `logbook.created`, `logbook.updated`, `logbook.feedback_added`, `attendance.recorded`, `attendance.updated`, `attendance.classified`, `placement.absence_threshold_triggered`, `placement.absence_threshold_cleared`, `evaluation.midterm_created`. `placement.cancelled` metadata now includes `ended_advisor_assignment_ids`. All audit rows are written inside the same transaction as the state change with actor, entity and metadata.
- In-app notifications: advisor assignment (new advisor, previous active advisor, student), new logbook entry (active advisor), logbook feedback (student), absence classification (student), absence threshold crossing (active advisor + active department coordinators, dedupe-keyed per generation), mid-term check-in (student). Inactive accounts are excluded.
- Every selector raises `403` for out-of-scope roles and returns `404` for out-of-scope ids; role/scope checks run before state validation so existence is not leaked.
- OpenAPI schema annotations cover all new endpoints and views; `ENUM_NAME_OVERRIDES` keeps `LogEntryTypeEnum` and `AttendanceStatusEnum` aligned across serializers.

## Files created or changed

- New app: `src/backend/apps/logbooks/` (`__init__`, `apps`, `models`, `selectors`, `serializers`, `services`, `views`, `urls`, `admin`, `migrations/0001_initial`, `migrations/0002_attendance_attendance_hours_absence`, `tests/{__init__,helpers,test_advisor_assignment,test_logbooks,test_attendance}`).
- New app: `src/backend/apps/evaluations/` (`__init__`, `apps`, `models`, `selectors`, `serializers`, `services`, `views`, `urls`, `admin`, `migrations/0001_initial`, `tests/{__init__,test_midterm}`).
- Existing modules: `src/backend/apps/placements/{models,services,selectors,serializers,views,urls,admin}.py` (advisor assignment + scoping + cancellation closure), `src/backend/apps/applications/selectors.py` and `src/backend/apps/documents/selectors.py` (advisor scope by assignment rows), `src/backend/apps/common/query.py` (`parse_date_param`), `src/backend/config/settings/base.py` (`LOCAL_APPS`, OpenAPI enum overrides; `UNEXCUSED_ABSENCE_LIMIT` was already configured), `src/backend/config/urls.py` (new URL patterns).
- Docs: `docs/requirements/workflows.md`, `docs/requirements/conflict-register.md` (docs-first commit `3e1a4c7`), `docs/database/data-dictionary.md`, `docs/database/erd.md`, `docs/architecture.md`, `docs/roadmap.md`, `docs/milestone-5-report.md`, `README.md`.
- No frontend source changes; React screens for these APIs are scheduled for Milestone 8.

## Assumptions recorded before implementation

Committed in `docs/requirements/workflows.md` §4–§8 and `docs/requirements/conflict-register.md` before code was written (commit `3e1a4c7`):

- **A-33 — advisor assignment/reassignment:** department Coordinator only on `OFFICIAL` placements; active same-department advisor; reassignment requires non-empty reason, closes old row and inserts new; same advisor rejected; history preserved; read-history for any placement viewer; active advisor embedded in placement; cancellation closes active assignments; advisors with any assignment row read placement/application/documents, writes require active assignment; notifications to new advisor, previous active advisor and student; audit `placement.advisor_assigned`.
- **A-34 — logbooks:** `DAILY`/`WEEKLY`, hours > 0 ≤ 24/168, non-empty activities, optional issues; owning student only; `OFFICIAL` + `today <= end_date`; `start_date <= entry_date <= min(end_date, today)`; no delete; audit `logbook.created`/`logbook.updated`; active advisor notified on create; only currently assigned advisor comments (append-only, non-empty, audit `logbook.feedback_added`, student notified); supervisors `403` on general endpoints. `C-02` resolved to `DAILY`/`WEEKLY`.
- **A-35 — attendance/absence/supervisor summary:** one row per placement/date; `PRESENT` hours `(0,24]`, absences NULL; students only `PRESENT`/`ABSENT_UNEXCUSED`, edit only non-`ABSENT_EXCUSED` unclassified rows; active advisor or department Coordinator classifies to a differing target, sets classifier fields, optional remarks replacement, audits `attendance.classified`, notifies student; every attendance write recomputes `absence_failure_triggered = COUNT(ABSENT_UNEXCUSED) >= UNEXCUSED_ABSENCE_LIMIT` (default 10) with generation/dedupe notifications and trigger/clear audits; supervisor read-only `GET /api/supervisor/log-summary/` limited to own-company `OFFICIAL`/`COMPLETED` placements and log-entry data only.
- **A-36 — mid-term:** `evaluations.MidTermEvaluation` created only by active assigned advisor on `OFFICIAL` placement; non-empty comments; date within placement and ≤ today; multiple notes; no update/delete; audit `evaluation.midterm_created`; notify student; read scoping across student/advisor/coordinator/UIL; supervisors `403`.

## Requirements addressed

- **FR-11 (advisor assignment and logbook):** coordinator assigns/reassigns advisors with preserved history; assigned advisors get scoped access to placements, applications and documents; students record daily/weekly logbook entries while the internship is active.
- **FR-12 (attendance):** students record daily attendance (present with hours, or unexcused absence) within the placement date window; staff classify absences.
- **FR-13 (advisor feedback/monitoring):** currently assigned advisor comments on log entries (append-only), placements embed the active advisor, and the supervisor read-only log summary is available for own-company interns (C-03).
- **FR-14 (mid-term check-in):** assigned advisor records dated check-in notes with comments; visible to the student, advisors with assignment history, coordinator and UIL admin.
- **FR-15 (absence failure flag):** `Placement.absence_failure_triggered` recomputed on every attendance write against the configured threshold (default 10), with trigger/clear audit and threshold-crossing notifications.
- **RBAC / FR-02:** backend role and object scoping on every endpoint; out-of-scope ids return `404`; forbidden roles return `403`; supervisor summary restricted to own-company placements.
- **NFR-02 / NFR-06 / NFR-08:** transactional writes with row locks where state changes, append-only history (assignments, feedback, log entries with no delete, attendance records, mid-term notes), audit trail, in-app notifications.

## Verification executed (actual results)

Working directory: `src/backend`, interpreter `.venv` (Python 3.14.7), test settings `config.settings.test` (in-memory SQLite locally because `TEST_DATABASE_URL` is not set).

| Check | Command | Actual result |
|---|---|---|
| Backend lint | `ruff check .` | `All checks passed!` (exit 0) |
| Backend tests | `python -m pytest -q` | `202 passed` (exit 0; ~19–21 s) |
| Coverage | `python -m pytest --cov=apps --cov-report=term-missing -q` | `202 passed`, total app coverage `98%` (8006 statements, 198 missed) |
| Django check | `python manage.py check --settings=config.settings.test` | `System check identified no issues (0 silenced).` |
| Migration drift | `python manage.py makemigrations --check --dry-run --settings=config.settings.test` | `No changes detected` |
| Migration apply | `python manage.py migrate --settings=config.settings.test` | Fresh database applied all migrations including `placements.0002_advisorassignment`, `logbooks.0001_initial`, `logbooks.0002_attendance_attendance_hours_absence`, `evaluations.0001_initial` cleanly |
| OpenAPI schema | `python manage.py spectacular --validate --settings=config.settings.test --file ...` | exit 0, no warnings, 0 errors |
| Frontend | unchanged in this milestone; CI `Frontend` job passed | — |

### CI verification on PostgreSQL 16 (GitHub Actions, PR #13)

Workflow run `52175802577` on head `7af2c58` (docs-first, implementation/tests and docs commits): `Backend` **success** (PostgreSQL 16 service via `TEST_DATABASE_URL`, Ruff, Django check, OpenAPI validation, full pytest suite with coverage), `Frontend` **success**, `Docker` **success**. The later report-verification commit is documentation-only and re-runs CI on the PR.

Test breakdown: **202 total = 174 previous + 28 new** tests:

| Area | Tests | Highlights |
|---|---|---|
| Advisor assignment (`test_advisor_assignment.py`) | 7 | Model constraints (partial unique active row, state CHECK, history rows, ordering); assign workflow with notifications/audit; reassignment closes old row, requires reason, preserves history and notifications to new/previous advisor + student; non-`OFFICIAL` placements rejected; cancellation closes active assignment with audit metadata; advisor-scoped placement/application/document access (active and historical rows) vs unassigned advisor; related manager unchanged |
| Logbooks and supervisor summary (`test_logbooks.py`) | 8 | Model constraints (entry type check, positive hours, duplicate dates allowed, feedback FK); create workflow (defaults, trimming, audit, active-advisor notification, no notification without advisor); validation/scope matrix (roles 403, out-of-scope 404, hours caps, activities, date window, non-official/ended placements); edit workflow (partial updates, changed-field audit, no-op, weekly hours, cancelled placement, after end); append-only advisor feedback permissions and reassignment/cancellation write loss; list/detail scoping for all five roles, filters and invalid params, DELETE not allowed; supervisor summary read-only/company-scoped fields, counts, total hours, latest date, exclusions, feedback/attendance leakage checks, other supervisor isolation, empty logs, cancelled exclusion, non-supervisor 403s |
| Attendance and threshold (`test_attendance.py`) | 9 | Model constraints (hours/status checks, unique placement/date); record workflow (PRESENT/absence, audit, duplicate guard, roles/scope, field validation, date window, cancelled/ended placements); edit guards (unclassified vs staff-classified/excused lock, audit, no-op, student converting unclassified absence, cancelled placement, after end); classify permissions/status validation/remarks replacement/audit/notifications; classify blocked when placement not official; threshold trigger/clear cycles with `override_settings(UNEXCUSED_ABSENCE_LIMIT=3)` and generation/dedupe keys, active-only coordinator recipients, no duplicate triggers, re-trigger generation 2; default limit of 10; list/detail scoping and filters across roles |
| Mid-term check-ins (`test_midterm.py`) | 4 | Model non-empty comment constraint and ordering; create workflow (roles/scope, placement/date/comment validation, audit, notification, multiple notes, non-official block, no update/delete 405); list/detail scoping and filters for all roles; reassignment preserves historical read access for previous and new advisor while only the active advisor can create |

Key behaviours proven by tests:

- Database CHECK and partial unique constraints reject invalid advisor assignment states, logbook entry types/hours, attendance status/hours combinations and blank mid-term comments; duplicate attendance dates are blocked while multiple log entries on the same date are allowed.
- Every workflow write writes its audit entry and in-app notifications in the same transaction; rejected/denied attempts change nothing and create no notifications or audit rows.
- Out-of-scope role/department/ownership requests return `403`/`404` consistently across all new endpoints; supervisor summary is read-only, company-scoped and limited to log-entry fields.
- Reassignment transfers write access (feedback, classification, mid-term creation) to the new advisor while the previous advisor retains read access to placements, applications, documents, log entries and mid-term notes.
- The absence threshold flag recomputes on every attendance write (record, edit, classify), sends dedupe-keyed notifications to the active advisor and active department coordinators only on a false→true transition, and records threshold-cleared audits on a true→false transition.

## Environment limitations

- Local tests ran on SQLite because the local PostgreSQL password is unknown; the GitHub Actions `Backend` job runs the same suite against PostgreSQL 16 via `TEST_DATABASE_URL`, which verifies the PostgreSQL-specific CHECK constraints, partial unique indexes, `select_for_update(of=("self",))` locking and migrations.
- Docker CLI is not installed on this machine; the production image build is verified by the CI `Docker` job.
- The React frontend is unchanged in this milestone (backend-only milestone); advisor/logbook/attendance/mid-term screens are scheduled for Milestone 8.
- The branch is pushed as PR #13; `main` is protected and requires at least one approving review from another group member before merge, so peer approval and merge are pending at the time of writing. The GitHub Project Board item for Issue #12 must be moved manually (the available token lacks `project` scope).

## Remaining issues / follow-ups

1. **Milestone 6 evaluation and report workflows:** `EvaluationCriterion`, `SupervisorEvaluation` (`DRAFT`/`SUBMITTED`), `EvaluationScore`, `FinalReport` with PDF validation, lateness flag and Coordinator acknowledgement, missing-evaluation alerts, and `FINAL_REPORT`/`COMPLETION_CERTIFICATE` document types.
2. **Frontend screens (Milestone 8):** advisor assignment UI, logbook entry forms, attendance calendar/classification views, supervisor summary page, mid-term check-in page, and notification links for the new categories.
3. **Stakeholder confirmations:** A-33 (cross-department advisors, reassignment reason visibility), A-34 (same-date daily/weekly entries, no student deletion, edits after feedback), A-35 (C-03 supervisor summary fields, who approves excuses, student edit of unclassified absences), A-36 (numeric midpoint window, supervisor visibility of check-in notes).
4. **Race-condition hardening:** assignment and attendance writes use row locks and database constraints; if a concurrent insert still surfaces as `IntegrityError` in production it can be mapped to a field-keyed `400`.
5. **Notification delivery:** in-app only (A-19); no email/SMS delivery is attempted.

## Recommended next step

**Milestone 6 — Supervisor Evaluation, Final Report and Document Workflows:** implement evaluation criteria master data, supervisor evaluation form (draft/submit with criterion scores), final report submission with PDF validation, lateness flag and coordinator acknowledgement, and the remaining document types/notifications/audit/tests.
