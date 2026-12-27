# Milestone 3 Report — Master Data, Internship Opportunities and Eligibility Verification

Date: 2026-12-27
Branch: `feat/master-data-eligibility`

## What was implemented

### 1. Schema additions and migrations

| App | Model / change | Migration |
|---|---|---|
| `accounts` | `Student` eligibility CHECK constraint (`PENDING`, `ELIGIBLE`, `INELIGIBLE`) | `accounts.0002_student_student_eligibility_valid` |
| `notifications` | New `Notification` model | `notifications.0001_initial` |
| `opportunities` | New `Position` model | `opportunities.0001_initial` |

- **`opportunities.Position`** (FR-05): `company` (FK → `Company`, `PROTECT`), `title`, `description`, `requirements`, `duration_weeks`, `year` (Ethiopian Calendar label, A-15), `semester` (`1` or `2`), `slots` (default `1`), `status` (`ACTIVE` default / `RETIRED`), `application_deadline` (nullable Gregorian date, A-21), `created_by` (FK → `User`, `SET_NULL`), plus `created_at`/`updated_at`.
  - Database CHECK constraints: `slots >= 1`, `duration_weeks >= 1`, `year >= 1`, `semester IN (1, 2)`, `status IN ('ACTIVE', 'RETIRED')`.
  - Indexes: `(status, year, semester)` and `(status, title)`.
  - Derived, never stored (ERD rule): `reserved_slots` = count of `Application` rows with status `APPROVED`/`PLACED`, and `available_slots = slots − reserved_slots`. Until the `applications` app arrives in Milestone 4, a lazy model lookup returns `0` reserved slots; slot guards in the update/activation services already use the same helper so Milestone 4 only has to add the real model.
- **`notifications.Notification`**: `recipient` (FK → `User`, `PROTECT`), `category` (`APPLICATION`, `PLACEMENT`, `LOGBOOK`, `ATTENDANCE`, `EVALUATION`, `REPORT`, `DEFENSE`, `GRADE`, `CERTIFICATE`, `ACCOUNT`, `ELIGIBILITY`), `title`, `message`, `link`, optional `dedupe_key`, `is_read`, `read_at`, `created_at`.
  - Partial unique constraint `(recipient, dedupe_key) WHERE dedupe_key IS NOT NULL` prevents duplicate automated alerts while allowing many notifications without a key.
  - Index `(recipient, is_read, created_at)` for the inbox.
- **`accounts.Student`**: DB CHECK constraint `eligibility_status IN ('PENDING', 'ELIGIBLE', 'INELIGIBLE')` as defense in depth alongside model choices and service rules.
- Existing migrations were not edited; all new migrations were generated with `manage.py makemigrations` and applied cleanly on a fresh database.

### 2. Master data APIs — departments and academic programs

New app modules: `apps/departments/{selectors,serializers,services,views,urls}.py` and `apps/companies/{selectors,serializers,services,views,urls}.py`.

| Method | Endpoint | Access / behaviour |
|---|---|---|
| GET | `/api/departments/` | UIL Admin sees all; Coordinator/Advisor see only their own department; other roles `403`. Filters: `is_active`, `search` (name/code/description). Paginated. |
| POST | `/api/departments/` | UIL Admin only. Audit `department.created`. |
| GET / PATCH | `/api/departments/<id>/` | GET scoped as above; PATCH UIL Admin only. Audit `department.updated` with `from`/`to` changes. No DELETE (records are deactivated via `is_active`, history preserved). |
| GET | `/api/programs/` | UIL Admin sees all; Coordinator/Advisor see only programs of their own department. Filters: `department`, `is_active`, `search` (program or department name/code). |
| POST | `/api/programs/` | UIL Admin only. Requires an **active** department. Audit `program.created`. |
| GET / PATCH | `/api/programs/<id>/` | GET scoped; PATCH UIL Admin only. `department` is immutable after creation; reactivating a program in an inactive department is rejected. Audit `program.updated`. |

- Out-of-scope detail requests return `404` (no existence leak).
- Names/codes are unique case-insensitively with field-keyed `400` errors (pre-checked in services; database unique constraints remain the backstop).
- Deactivating a department does not cascade to its programs or accounts (A-22).
- Partial updates pass the instance to the serializer so unchanged unique fields do not trip DRF uniqueness validators; actual change computation and audit metadata live in the service layer.

### 3. Master data APIs — host organizations (FR-04)

