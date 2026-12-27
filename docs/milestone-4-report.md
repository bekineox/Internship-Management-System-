# Milestone 4 Report — Applications, Coordinator Approvals, Official Letters and Placement Confirmation

Date: 2026-12-27
Branch: `feat/applications-placements` (Issue #10, PR #11)
Docs-first commit: `b9d50bf` (`docs/requirements/workflows.md`, conflict-register assumptions A-21 and A-24…A-32)

## What was implemented

### 1. Schema additions and migrations

| App | Model / change | Migration |
|---|---|---|
| `applications` | New `Application` model with statuses, decision fields and constraints | `applications.0001_initial` |
| `placements` | New `Placement` model (existing design, status extended with `PENDING_ENDORSEMENT` per A-30) | `placements.0001_initial` |
| `documents` | New `Document` model, private random upload path, owner/type CHECK constraints | `documents.0001_initial` |
| `opportunities` | `reserved_slots_for` selector switched from the Milestone 3 fallback to a real `Application` count | no migration |

- **`applications.Application`** (FR-07, FR-08): `student` (FK → `Student`, `PROTECT`), `position` (FK → `Position`, `PROTECT`), `status` (`PENDING` default, `APPROVED`, `REJECTED`, `PLACED`, `CANCELLED`), `applied_at`, `reviewed_by` (FK → `User`, `SET_NULL`), `reviewed_at`, `decision_note`, `updated_at`.
  - Database CHECK: `application_status_valid`.
  - Partial unique constraints: `uniq_active_app_student_pos` on `(student, position)` WHERE `status IN ('PENDING','APPROVED')`; `uniq_reserved_app_student` on `(student)` WHERE `status IN ('APPROVED','PLACED')`.
  - Indexes: `(student, status)`, `(position, status)`, `(status, applied_at)`.
- **`placements.Placement`** (FR-10, C-04, C-11): `application` (OneToOne → `Application`, `PROTECT`), `start_date`, `end_date`, `status` (`PENDING_ENDORSEMENT`, `OFFICIAL` default, `COMPLETED`, `CANCELLED`), `report_deadline`, `absence_failure_triggered`, `verified_by`/`verified_at`, `uil_endorsed_by`/`uil_endorsed_at`, `cancelled_at`, `cancellation_reason`, `completed_at`, `created_at`/`updated_at`.
  - Database CHECKs: `placement_dates_valid` (`end_date > start_date`), `placement_report_dl_valid` (`report_deadline IS NULL OR report_deadline >= start_date`), `placement_status_valid`.
  - Derived read-only properties `student`, `position`, `company` go through `application` (3NF; no duplicated columns); indexes `(status, end_date)`, `(status, report_deadline)`.
- **`documents.Document`** (FR-09, FR-10, NFR-08): `document_type` (`REQUEST_LETTER`, `ACCEPTANCE_LETTER`, `APPEAL_DOCUMENT`, `FINAL_REPORT`, `COMPLETION_CERTIFICATE`, `OTHER`), nullable `application`/`placement` FKs (`PROTECT`), `original_filename`, `file` (randomized `documents/<YYYY>/<MM>/<uuid>.<ext>`), `content_type`, `size_bytes`, `sha256`, `is_generated`, `is_late`, `uploaded_by`, `superseded_at`, `superseded_by` (self FK), `created_at`.
  - Database CHECKs: `doc_request_letter_owner` (generated + application-linked only), `doc_acceptance_owner` (application-linked only), `doc_placement_owner` (final report/certificate require placement), `document_type_valid`. The `change_request` column/constraint for `APPEAL_DOCUMENT` arrives with the change-request workflow in Milestone 7.
  - The table was created before any later document type needed `change_request_id`; the data dictionary notes that future column explicitly.
- Existing migrations were not edited; new migrations were generated with `manage.py makemigrations`, checked with `makemigrations --check --dry-run`, and applied cleanly on a fresh database.

### 2. Application workflow (FR-07, FR-08, C-05, A-21, A-24…A-26, A-29, A-32)

New app modules: `apps/applications/{models,selectors,serializers,services,views,urls,admin}.py`. Full transition table is in `docs/requirements/workflows.md` §1.

| Method | Endpoint | Access / behaviour |
|---|---|---|
| GET | `/api/applications/` | UIL Admin sees all; Coordinator sees students in own department; Student sees own; Advisor gets an empty list until assignments exist in M5 (as documented in M3); Supervisor `403`. Filters: `status`, `position`, `company`, `search` (student number/name/username, position title, company name). Invalid status/filter → field-keyed `400`. Paginated. |
| POST | `/api/applications/` | Student only (other roles `403`). Body `position` (integer id). Visible active position of an active company else `404`. Active account, not `INELIGIBLE` (A-25), `today <= application_deadline` in `Africa/Addis_Ababa` (A-21/A-26), reserved slots `< slots`, no `APPROVED`/`PLACED` application, no active (`PENDING`/`APPROVED`) application for the same position. Creates `Application(PENDING)`, audit `application.submitted`, notifies student and active department coordinators. |
| GET | `/api/applications/<id>/` | Scoped as above; out-of-scope `404`. Returns nested student/position/company summaries, reviewed-by, current `request_letter_document_id` and `acceptance_letter_document_id`, and a compact `placement` summary when one exists. |
| POST | `/api/applications/<id>/approve/` | Department Coordinator only (other roles `403`; other department `404`). Optional `note`. Application must be `PENDING`; locks application → position → student; active account; student `ELIGIBLE`; position `ACTIVE` + company active; no other `APPROVED`/`PLACED` application; reserved `< slots`. Sets `APPROVED`, reviewed-by/at, generates request-letter PDF `Document` (supersedes prior), audits `document.generated` + `application.approved`, notifies student. |
| POST | `/api/applications/<id>/reject/` | Department Coordinator only; `note` reason required; application `PENDING`. Sets `REJECTED`, audits `application.rejected`, notifies student with reason. |
| POST | `/api/applications/<id>/withdraw/` | Owning Student only; `PENDING → CANCELLED` with note `"Withdrawn by student."`; audits `application.withdrawn`. |
| POST | `/api/applications/<id>/cancel/` | Department Coordinator only; `APPROVED → CANCELLED` with required `note`; blocked if a placement record exists (message directs to cancel the placement instead); releases reserved slot. Audits `application.cancelled`, notifies student. |
| POST | `/api/applications/<id>/request-letter/` | Department Coordinator only; application must be `APPROVED` or `PLACED`. Always creates a new request-letter `Document` (`201`) and supersedes the prior current letter; audits `document.generated` with `regenerated: true`. |
| POST | `/api/applications/<id>/acceptance-letter/` | Owning Student only; multipart `file`. Application must be `APPROVED` and have no placement record. Validates extension (`pdf`/`jpg`/`jpeg`/`png`), allow-listed MIME matching the extension, matching magic bytes, non-empty, and size ≤ `MAX_UPLOAD_SIZE_MB` (default 5 MB). Stores under a private random path with SHA-256; supersedes the previous current acceptance letter; audits `document.uploaded`; notifies active department coordinators. |
| POST | `/api/applications/<id>/verify-acceptance/` | Department Coordinator only. Body `start_date`, `end_date` (Gregorian ISO dates, `end_date > start_date`, A-29). Application must be `APPROVED`, have no placement, and have a current acceptance letter. With `REQUIRE_UIL_PLACEMENT_ENDORSEMENT=false` (default C-04): creates `Placement(OFFICIAL)`, moves application to `PLACED`, auto-cancels other `PENDING` applications of the student (audited each with `auto_cancelled: true`, reason recorded on the application), audits `placement.created`, notifies student. With the setting `true`: creates `Placement(PENDING_ENDORSEMENT)`, leaves application `APPROVED` and other pending applications untouched, audits `placement.created`, notifies student and active UIL Admins. Returns `201` placement. |

- Re-application (A-24): only `PENDING`/`APPROVED` rows block a new application to the same position; after `REJECTED`, `CANCELLED`, or a cancelled placement the student can apply again as a new row while history is preserved.
- Deadline check uses `timezone.localdate()` in `Africa/Addis_Ababa`; tests prove the local calendar day is used.
- `ApplicationCreateSerializer` uses an integer `position` field so missing/unknown/out-of-scope positions resolve consistently to `404` in the service rather than leaking existence through validation errors.

### 3. Request-letter PDF and Ethiopian dual dates (FR-09, A-14, A-27)

- `apps/common/ethiopian_date.py`: Gregorian → Ethiopian (Amete Mihret) conversion and dual-date formatting using Julian Day Number arithmetic; 14 unit tests cover known reference pairs, a 40-year roundtrip, leap-year Pagume handling and invalid Ethiopian dates.
- `apps/documents/pdf.py` (`build_request_letter_pdf`, ReportLab): A4 request letter with neutral text header ("ARBA MINCH UNIVERSITY — Faculty of Computing and Software Engineering"), explicit placeholder banner (`PLACEHOLDER TEMPLATE: …`), addressee/company contact block, subject, student/program/department/position/duration/application-reference details table, placeholder signature line ("Name and signature to be completed"), and dual Gregorian/Ethiopian issue date. All dynamic values are XML-escaped before markup rendering. `pageCompression=0` keeps the content stream inspectable (tests verify text tokens).
- No official letterhead wording, reference-number format or signature block is invented; the document is explicitly a placeholder pending UIL validation.

### 4. Acceptance-letter upload, private storage and protected downloads (FR-10, NFR-08, A-28)

- `apps/documents/validators.py` validates extension, MIME type against an allow-list, magic bytes (`%PDF-`, PNG signature, JPEG SOI marker), non-empty content and configured max size; `upload_acceptance_letter` re-validates the bytes before storage.
- Original filenames are reduced to basenames for display/`Content-Disposition` only; stored files use a random UUID path under `MEDIA_ROOT` (never client-controlled), and the original bytes are never overwritten on supersession.
- `apps/documents/services.py` provides `create_document` (SHA-256, size, content type, audit `document.uploaded`/`document.generated` via caller) and `supersede_documents` (links previous current rows to the new row).
- `apps/documents/selectors.py` restricts downloads: UIL Admin any; Coordinator documents of own-department students; Student own; Advisor assigned placements (empty until Milestone 5 assignments); Supervisor `403` at the permission layer or `404` out of scope; unauthenticated `403`. Missing stored file returns `404`, not a server error.
- `GET /api/documents/<id>/download/` streams the file as an attachment with the stored `Content-Type`, `Content-Disposition: attachment; filename="…"`, `X-Content-Type-Options: nosniff` and `Cache-Control: private, no-store`. `MEDIA_URL` is never routed in any settings module.

### 5. Placement workflow and endorsement (FR-10, C-04, C-05, A-30, A-31)

New app modules: `apps/placements/{models,selectors,serializers,services,views,urls,admin}.py`. Transition table is in `docs/requirements/workflows.md` §2.

| Method | Endpoint | Access / behaviour |
|---|---|---|
| GET | `/api/placements/` | UIL Admin all; Coordinator own department; Student own; Supervisor own company; Advisor empty list until M5. Filters: `status`, `company`, `search` (student number/name, position title, company name). Paginated. |
| GET | `/api/placements/<id>/` | Scoped as above; out-of-scope `404`. Includes nested student/position/company summaries, verifier and endorser names, dates, cancellation reason. |
| POST | `/api/placements/<id>/endorse/` | UIL Admin only (`IsUILAdmin`). `PENDING_ENDORSEMENT → OFFICIAL` + application `PLACED` + auto-cancel other `PENDING` applications + audit `placement.endorsed` + notification; or records `uil_endorsed_by`/`uil_endorsed_at` on an `OFFICIAL` placement without changing status/application. Already endorsed or not endorsable status → `400`. |
| POST | `/api/placements/<id>/cancel/` | Department Coordinator only; other roles `403`, other department `404`. Placement must be `OFFICIAL` or `PENDING_ENDORSEMENT`; `reason` required (`400` otherwise). Sets placement `CANCELLED` (`cancelled_at`, `cancellation_reason`), application `CANCELLED` (reviewed-by/at, `decision_note=reason`), releases the reserved slot; audits `placement.cancelled` with slot counts; notifies student. `COMPLETED` placements cannot be cancelled. |

- Derived placement summaries on application detail and full `PlacementSerializer` output come from annotated/select-related querysets; views re-fetch after writes so responses are always computed from the database state.
- `endorse_placement` and `cancel_placement` run in `transaction.atomic()` with `select_for_update(of=("self",))` on the locked rows (PostgreSQL-safe with select_related joins).

### 6. Slot accounting integration (Milestone 3 hook completed)

- `apps/opportunities/selectors.py` `reserved_slots_for` now counts `Application` rows with status `APPROVED`/`PLACED`; `available_slots = slots − reserved_slots` in position responses reflects real applications.
- Approve and verify-acceptance lock the position row before re-checking reserved slots; approving above capacity returns a field-keyed `400`; lowering `slots` below reserved through the UIL PATCH endpoint is rejected with `400`.
- Cancelling an approved application or a placement releases the reserved slot and allows re-application.

### 7. Audit, notifications and scoping

- Audit actions added: `application.submitted`, `application.approved`, `application.rejected`, `application.withdrawn`, `application.cancelled` (manual release and auto-cancel with `auto_cancelled`), `placement.created`, `placement.endorsed`, `placement.cancelled`, `document.generated`, `document.uploaded`. All audit rows are written inside the same transaction as the state change and carry actor, entity and metadata (`from`/`to`, reasons, document ids, slot counts).
- In-app notifications: student on submission/approval/rejection/release/placement confirmation/verification pending/endorsement/cancellation; active department coordinators on new submission and acceptance-letter upload; active UIL Admins when endorsement is required. Inactive accounts are excluded.
- Every selector raises `403` for out-of-scope roles and returns `404` for out-of-scope ids; role/scope checks run before state validation so existence is not leaked.
- OpenAPI schema annotations cover all new endpoints and views; `ENUM_NAME_OVERRIDES` keeps `PositionStatusEnum`, `ApplicationStatusEnum`, `PlacementStatusEnum` aligned across serializers, and the shared `CompanySummarySerializer` is reused from `apps.opportunities.serializers` to remove duplicate component names.

## Files created or changed

- New apps: `src/backend/apps/applications/` (`__init__`, `apps`, `models`, `selectors`, `serializers`, `services`, `views`, `urls`, `admin`, `migrations/0001_initial`, `tests/`), `src/backend/apps/placements/` (same layout), `src/backend/apps/documents/` (same layout plus `validators.py`, `pdf.py`).
- Shared: `src/backend/apps/common/ethiopian_date.py`, `src/backend/apps/common/tests/test_ethiopian_date.py`.
- Existing modules: `src/backend/apps/opportunities/selectors.py` (real reserved-slot count), `src/backend/config/settings/base.py` (`LOCAL_APPS`, private media comments/config, `REQUIRE_UIL_PLACEMENT_ENDORSEMENT`, `MAX_UPLOAD_SIZE_MB`, OpenAPI enum overrides), `src/backend/config/settings/test.py` (isolated test `MEDIA_ROOT`), `src/backend/config/urls.py`, `src/backend/requirements/base.txt` (`reportlab>=4.2,<5.0`).
- Docs: `docs/requirements/workflows.md`, `docs/requirements/conflict-register.md` (docs-first commit `b9d50bf`), `docs/database/data-dictionary.md`, `docs/database/erd.md`, `docs/architecture.md`, `docs/roadmap.md`, `docs/milestone-4-report.md`, `README.md`.
- No frontend source changes; React screens for these APIs are scheduled for Milestone 8.

## Assumptions recorded before implementation

Committed in `docs/requirements/workflows.md` and `docs/requirements/conflict-register.md` before code was written:

- **A-21 / A-26 — deadline enforcement:** `application_deadline` is inclusive and evaluated against the `Africa/Addis_Ababa` calendar day (`today <= deadline`); a missing deadline means no deadline.
- **A-24 — re-application:** after rejection, cancellation (withdrawal/release/auto-cancel) or placement cancellation, a student may apply again as a new `Application` row; only `PENDING`/`APPROVED` rows block the same position and only `APPROVED`/`PLACED` rows block other applications.
- **A-25 — eligibility:** `PENDING` and `ELIGIBLE` students may submit; `INELIGIBLE` students may not; approval always requires `ELIGIBLE`.
- **A-27 — request-letter template/regeneration:** neutral text header + explicit placeholder banner + dual dates; regeneration is allowed while `APPROVED`/`PLACED` and supersedes the previous letter.
- **A-28 — acceptance-letter format:** `pdf`/`jpg`/`jpeg`/`png` with MIME + magic-byte + size validation; re-upload supersedes prior letters; late uploads are not flagged in Milestone 4.
- **A-29 — placement dates:** coordinator supplies `start_date` and `end_date` with `end_date > start_date`.
- **A-30 — optional UIL endorsement:** `Placement.status` gains `PENDING_ENDORSEMENT`; endorsement moves it to `OFFICIAL`, places the application and auto-cancels other pending applications; optional endorsement on an `OFFICIAL` placement only records endorser/time.
- **A-31 — placement cancellation:** coordinator cancels `PENDING_ENDORSEMENT`/`OFFICIAL` placements with a required reason, releases the slot and cancels the application.
- **A-32 — auto-cancel wording/audit:** the generated reason string and `auto_cancelled: true` audit metadata are fixed and tested.
- **C-04 operationalization:** coordinator acceptance verification makes a placement official by default; mandatory UIL endorsement is an opt-in environment setting (`REQUIRE_UIL_PLACEMENT_ENDORSEMENT=false` default).

## Requirements addressed

- **FR-07 (application submission/tracking):** students view active opportunities and submit applications; duplicate/active/approved guards, deadline, slot and eligibility checks; withdrawal and re-application.
- **FR-08 (coordinator review):** department coordinators approve/reject/release applications with reasons, notifications, audit and slot accounting.
- **FR-09 (internship request letter):** generated PDF stored as a private document and downloadable only to scoped users; regenerable with supersession history.
- **FR-10 (acceptance and placement confirmation):** scanned acceptance-letter upload with content validation; verification creates the placement (with optional UIL endorsement), places the application, auto-cancels other pending applications, and supports cancellation with slot release.
- **RBAC / FR-02:** backend role and object scoping on every endpoint; out-of-scope ids return `404`; forbidden roles return `403`.
- **NFR-02 / NFR-06 / NFR-08:** transactional writes with row locks, validated uploads, private randomized storage, nosniff/no-store attachment downloads, SHA-256 checksums, append-only audit trail, in-app notifications.

## Verification executed (actual results)

Working directory: `src/backend`, interpreter `.venv` (Python 3.14.7), test settings `config.settings.test` (in-memory SQLite locally because `TEST_DATABASE_URL` is not set).

| Check | Command | Actual result |
|---|---|---|
| Backend lint | `ruff check .` | `All checks passed!` (exit 0) |
| Backend tests | `python -m pytest -q` | `174 passed` (exit 0; ~36–43 s) |
| Coverage | `python -m pytest --cov=apps --cov-report=term -q` | `174 passed`, total app coverage `97%` (5959 statements, 160 missed) |
| Django check | `python manage.py check --settings=config.settings.test` | `System check identified no issues (0 silenced).` |
| Migration drift | `python manage.py makemigrations --check --dry-run --settings=config.settings.test` | `No changes detected` |
| Migration apply | `python manage.py migrate --settings=config.settings.test` | Fresh database applied `applications.0001_initial`, `placements.0001_initial`, `documents.0001_initial` and all dependencies cleanly |
| OpenAPI schema | `python manage.py spectacular --validate --settings=config.settings.test --file ...` | exit 0, no warnings, 0 errors |
| Frontend | unchanged in this milestone; CI `Frontend` job passed | — |

### CI verification on PostgreSQL 16 (GitHub Actions, PR #11)

Workflow run `52157165135` on head `b32e92e` (implementation, tests and docs commits): `Backend` **success** (PostgreSQL 16 service via `TEST_DATABASE_URL`, Ruff, Django check, OpenAPI validation, full pytest suite with coverage), `Frontend` **success**, `Docker` **success**. The later milestone-report commit is documentation-only and re-runs CI on the PR.

Test breakdown: **174 total = 124 previous + 50 new** tests:

| Area | Tests | Highlights |
|---|---|---|
| Ethiopian date conversion | 14 | Known Gregorian/Ethiopian pairs, 40-year roundtrip, leap Pagume, invalid dates/arguments, dual-date formatting |
| Application workflow | 19 | Model CHECK/partial-unique constraints on SQLite and PostgreSQL; submission with audit and notifications to student + active coordinators; invisible/inactive-position/company 404; deadline inclusive on `Africa/Addis_Ababa`; duplicate active and approved/placed guards; eligibility guard; slot capacity with reserved-slot updates via UIL PATCH; withdrawal rules; approval generates request-letter PDF and supersedes prior; approval guards (inactive account, retired position, inactive company, non-eligible, non-pending); reject with reason; release approved application and placement-exists block; request-letter regeneration for approved/placed; list/detail scoping across all five roles; filters/search/pagination |
| Acceptance upload, verification and endorsement | 7 | Upload role/scope/status guards, SHA-256/content-type/size response, private randomized storage, audit, coordinator notification; validation matrix (extension/MIME/magic/empty/size) and allowed PDF/PNG/JPEG formats; filename sanitizing and supersession; verify-acceptance workflow (role checks, missing-letter guard, date validation, `OFFICIAL` creation, audit/notification, redo/re-upload/new-application blocks); auto-cancel other `PENDING` applications with audit trail and slot effects; mandatory UIL endorsement flow (pending status, application stays `APPROVED`, inactive UIL excluded, endorse promotes/auto-cancels, repeat rejected); optional endorsement on an `OFFICIAL` placement |
| Placements | 5 | Model CHECKs (dates, report deadline, status) and unique application; list/detail scoping for all five roles, filters/search and invalid status; cancel `OFFICIAL` placement with reason, audit slot counts, notification, re-application; cancel `PENDING_ENDORSEMENT`; completed placement cannot be cancelled |
| Documents | 5 | Report-letter PDF structure/tokens/dual dates and XML-escaping; download permissions and headers for both document types, 404 for out-of-scope/missing files, no `/media/` exposure; randomized upload path and extension whitelist; owner/type CHECK constraints |

Key behaviours proven by tests:

- Database CHECK constraints reject invalid `Application.status`, `Placement` dates/deadline/status, unknown `Document` types and mismatched document owners; partial unique constraints block duplicate active applications per position and a second `APPROVED`/`PLACED` application per student while allowing re-application rows.
- Every workflow transition writes its audit entry and in-app notifications in the same transaction; rejected/denied attempts change nothing and create no notifications.
- Out-of-scope role/department/ownership requests return `403`/`404` consistently, including document downloads and unknown ids.
- Acceptance verification defaults to immediate official placement (C-04) and honours `REQUIRE_UIL_PLACEMENT_ENDORSEMENT=true` for the pending-endorsement path; auto-cancel and slot release are observable through `reserved_slots_for` and application/placement statuses.
- PDF and upload handling work with the real ReportLab library and file storage in tests (test `MEDIA_ROOT` is isolated in a temp directory).

## Environment limitations

- Local tests ran on SQLite because the local PostgreSQL password is unknown; the GitHub Actions `Backend` job runs the same suite against PostgreSQL 16 via `TEST_DATABASE_URL`, which verifies the PostgreSQL-specific CHECK constraints, partial unique indexes, `select_for_update(of=("self",))` locking and migrations.
- Docker CLI is not installed on this machine; the production image build is verified by the CI `Docker` job (passed).
- The React frontend is unchanged in this milestone (backend-only milestone); application/placement screens are scheduled for Milestone 8.
- The branch is pushed as PR #11; `main` is protected and requires at least one approving review from another group member before merge, so peer approval and merge are pending at the time of writing. The GitHub Project Board item for Issue #10 must be moved manually (the available token lacks `project` scope).

## Remaining issues / follow-ups

1. **Milestone 5 integration hooks:** advisor assignments (`AdvisorAssignment`) so advisors get scoped access to their assigned placements and documents (selectors currently return empty lists for advisors as documented); supervisor read-only log summary (C-03); logbook/attendance workflows using the placement statuses and audit/notification services added here.
2. **Document types reserved for later milestones:** `APPEAL_DOCUMENT` (needs the `change_request` FK in Milestone 7), `FINAL_REPORT` and `COMPLETION_CERTIFICATE` (Milestones 6–7); their CHECK constraints already exist, and `Document.file` storage is generic.
3. **Acceptance-letter review UX:** no preview endpoint exists yet; documents are downloaded through the protected download endpoint. An inline preview (safe content types only) can be added with the coordinator frontend in Milestone 8 if required.
4. **Race-condition hardening:** duplicate submission and approval races are guarded by row locks on position/application/student and database partial unique constraints; if a concurrent insert still surfaces as `IntegrityError` in production it can be mapped to a field-keyed `400`.
5. **Stakeholder confirmations:** A-21/A-26 deadline convention, A-25 pending-eligibility submission, A-27 request-letter wording/letterhead, A-28 accepted formats/size and late-upload policy, A-29 placement dates source, A-30 endorsement requirement (setting default), A-31 cancellation permissions.
6. **Notification delivery:** in-app only (A-19); no email/SMS delivery is attempted.

## Recommended next step

**Milestone 5 — Advisor Assignment, Logbooks, Attendance and Absence Monitoring:** implement `AdvisorAssignment` with reassignment history and advisor-scoped access to placements/documents, daily/weekly log entries and advisor feedback, attendance recording and absence classification, the unexcused-absence threshold flag on `Placement`, supervisor read-only log summaries for own-company interns, and the corresponding notifications/audit/tests.