| Method | Endpoint | Access / behaviour |
|---|---|---|
| GET | `/api/companies/` | UIL Admin, Coordinator, Advisor: all companies (including inactive, for historical context). Student: active companies only. Supervisor: only their own company. Other/unauthenticated: `403`. Filters: `is_active`, `organization_type`, `industry`, `location`, `search` (name/industry/location/contact person/email). |
| POST | `/api/companies/` | UIL Admin only. Audit `company.created`. |
| GET / PATCH | `/api/companies/<id>/` | GET scoped as above (out-of-scope `404`); PATCH UIL Admin only. Audit `company.updated`. No DELETE; deactivate via `is_active`. |

- Case-insensitive unique company name (service pre-check + existing `Lower("name")` DB constraint).
- Validation: required text fields non-blank, email format, `organization_type` in `PRIVATE`/`GOVERNMENT`/`NGO`/`OTHER` (default `OTHER`).
- Deactivating a company never cascades to its positions (A-22); students simply stop seeing that company's positions, and UIL cannot create or activate positions for an inactive company.

### 4. Internship positions / opportunities (FR-05, FR-06)

| Method | Endpoint | Access / behaviour |
|---|---|---|
| GET | `/api/positions/` | Role-scoped: Student sees only `ACTIVE` positions of `ACTIVE` companies; Supervisor sees positions of their own company; UIL Admin/Coordinator/Advisor see all. Search `search` matches title, description, requirements, and company name/industry/location. Filters: `company`, `industry`, `location`, `year`, `semester`, `status` (`status` is ignored for students, who always see only active positions). Invalid filter values return `400`. Paginated. |
| POST | `/api/positions/` | UIL Admin only. Rejects inactive companies. Creates as `ACTIVE`, records `created_by`, audits `position.created`. |
| GET / PATCH | `/api/positions/<id>/` | GET scoped (out-of-scope/retired/inactive-company position returns `404` for students); PATCH UIL Admin only. Company and status are immutable via PATCH (status changes only via lifecycle actions); attempts to lower `slots` below reserved slots return `400`. Audit `position.updated` with field changes. |
| POST | `/api/positions/<id>/retire/` | UIL Admin only. `ACTIVE → RETIRED`; retiring an already retired position returns `400`; audit `position.retired`. |
| POST | `/api/positions/<id>/activate/` | UIL Admin only. `RETIRED → ACTIVE`; rejects inactive company or `slots < reserved_slots`; activating an already active position returns `400`; audit `position.activated`. |

- Responses include the nested company summary, creator id/name, timestamps, and derived `reserved_slots` / `available_slots`.
- Validation covers required text fields, positive `duration_weeks`/`year`, `semester` in `{1,2}`, `slots >= 1`, and optional ISO date `application_deadline`. Database CHECK constraints duplicate the critical numeric/state rules.
- Lifecycle actions lock the position row with `select_for_update()` inside a transaction and write their audit entry in the same transaction.
- `application_deadline` is stored and exposed in Milestone 3; enforcement when submitting applications is scheduled for Milestone 4 (A-21).

### 5. Student roster and coordinator eligibility verification (FR-02, A-01, A-23)

New app module `apps/students/` (the `Student` model itself remains in `accounts`):

| Method | Endpoint | Access / behaviour |
|---|---|---|
| GET | `/api/students/` | UIL Admin sees all students; Coordinator sees only students in programs of their own department; other roles `403`. Filters: `eligibility_status`, `program`, `department` (still bounded by caller scope), `academic_year` (partial, case-insensitive), `is_active`, `search` (student number/full name/username/email). |
| GET | `/api/students/<id>/` | UIL Admin any; Coordinator own department only; Student own record only; out-of-scope `404`; Advisor/Supervisor `403`. |
| POST | `/api/students/<id>/eligibility/` | Department Coordinator only — UIL Admin, Advisor, Supervisor and Student receive `403`. Coordinator may only target own-department students; other-department or unknown ids return `404`. |

Eligibility workflow (`verify_student_eligibility`):

- Payload: `status` (`ELIGIBLE` or `INELIGIBLE`) and optional `note` (max 2000 chars). `PENDING` is the initial state only and cannot be set through the API.
- `INELIGIBLE` requires a non-empty `note`; `ELIGIBLE` accepts an optional note. Notes are trimmed before storage.
- Repeating the current status returns `400`; inactive student accounts cannot be verified (`400`).
- Inside `transaction.atomic()` the student row is locked with `select_for_update()`; stores `eligibility_status`, `eligibility_note`, `eligibility_verified_by` (the acting coordinator) and `eligibility_verified_at`.
- Writes audit `student.eligibility_verified` on entity `accounts.Student` with metadata: `student_number`, `from`, `to`, `previous_note`, `note`, `reclassified` (`false` for initial `PENDING → X`, `true` for later changes).
- Creates an in-app `ELIGIBILITY` notification for the student on every status change (initial verification and reclassifications), including the note when present.
- Response returns the full updated student representation (account summary, program/department names and codes, eligibility metadata).

### 6. In-app notifications

| Method | Endpoint | Access / behaviour |
|---|---|---|
| GET | `/api/notifications/` | Any authenticated user; always limited to the caller's own inbox. Filters: `is_read` (`true`/`false`), `category`. Paginated, newest first. |
| POST | `/api/notifications/<id>/read/` | Marks one of the caller's notifications read; other users' ids return `404`. Idempotent (already-read rows keep their original `read_at`). |
| POST | `/api/notifications/read-all/` | Marks all unread notifications of the caller as read and returns `{"detail", "updated"}`; other users are untouched. |

`apps/notifications/services.py` provides `notify()` (optional `dedupe_key` returns the existing notification instead of duplicating), `mark_notification_read()` and `mark_all_notifications_read()`. Admin registration for notifications is read-only/add-disabled because notifications are produced only inside business transactions.

### 7. Supervisor binding update (extends Milestone 2 user API)

- `PATCH /api/users/<id>/` now also accepts `company` and `job_title` for `SUPERVISOR` accounts (UIL Admin only; coordinators cannot see supervisors in their scope and receive `404`).
- Rebinding to an inactive company is rejected with `company: 400`; binding fields on non-supervisor accounts are rejected with field-keyed `400`.
- Changes are audited under the existing `user.updated` action with `from`/`to` metadata; no-op updates write no audit entry.

### 8. Permissions, scoping and query helpers

- Added `IsMasterDataReader` (UIL Admin, Coordinator, Advisor) and `IsUILAdminOrCoordinatorOrStudent` in `apps/common/permissions.py`.
- Added `apps/common/query.py` (`parse_bool_param`, `parse_int_param`) so list endpoints return consistent field-keyed `400` responses for invalid query parameters.
- Views stay thin; selectors own role/department scoping and 404 behaviour; services own transactions, writes, locks and audit entries.

### 9. OpenAPI documentation

- Every new endpoint uses `@extend_schema` with tags (`Master Data`, `Opportunities`, `Students`, `Notifications`), summaries, descriptions, query parameters, request serializers and response serializers.
- The schema now exposes 16 new paths (departments, programs, companies, positions and lifecycle actions, students and eligibility, notifications inbox/read/read-all).
- `manage.py spectacular --validate` finishes with exit code 0 and no warnings or errors.

## Files created or changed

- Schema/models: `apps/accounts/models.py` (+ migration `accounts/0002_student_student_eligibility_valid.py`), new app `apps/notifications/` (`__init__`, `apps`, `models`, `migrations/0001_initial`, `admin`, `services`, `selectors`, `serializers`, `views`, `urls`), new app `apps/opportunities/` (`__init__`, `apps`, `models`, `migrations/0001_initial`, `admin`, `selectors`, `serializers`, `services`, `views`, `urls`).
- Master data: `apps/departments/{selectors,serializers,services,views,urls}.py`, `apps/companies/{selectors,serializers,services,views,urls}.py`.
- Students/eligibility: `apps/students/{__init__,apps,selectors,serializers,services,views,urls}.py`.
- Accounts binding update: `apps/accounts/{serializers,services,views}.py`.
- Shared: `apps/common/{permissions,query}.py`, `config/settings/base.py` (`LOCAL_APPS`), `config/urls.py`.
- Tests: `apps/departments/tests/test_master_data.py`, `apps/companies/tests/test_companies.py`, `apps/opportunities/tests/test_positions.py`, `apps/notifications/tests/test_notifications.py`, `apps/students/tests/test_eligibility.py`, `apps/accounts/tests/test_supervisor_binding.py`.
- Docs: `docs/requirements/conflict-register.md` (A-21, A-22, A-23; A-01 note), `docs/database/data-dictionary.md`, `docs/database/erd.md`, `docs/milestone-3-report.md`, `docs/roadmap.md`, `README.md`.
- No frontend source changes were required for this milestone; the React screens for these APIs are part of Milestone 8.

## Assumptions recorded before implementation

All three were added to `docs/requirements/conflict-register.md` in a docs-first commit before code was written:

- **A-21 — `Position.application_deadline`:** the roadmap asks for position deadlines but FR-05 and the original schema define none. Added as an optional Gregorian `DateField`; stored, exposed and documented in Milestone 3, enforced by the application service in Milestone 4.
- **A-22 — Deactivation propagation:** deactivating a department, program or company never cascades and never deletes history; it only blocks selecting the record for new accounts/positions/program creation and position activation, and hides inactive companies' positions from students. Existing records remain readable to scoped staff.
- **A-23 — Eligibility transitions, notes and notifications:** coordinator-only `PENDING → ELIGIBLE/INELIGIBLE` and reclassification; `INELIGIBLE` requires a note; repeating the current status is rejected; each change stores verifier/time, audits `from`/`to`/notes/reclassified, and notifies the student (initial verification included).

## Requirements addressed

- **FR-04 (host organizations):** UIL Admin adds/updates company records with ID, name, industry, location, contact info and type; no hard deletes; scoped reads.
- **FR-05 (internship positions):** UIL Admin creates, edits, retires and reactivates postings linked to companies with title, description, duration, year/semester, requirements and slots; only active positions of active companies are visible to students.
- **FR-06 (search/filter/detail):** students can search active positions by company name, industry, location, title, description and requirements, filter by company/industry/location/year/semester, and view position detail.
- **FR-02 / RBAC:** all new endpoints enforce role permissions and object scoping on the backend; out-of-scope resources return `404`; privileged writes are UIL Admin/Coordinator only as designed.
- **Eligibility (A-01):** coordinator verification with note, verifier/timestamp metadata and audit trail.
- **NFR-02 (security):** validation, case-insensitive uniqueness, transactional writes and row locks on lifecycle/eligibility transitions.
- **NFR-06 (auditability):** audit entries for department/program/company create/update, position create/update/retire/activate, and eligibility verification.
- **Database design:** `Position` and `Notification` implemented as documented; new A-21/A-22/A-23 rules reflected in ERD, data dictionary and conflict register.

## Verification executed (actual results)

Working directory: `src/backend`, interpreter `.venv` (Python 3.14.7), test settings `config.settings.test` (in-memory SQLite locally because `TEST_DATABASE_URL` is not set).

| Check | Command | Actual result |
|---|---|---|
| Backend lint | `ruff check .` | `All checks passed!` (exit 0) |
| Backend tests | `python -m pytest -q` | `124 passed in 4.43s` (exit 0) |
| Coverage | `python -m pytest --cov=apps --cov-report=term-missing -q` | `124 passed`, total app coverage `97%` |
| Django check | `python manage.py check --settings=config.settings.test` | `System check identified no issues (0 silenced).` |
| Migration drift | `python manage.py makemigrations --check --dry-run --settings=config.settings.test` | `No changes detected` |
| Migration apply | `python manage.py migrate --settings=config.settings.test` | Fresh database applied `accounts.0002_student_student_eligibility_valid`, `notifications.0001_initial`, `opportunities.0001_initial` and all dependencies cleanly |
| OpenAPI schema | `python manage.py spectacular --validate --settings=config.settings.test --file ...` | exit 0, no warnings, 0 errors |

### CI verification on PostgreSQL 16 (GitHub Actions, PR #9)

The first CI run on this branch failed the `Backend` job on PostgreSQL while all 124 tests passed locally on SQLite: `select_for_update()` combined with `select_related()` made PostgreSQL lock the joined `companies`/`users`/`programs`/`departments` tables, and the nullable outer joins raised `FOR UPDATE cannot be applied to the nullable side of an outer join`. Committed fix `f3d4a23` scopes the row locks to the locked model's own table with `select_for_update(of=("self",))` in `apps/opportunities/services.py` (update, retire, activate) and `apps/students/services.py` (eligibility verification). Row-level serialization of the position/student record is preserved; related rows are read, not locked.

Result of the CI run on `f3d4a23` (run 52122893067): `Backend` **success** (PostgreSQL 16 service, Ruff, Django check, OpenAPI validation, full pytest suite), `Frontend` **success**, `Docker` **success**.

Test breakdown: **124 total = 48 existing + 76 new** tests:

| Area | Tests | Highlights |
|---|---|---|
| Departments & programs | 20 | role/department scoping, 403/404 behaviour, case-insensitive uniqueness, inactive-department rules, program department immutability, audit entries, filters/search, no DELETE |
| Companies | 10 | UIL-only writes, student active-only and supervisor own-company scope, validation, audit, deactivation not cascading to positions, filters/search |
| Positions | 20 | 5 parametrized DB CHECK constraint cases, student visibility of retired/inactive-company positions, staff/supervisor scoping, create/update validation, immutable company/status, reserved-slot guards (monkeypatched until M4), retire/activate lifecycle and guards, audit, search/filters |
| Notifications | 10 | dedupe service and partial unique constraint, idempotent read/read-all, own-inbox isolation (404 for others), filters, pagination, auth |
| Students & eligibility | 10 | DB CHECK constraint, list/detail scoping, filters/search, `PENDING → ELIGIBLE/INELIGIBLE`, note requirement, reclassification audit metadata, notifications, duplicate/inactive validation, role denial, out-of-department 404, coordinator without profile denied |
| Supervisor binding | 6 | UIL update company/job title with audit, inactive company rejected, non-supervisor binding fields rejected, no-op, coordinator cannot rebind, non-UIL/coordinator denied |

Key behaviours proven by tests:

- Database CHECK constraints reject invalid `slots`, `duration_weeks`, `year`, `semester`, `status` and `eligibility_status` values; the notification partial unique constraint blocks duplicate `(recipient, dedupe_key)` pairs while allowing repeated `NULL` keys and the same key for different recipients.
- Students never see retired positions or positions of inactive companies even when passing `status=RETIRED` or searching for them; detail requests return `404`.
- Position lifecycle actions are UIL-only, reject no-op transitions, and activation is blocked for inactive companies or insufficient slots.
- Eligibility verification is Coordinator-only and department-scoped; failed/denied attempts change nothing and create no notifications; successful changes update verifier/timestamp, write audit metadata (`from`, `to`, `previous_note`, `note`, `reclassified`) and create an `ELIGIBILITY` notification for the student.
- Every master-data write is audited with the acting user and role; no-op PATCH requests do not create audit entries.
- Out-of-scope records return `404` across departments, programs, companies, positions, notifications, students and user binding updates.

## Environment limitations

- Local tests ran on SQLite because the local PostgreSQL password is unknown; the GitHub Actions `Backend` job runs the same suite against PostgreSQL 16 via `TEST_DATABASE_URL`, which verifies the PostgreSQL-specific CHECK constraints, partial unique index and `Lower("name")` unique constraint.
- Docker CLI is not installed on this machine; the production image build is verified by the CI `Docker` job.
- The React frontend is unchanged in this milestone (backend-only milestone); authentication screens, master-data screens and opportunity/eligibility screens are scheduled for Milestone 8.
- The branch is pushed as a pull request; `main` is protected and requires at least one approving review from another group member before merge, so merge approval is still pending at the time of writing.

## Remaining issues / follow-ups

1. **Milestone 4 integration hooks:** enforce `Position.application_deadline` when submitting applications (A-21), replace the `reserved_slots_for` fallback with the real `Application` query and make the slot guards part of the approve/placement transaction, and auto-cancel other pending applications when a placement becomes official (C-05).
2. **Stakeholder confirmations:** A-21 (position deadline calendar/expiry time), A-22 (whether company deactivation should bulk-retire positions), A-23 (whether reasons are required for every decision and whether initial verifications should also notify students), and A-01 (evidence/threshold and per-year eligibility history).
3. **Frontend:** screens for master data management, opportunity search/detail, coordinator eligibility verification, and the notification inbox are pending Milestone 8.
4. **Notification delivery:** in-app only (A-19); no email/SMS delivery is attempted.
5. **Race-condition hardening:** case-insensitive uniqueness is pre-checked in services and backed by database constraints; a simultaneous duplicate create could still surface as a database `IntegrityError` (500) rather than a field-keyed `400` and can be mapped if needed.

## Recommended next step

**Milestone 4 — Applications, Coordinator Approvals, Official Letters and Placement Confirmation:** student applications against active positions with deadline/slot/duplicate/eligibility rules, coordinator approve/reject, official request letters, company acceptance upload and placement confirmation, using the `Position`/`Student` hooks and audit/notification services added in Milestone 3.
