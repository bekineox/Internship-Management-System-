# Milestone 7 Report — Defenses, Final Grading, Completion Certificates and Company Change Requests

Date: 2026-12-29
Branch: `feat/defenses-grading` (Issue [#16](https://github.com/bekineox/Internship-Management-System-/issues/16); PR [#17](https://github.com/bekineox/Internship-Management-System-/pull/17))
Docs-first commit: `7abc0b7` (`docs/requirements/workflows.md` §§11–13, conflict-register assumptions A-42…A-45)
Implementation commit: `a822142` (`feat: add defenses, final grading, completion certificates and company change requests`); docs commit `da2bd12`

## What was implemented

### 1. Schema additions and migrations

| App | Model / change | Migration |
|---|---|---|
| `defenses` | New app with `Defense` (`placement`, `scheduled_at`, `venue`, status/outcome state constraints, partial unique one `SCHEDULED` defense per placement, history index) | `defenses.0001_initial` |
| `grading` | New app with `FinalGrade` (`placement` PK/FK, `PROVISIONAL`/`PROPOSED`/`FINALIZED`, letter/numeric/remarks fields, state/range CHECK constraints) | `grading.0001_initial` |
| `placements` | New `PlacementChangeRequest` (two-stage decisions, status/state CHECK constraints, partial unique one open request per placement) | `placements.0003_placementchangerequest` |
| `documents` | New `CompletionCertificate` model (unique number; `placement`/`document`/`issued_by` added in the following migration) | `documents.0002_completioncertificate` |
| `documents` | `Document.change_request` FK and `doc_appeal_owner` CHECK constraint; `CompletionCertificate.placement`/`document`/`issued_by` | `documents.0003_document_change_request_document_doc_appeal_owner_and_more` |

- **`defenses.Defense`** (FR-18, A-07, A-42): `placement` (FK → `Placement`, `PROTECT`), `scheduled_at` (stored UTC, rendered in `Africa/Addis_Ababa`), `venue` (`VARCHAR(200)`), `status` (`SCHEDULED` default / `COMPLETED` / `CANCELLED`), nullable `outcome` (`PASSED` / `FAILED`), `notes` (blank text), nullable `scheduled_by` (FK → `User`, `SET_NULL`), timestamps; ordering `-scheduled_at, -id`; index `defense_placement_date_idx` on `(placement, scheduled_at)`.
  - CHECK `defense_status_valid`: `status IN ('SCHEDULED','COMPLETED','CANCELLED')`.
  - CHECK `defense_outcome_valid`: `outcome IS NULL OR outcome IN ('PASSED','FAILED')`.
  - CHECK `defense_state_valid`: `SCHEDULED` ⇒ outcome NULL; `COMPLETED` ⇒ outcome non-null `PASSED`/`FAILED`; `CANCELLED` ⇒ outcome NULL.
  - Partial unique `uniq_scheduled_defense_per_placement` on `(placement)` WHERE `status = 'SCHEDULED'`.
- **`grading.FinalGrade`** (FR-19, C-07, A-03, A-08, A-43): `placement` (OneToOne PK/FK → `Placement`, `PROTECT`), `status` (`PROVISIONAL`/`PROPOSED`/`FINALIZED`), `letter_grade` (`VARCHAR(5)`), nullable `numeric_score` (`NUMERIC(5,2)`), `provisional_reason` (blank text), `remarks` (blank text), nullable `entered_by` (FK → `User`, `SET_NULL`), `entered_at`, nullable `finalized_by` (FK → `User`, `SET_NULL`), nullable `finalized_at`, `updated_at`; ordering `-updated_at, -placement`.
  - CHECK `final_grade_status_valid`: `status IN ('PROVISIONAL','PROPOSED','FINALIZED')`.
  - CHECK `final_grade_letter_nonempty`: `letter_grade > ''` (service trims and rejects blank/over-length input).
  - CHECK `final_grade_numeric_score_range`: `numeric_score IS NULL OR (numeric_score >= 0 AND numeric_score <= 100)`.
  - CHECK `final_grade_state_valid`: `PROVISIONAL` ⇒ non-empty `provisional_reason`, no finalizer; `PROPOSED` ⇒ no finalizer; `FINALIZED` ⇒ `finalized_by` and `finalized_at` non-null.
- **`placements.PlacementChangeRequest`** (A-13, A-45): `placement` (FK `PROTECT`), `requested_position` (FK `PROTECT`), `reason`, `status` (`PENDING`/`AWAITING_UIL`/`APPROVED`/`REJECTED`/`WITHDRAWN`), `coordinator_decision` (`PENDING`/`APPROVED`/`REJECTED`) with actor/timestamp/note, `uil_decision` (`PENDING`/`APPROVED`/`REJECTED`) with actor/timestamp/note, `created_at`/`updated_at`; ordering `-created_at, -id`.
  - CHECKs `change_request_status_valid`, `change_request_coord_decision_valid`, `change_request_uil_decision_valid`, and `change_request_state_valid` (status tied to decision actors/timestamps and two-stage approval progression).
  - Partial unique `uniq_open_change_request_per_placement` on `(placement)` WHERE `status IN ('PENDING','AWAITING_UIL')`.
  - There is no stored `resulting_placement` column; the replacement placement id is recorded in audit metadata and derivable from the new application/placement rows.
- **`documents.CompletionCertificate`** (FR-20, A-14, A-44): `placement` (OneToOne → `Placement`, `PROTECT`), `document` (FK → `Document`, `PROTECT`), `certificate_number` (`VARCHAR(50)`, UNIQUE), nullable `issued_by` (FK → `User`, `SET_NULL`), `issued_at`, timestamps; ordering `-issued_at, -id`.
- **`documents.Document` changes**: nullable `change_request` FK (PROTECT) to `PlacementChangeRequest`; CHECK `doc_appeal_owner` requires `APPEAL_DOCUMENT` rows to have `change_request_id` set with `application_id` and `placement_id` NULL; `CompletionCertificate` rows are linked to a generated `Document(COMPLETION_CERTIFICATE, placement, is_generated=True)`.
- Existing migrations were not edited; new migrations were generated with `manage.py makemigrations`, checked with `makemigrations --check --dry-run`, and applied cleanly on a fresh database.

### 2. Defense scheduling, outcome and cancellation (FR-18, A-07, A-42)

New app modules: `apps/defenses/{models,selectors,serializers,services,views,urls,admin}.py`. Transition table in `docs/requirements/workflows.md` §11.

| Method | Endpoint | Access / behaviour |
|---|---|---|
| POST | `/api/placements/<id>/defenses/` | Department Coordinator of the Student only (other roles `403`; other department/unknown placement `404`). Locks the placement; requires `OFFICIAL` status (`400` on `status`) and no existing `SCHEDULED` defense (`400` on `placement`, DB partial unique backs this). Requires `scheduled_at` and non-empty trimmed `venue` ≤ 200; optional `notes` ≤ 5000 (stored trimmed). Creates `SCHEDULED` defense with `outcome=NULL`, audits `defense.scheduled`, notifies owning Student and active associated Advisor (`DEFENSE`, title `Defense scheduled`). Returns `201`. |
| POST | `/api/defenses/<id>/complete/` | Department Coordinator of the Student only (other roles `403`; other department/unknown defense `404`). Locks placement then defense; requires `SCHEDULED` defense (`400` on `status`) and `OFFICIAL` placement (`400` on `status`). Requires `outcome` `PASSED`/`FAILED`; optional `notes` ≤ 5000 replaces stored notes when supplied. Sets `COMPLETED`, audits `defense.completed`, notifies Student and active Advisor (`DEFENSE`, title `Defense outcome recorded`). Returns `200`. Completed rows are immutable. |
| POST | `/api/defenses/<id>/cancel/` | Department Coordinator of the Student only (other roles `403`; other department/unknown defense `404`). Locks placement then defense; requires `SCHEDULED` status (`400` on `status`). Optional `reason` ≤ 2000 recorded in audit metadata (stored notes preserved). Sets status `CANCELLED`, `outcome=NULL`, audits `defense.cancelled`, notifies Student and active Advisor (`DEFENSE`, title `Defense cancelled`). A new attempt can then be scheduled; cancelled row remains history. Returns `200`. |
| GET | `/api/defenses/`, `/api/defenses/<id>/` | Read-scoped: UIL Admin all; Coordinator own department; Student own placements; Advisor placements with any assignment row (active or historical); Company Supervisor `403`; unauthenticated `403`. List filters `placement` and `status` (invalid status → `400`); out-of-scope/unknown detail `404`. No update/delete endpoints (`PUT`/`DELETE` → `405`). |

### 3. Provisional, proposed and finalized grades with placement completion and certificate (FR-19, FR-20, C-07, C-08, A-03, A-04, A-08, A-43, A-44)

New app modules: `apps/grading/{models,selectors,serializers,services,views,urls,admin}.py`. Transition table in `docs/requirements/workflows.md` §12.

| Method | Endpoint | Access / behaviour |
|---|---|---|
| POST | `/api/placements/<id>/final-grade/provisional/` | Department Coordinator of the Student or Advisor with an **active** assignment on the placement (other roles `403`; Coordinator other department/unknown `404`; Advisor with no assignment/unknown `404`; historical-only Advisor `403`). Locks placement; requires `OFFICIAL` placement (`400` on `status`), no existing `FINALIZED` grade (`400` on `status`), no `SUBMITTED` supervisor evaluation (`400` on `supervisor_evaluation`), and non-empty `provisional_reason` ≤ 2000. `letter_grade` trimmed non-empty ≤ 5; optional `numeric_score` 0–100 two decimals; optional `remarks` ≤ 2000. Forces `letter_grade='F'` when `placement.absence_failure_triggered` is true (otherwise rejects non-`F` with `400` on `letter_grade`). Creates/replaces `PROVISIONAL` grade clearing finalizer fields; audits `grade.provisional_entered`; notifies Student and (if actor is Coordinator) active Advisor, or (if actor is Advisor) all active department Coordinators (`GRADE`, title `Provisional grade recorded`). Never completes placement or issues a certificate. Returns `200`. |
| POST | `/api/placements/<id>/final-grade/propose/` | Advisor with an **active** assignment on the placement only (non-advisor/historical-only `403`; no assignment/unknown placement `404`). Locks placement; requires `OFFICIAL` (`400` on `status`), no `FINALIZED` grade (`400` on `status`), a `SUBMITTED` supervisor evaluation (`400` on `supervisor_evaluation`), and a `FinalReport` row (`400` on `final_report`). Same grade field validation and absence rule. Creates/replaces `PROPOSED` grade, clears provisional reason and finalizer fields; audits `grade.proposed` with previous values; notifies all active Coordinators of the Student's department (`GRADE`, title `Final grade proposed`). Returns `200`. |
| POST | `/api/placements/<id>/final-grade/finalize/` | Department Coordinator of the Student only (other roles `403`; other department/unknown placement `404`). Locks placement then grade; requires `OFFICIAL` placement (`400` on `status`); grade exists and is `PROPOSED` (missing → `400` on `grade`; `PROVISIONAL`/`FINALIZED` → `400` on `status`). Re-checks in the same transaction: `SUBMITTED` supervisor evaluation; `FinalReport` exists; late report `late_acknowledged_at` is non-null when `is_late`; latest `COMPLETED` defense by `-scheduled_at, -id` exists and has outcome `PASSED`; when `absence_failure_triggered` is true, `letter_grade` must already be `F` (otherwise `400` on `letter_grade`, requiring a new proposal). Sets `FinalGrade.status=FINALIZED` with finalizer/timestamp, clears `provisional_reason`; sets `Placement.status=COMPLETED` + `completed_at`; issues the certificate and generated PDF in the same transaction, writes audit rows `document.generated`, `certificate.issued`, `grade.finalized`, `placement.completed`, and notifies Student (`GRADE` title `Final grade finalized`; `CERTIFICATE` title `Completion certificate issued`) and active Advisor (`GRADE` title `Final grade finalized`). Returns `200`. Finalized grades and certificates are immutable in Milestone 7 (no revision endpoint). |
| GET | `/api/final-grades/`, `/api/final-grades/<placement_id>/` | Read-scoped: UIL Admin all; Coordinator own department; Student own; Advisor placements with any assignment row; Company Supervisor `403`; unauthenticated `403`. List filters `placement`/`status` (invalid status → `400`); out-of-scope/unknown detail `404`. Responses include placement/student/position summaries, actor names and embedded `completion_certificate` metadata (number, issued date, issuing actor, `Document` metadata/download URL) when issued. |

Certificate behaviour (A-14, A-44):

- `issue_completion_certificate` runs inside the finalization transaction; it allocates the next unique `AMU-IMS-CERT-<issue-year>-<6-digit sequence>` using the issue year in `Africa/Addis_Ababa`, renders the PDF with ReportLab, stores it privately with SHA-256 and creates the `Document(COMPLETION_CERTIFICATE, placement, is_generated=True)` plus `CompletionCertificate` row. A unique-constraint race retries the allocation inside a nested savepoint and cleans up the stored file on collision.
- `build_completion_certificate_pdf` uses the neutral AMU FCSE text header and an explicit placeholder-template banner; includes certificate number, dual Gregorian/Ethiopian issue date, student name/number, program/department, internship title, host company, dual-date internship period, final grade (letter + optional numeric score), placement reference, and placeholder Department Coordinator and Registrar signature lines; markup is escaped.
- Generated certificate PDFs are downloadable through the existing scoped `GET /api/documents/<id>/download/` endpoint.

### 4. Company change requests (A-13, A-45)

Extended `apps/placements/{models,selectors,serializers,services,views,urls,admin}.py` and `apps/documents/{models,selectors,serializers,services,admin}.py`. Transition table in `docs/requirements/workflows.md` §13.

| Method | Endpoint | Access / behaviour |
|---|---|---|
| POST | `/api/placements/<id>/change-requests/` | Owning Student only (non-student `403`; other student/unknown placement `404`). Multipart `requested_position`, `reason` (trimmed non-empty ≤ 2000), `file` (shared PDF/JPG/JPEG/PNG validator: extension, MIME, magic bytes, non-empty, `<= MAX_UPLOAD_SIZE_MB`). Locks placement; requires `OFFICIAL` (`400` on `status`) and no open request (`PENDING`/`AWAITING_UIL`; `400` on `placement`; concurrent duplicate-open `IntegrityError` mapped to field-keyed `400`). Target position must exist, be `ACTIVE`, belong to an active company, be at a different company than the current placement, have `reserved_slots_for(target) < slots`, and the student must have no active (`PENDING`/`APPROVED`) application for it (`400` on `requested_position`). Creates `PENDING` request, stores private `Document(APPEAL_DOCUMENT, change_request, uploaded_by)` with SHA-256, audits `placement.change_requested`, notifies active Coordinators of the Student's department (`PLACEMENT`, title `Placement change request submitted`). Returns `201`. |
| POST | `/api/change-requests/<id>/coordinator-decision/` | Department Coordinator of the Student only (other roles `403`; other department/unknown request `404`). Locks request; requires `PENDING` (`400` on `status`). `decision` required `APPROVED`/`REJECTED`; `note` optional for approval, required non-empty for rejection, max 2000. Approval → `AWAITING_UIL` + request audit `placement.change_request_coordinator_approved`, notifies Student and active UIL Admins; rejection → `REJECTED` + audit `..._coordinator_rejected`, notifies Student. Original placement/application unchanged in either case. Returns `200`. |
| POST | `/api/change-requests/<id>/uil-decision/` (reject) | Active UIL Admin (non-UIL `403`; unknown request `404`). Locks placement then request; requires `AWAITING_UIL` (`400` on `status`); `decision=REJECTED` requires non-empty `note` ≤ 2000. Sets UIL decision fields and request `REJECTED`; original placement remains in force; audits `placement.change_request_uil_rejected`; notifies Student and active department Coordinators (`PLACEMENT`). Returns `200`. |
| POST | `/api/change-requests/<id>/uil-decision/` (approve) | Same actor/status/note guards. Revalidates while locking placement → old application → target position: old placement `OFFICIAL`, old application `PLACED`, target position exists/`ACTIVE`/active company/different company/free slot/no active student application; failures roll back with field-keyed `400` and change nothing. On success: closes active `AdvisorAssignment` rows on the old placement; sets request `APPROVED` with UIL fields; cancels old placement (`cancelled_at`, reason referencing request) and old application (`CANCELLED`, reviewer/timestamp/note); creates new `PLACED` application and new `OFFICIAL` placement for the target position with the same `start_date`/`end_date`/`report_deadline`, `verified_by`/`verified_at` = approving UIL Admin, `absence_failure_triggered=False`; carries over the same advisor only when the old active advisor's user is active and belongs to the Student's department (new active assignment with reason); audits `placement.change_request_uil_approved`, `placement.cancelled`, `placement.created`, and `placement.advisor_assigned` when carried over; notifies Student (`PLACEMENT`, title `Company change request approved`), active department Coordinators (`PLACEMENT`, title `Company change completed`), and carried-over Advisor (`PLACEMENT`, title `Internship advisee company changed`). Old logbooks, attendance, evaluations, reports, documents and advisor history stay attached to the cancelled placement and are never copied or deleted. Returns `200`. |
| POST | `/api/change-requests/<id>/withdraw/` | Owning Student only (non-student `403`; other student/unknown request `404`). Locks request; requires `PENDING` or `AWAITING_UIL` (`400` on `status`). Sets `WITHDRAWN` (decision fields unchanged), audits `placement.change_request_withdrawn`, notifies active department Coordinators and (when it was `AWAITING_UIL`) active UIL Admins (`PLACEMENT`, title `Placement change request withdrawn`). Returns `200`. |
| GET | `/api/change-requests/`, `/api/change-requests/<id>/` | Read-scoped: UIL Admin all; Coordinator own department; Student own; Advisor placements with any assignment row; Company Supervisor `403`; unauthenticated `403`. List filters `placement`/`status` (invalid status → `400`); out-of-scope/unknown detail `404`. Responses embed placement/student/current-position/requested-position summaries, decision actors/notes and `appeal_document` metadata/download URL. Appeal documents are readable only through the same role scoping (Student own, Coordinator department, Advisor assigned placement, UIL Admin all; Supervisors `403`). |

### 5. Audit, notifications and scoping

- Audit actions added/changed: `defense.scheduled`, `defense.completed`, `defense.cancelled`, `grade.provisional_entered`, `grade.proposed`, `document.generated`, `certificate.issued`, `grade.finalized`, `placement.completed`, `placement.change_requested`, `placement.change_request_coordinator_approved`, `placement.change_request_coordinator_rejected`, `placement.change_request_uil_rejected`, `placement.change_request_uil_approved`, `placement.change_request_withdrawn`, `placement.cancelled`/`placement.created`/`placement.advisor_assigned` for the UIL-approved replacement placement. All writes occur inside the same transaction as the state change; rejected/denied/no-op requests produce no audit rows.
- In-app notifications use categories `DEFENSE`, `GRADE`, `CERTIFICATE`, `PLACEMENT`; inactive accounts and other departments are excluded; all M7 notifications are in-app only.
- Every selector raises `403` for forbidden roles, filters lists by scope, and returns `404` for unknown/out-of-scope ids; role/scope checks run before state validation so existence is not leaked.
- OpenAPI schema annotations cover all new endpoints; enum overrides added for defense status/outcome, final-grade status and change-request status/decision; `spectacular --validate` passes with no warnings/errors.

## Files created or changed

- New app: `src/backend/apps/defenses/` (`__init__`, `apps`, `models`, `selectors`, `serializers`, `services`, `views`, `urls`, `admin`, `migrations/0001_initial.py`, `tests/{__init__,test_defenses}.py`).
- New app: `src/backend/apps/grading/` (`__init__`, `apps`, `models`, `selectors`, `serializers`, `services`, `views`, `urls`, `admin`, `migrations/0001_initial.py`, `tests/{__init__,test_grading}.py`).
- Extended: `src/backend/apps/placements/{models,selectors,serializers,services,views,urls,admin}.py`, new migration `placements.0003_placementchangerequest`; change-request tests `apps/placements/tests/{change_request_helpers,test_change_requests_submit,test_change_requests_decisions,test_change_requests_withdraw,test_change_requests_approval,test_change_requests_carryover,test_change_requests_revalidation,test_change_requests_visibility}.py`.
- Extended: `src/backend/apps/documents/{models,selectors,serializers,services,pdf,admin}.py`, new migrations `documents.0002_completioncertificate` and `documents.0003_document_change_request_document_doc_appeal_owner_and_more.py`.
- Config: `src/backend/config/settings/base.py` (`LOCAL_APPS` registers `apps.defenses` and `apps.grading`; OpenAPI enum overrides), `src/backend/config/urls.py` (includes `defense_urlpatterns` and `grading_urlpatterns` at `/api/`).
- Docs: `docs/requirements/workflows.md`, `docs/requirements/conflict-register.md` (docs-first commit `7abc0b7`, later clarification of target-position active-application guard), `docs/database/data-dictionary.md`, `docs/database/erd.md`, `docs/architecture.md`, `docs/roadmap.md`, `docs/milestone-7-report.md`.
- No frontend source changes; React screens for M5–M7 APIs remain scheduled for Milestone 8.

## Assumptions recorded before implementation

Committed in `docs/requirements/workflows.md` §§11–13 and `docs/requirements/conflict-register.md` before code was written (commit `7abc0b7`):

- **A-42 — defenses:** one `SCHEDULED` defense per placement (partial unique), history immutable and never deleted; Coordinator schedules only for `OFFICIAL` placements (any `scheduled_at`, non-empty venue ≤ 200, notes ≤ 5000), records a required `PASSED`/`FAILED` outcome on a scheduled defense (optional notes replace stored notes), cancels scheduled defense with optional reason recorded in audit; Student + active Advisor notifications; read scope UIL all / Coordinator dept / Student own / Advisor any assignment row; Supervisors `403`; out-of-scope `404`.
- **A-43 — grading:** `FinalGrade` 1:1 placement; trimmed non-empty letter ≤ 5; optional numeric 0–100 two decimals; `provisional_reason` non-empty only for `PROVISIONAL`; absence-failure forces `F` on writes and finalization requires the proposed letter already be `F`; provisional by Coordinator or active Advisor only while no `SUBMITTED` supervisor evaluation; Advisor proposes only with `OFFICIAL` placement, `SUBMITTED` evaluation and existing final report; Coordinator finalizes only from `PROPOSED`, re-checking all prerequisites plus latest completed defense `PASSED` and report late acknowledgement; finalized grades immutable; read scope includes Advisor any assignment row; Supervisors `403`.
- **A-44 — certificate:** automatic one-time `CompletionCertificate` per placement created inside finalization with unique `AMU-IMS-CERT-<issue-year>-<6-digit sequence>` number and private generated ReportLab PDF; placeholder banner, dual Gregorian/Ethiopian dates, student/program/company/position/period/grade details, placeholder Coordinator + Registrar signature lines; metadata embedded in grade responses; downloadable via scoped document endpoint; no separate regenerate endpoint in M7.
- **A-45 — change requests:** owning Student submits multipart request with reason and validated PDF/JPG/PNG appeal document for an `OFFICIAL` placement against a different active company position with free slot and no active student application; one open request per placement; Coordinator decides (`APPROVED → AWAITING_UIL`, `REJECTED` with required note); active UIL Admin rejects (keeping original) or approves transactionally (close active assignments, cancel old placement/application, create new `PLACED` application + `OFFICIAL` placement with same dates/deadline and UIL Admin as verifier, carry over same advisor only if active and same department, preserve old records); Student withdrawal for open requests; appeal document and request read-scoped with Supervisors `403`.

## Requirements addressed

- **FR-18 (defense scheduling and outcome):** Coordinator schedules defense date/time and venue, invites/notifies Student and active Advisor, records `PASSED`/`FAILED` outcome or cancels for rescheduling, with preserved attempt history and scoped visibility.
- **FR-19 (final grade):** provisional grade when supervisor evaluation is missing (with reason), Advisor-proposed final grade, Coordinator finalization requiring submitted supervisor evaluation, final report (late acknowledged when late), latest passing defense and absence rule; placement completion and scoped grade reads.
- **FR-20 / FR-18 / A-14 (certificate):** automatic one-time completion certificate PDF issued atomically with finalization, numbered with an implementation reference (not official AMU numbering), containing required student/internship/company/dates/final-grade details and dual calendar dates, with placeholder template/signature handling and protected download.
- **A-13 / A-45 (company change request):** written student appeal document upload, department Coordinator approval, UIL final approval/rejection with transactional placement replacement and history preservation, advisor carry-over rules, withdrawal, audits and notifications.
- **RBAC / FR-02:** backend role and object scoping on every endpoint; forbidden roles `403`; out-of-scope/unknown ids `404`; Supervisors blocked from defense, grading, certificate and change-request endpoints.
- **NFR-02 / NFR-06 / NFR-08:** transactional writes with row locks, no deletion of history or generated/uploaded files, append-only audit trail, private storage with SHA-256 and scoped download, in-app notifications.

## Verification executed (actual results)

Working directory: `src/backend`, interpreter `.venv` (Python 3.14.7), test settings `config.settings.test` (in-memory SQLite locally because `TEST_DATABASE_URL` is not set).

| Check | Command | Actual result |
|---|---|---|
| Backend lint | `ruff check .` | `All checks passed!` (exit 0) |
| Backend tests | `python -m pytest -q` | `245 passed` (exit 0; ~104 s) |
| Coverage | `python -m pytest --cov=apps --cov-report=term-missing -q` | `245 passed`; total app coverage `98%` (13120 statements, 300 missed) |
| Django check | `python manage.py check --settings=config.settings.test` | `System check identified no issues (0 silenced).` |
| Migration drift | `python manage.py makemigrations --check --dry-run --settings=config.settings.test` | `No changes detected` |
| Migration apply | `python manage.py migrate --settings=config.settings.test --noinput` | Fresh in-memory database applied all migrations cleanly, including `defenses.0001_initial`, `placements.0003_placementchangerequest`, `documents.0002_completioncertificate`, `documents.0003_document_change_request_document_doc_appeal_owner_and_more` and `grading.0001_initial` |
| OpenAPI schema | `python manage.py spectacular --validate --settings=config.settings.test --file ...` | exit 0, no warnings/errors; all 16 new path templates present |
| Frontend | unchanged in this milestone; CI `Frontend` job must pass | pending CI run |

### CI verification on PostgreSQL 16 (GitHub Actions)

Workflow run [`52399528823`](https://github.com/bekineox/Internship-Management-System-/actions/runs/52399528823) on `da2bd12` (PR [#17](https://github.com/bekineox/Internship-Management-System-/pull/17)) completed with conclusion **success**:

| Job | Result | URL |
|---|---|---|
| Backend (PostgreSQL 16 + Ruff + Django check + OpenAPI validation + pytest coverage) | success | [job 162084149456](https://github.com/bekineox/Internship-Management-System-/actions/runs/52399528823/job/162084149456) |
| Frontend (lint, tests, build; unchanged) | success | [job 162084149145](https://github.com/bekineox/Internship-Management-System-/actions/runs/52399528823/job/162084149145) |
| Docker (production image build, no push) | success | [job 162084955208](https://github.com/bekineox/Internship-Management-System-/actions/runs/52399528823/job/162084955208) |

The workflow runs the same backend suite against PostgreSQL 16 via `TEST_DATABASE_URL` along with Ruff, Django check, OpenAPI validation, plus the unchanged Frontend and Docker jobs. A docs-only commit recording these results follows on the PR branch and is verified by the same CI workflow.

Test breakdown: **245 total = 215 previous + 30 new** tests:

| Area | Tests | Highlights |
|---|---|---|
| Defenses (`apps/defenses/tests/test_defenses.py`) | 6 | Model CHECK/partial-unique constraints; scheduling permissions/scope/validation, local-time rendering, audit + Student/active Advisor notifications, inactive advisor not notified; completion outcome required, notes replacement, failed outcome blocks later finalization, completed/cancelled immutability, cancellation reason audit, reschedule after cancel, `OFFICIAL`/department/role guards; scoped list/detail, filters, invalid status, historical advisor read access, Supervisor `403`, PUT/DELETE `405` |
| Grading and certificate (`apps/grading/tests/test_grading.py`) | 12 | Provisional grade by Coordinator/active Advisor, guards (no `SUBMITTED` evaluation, `FINALIZED` blocked, reason required, field validation), notifications and audit; proposal requires active assignment, `OFFICIAL`, submitted evaluation and final report; absence-failure forces `F` on provisional/proposal and requires new proposal on finalization; finalization completes placement, issues unique certificate number + private PDF + audits + notifications, embedded metadata and scoped download; finalize permission/status/prerequisite guards (supervisor evaluation, report, late acknowledgement, latest completed defense `PASSED`, placement `OFFICIAL`); role-scoped grade list/detail, filters, historical advisor access, Supervisor `403`; model constraints; certificate number local issue-year sequence and PDF escaping/content checks |
| Company change requests (`apps/placements/tests/test_change_requests_*.py`) | 12 | Submission creates request + private `APPEAL_DOCUMENT` with SHA-256, audit, coordinator notifications; role/ownership/target guards (inactive/retired position, inactive company, same company, full slot, active student application, open request duplicate), reason and file validation (PDF/JPG/PNG allowed, extension/MIME/magic/size rejection); coordinator decision permissions/validation/effects/notifications; UIL rejection keeps original placement and notifies; UIL approval executes transactional old-placement cancellation + new application/placement, preserves old records, audit and notifications; advisor carry-over and inactive/other-department non-carry-over; UIL approval revalidation and rollback on failure; withdrawal from `PENDING`/`AWAITING_UIL` with document preserved/audit/notifications and closed-request rejection; scoped list/detail/filters, Supervisor `403`, model state/status CHECKs and DB `doc_appeal_owner` constraint |

Key behaviours proven by tests:

- Database CHECK and unique constraints reject invalid defense states, duplicate scheduled defenses, invalid final-grade values/states, invalid change-request decisions/states, duplicate open requests and misplaced appeal documents; service validation enforces grade bounds, target-position rules and file validation.
- Every workflow write writes its audit entry and in-app notifications in the same transaction; rejected, denied or no-op attempts change nothing and create no notifications or audit rows.
- Finalization is atomic: grade, placement completion, certificate row, generated private PDF and audit rows either all persist or none do; certificate numbers are unique and sequential within the local issue year.
- UIL change-request approval is atomic and preserves history: old placement/application become `CANCELLED`, old logbooks/attendance/evaluations/reports/documents/assignment history remain attached to the old placement, and the replacement placement carries the same dates/deadline with a new `PLACED` application.
- Out-of-scope role/department/ownership requests return the documented `403`/`404` consistently, and Supervisors cannot access defense, grade, certificate or change-request endpoints or appeal documents.

## Environment limitations

- Local tests ran on SQLite because the local PostgreSQL password is unknown; the GitHub Actions `Backend` job runs the same suite against PostgreSQL 16 via `TEST_DATABASE_URL`, which verifies PostgreSQL-specific CHECK constraints, unique indexes, `select_for_update(of=("self",))` locking, nested savepoints and migrations.
- Docker CLI is not installed on this machine; the production image build is verified by the CI `Docker` job.
- The React frontend is unchanged in this milestone (backend-only milestone); defense, grading, certificate and change-request screens are scheduled for Milestone 8.
- The branch is pushed as a PR; `main` is protected and requires at least one approving review from another group member before merge, so peer approval and merge are pending at the time of writing. The GitHub Project Board item for Issue #16 must be moved manually (the available token lacks `project` scope).

## Remaining issues / follow-ups

1. **Frontend screens (Milestone 8):** defense scheduling/outcome views, grading entry/proposal/finalization views, certificate download surfaces, company change-request submission/decision views, and notification links for `DEFENSE`/`GRADE`/`CERTIFICATE`/`PLACEMENT` categories.
2. **Stakeholder confirmations:** A-42 defense venue/committee/future-date rules and invitees; A-43 official letter-grade scale, numeric conversion/weighting, Coordinator edit of proposed grades and revision workflow; A-44 official certificate title/numbering/template/signatories and re-issuance; A-45 appeal document signature verification, target eligibility, date/deadline carry-over, advisor carry-over and approval authorities.
3. **Post-M7 policy gaps:** finalized grades/certificates are immutable in Milestone 7; any revision/re-issuance workflow requires a documented policy in a later milestone. Change-request approval uses the UIL Admin as verifier and leaves the new placement unassigned when no eligible advisor carries over, pending Coordinator assignment.
4. **Notification delivery:** in-app only (A-19); no email/SMS delivery is attempted.
5. **Coverage gaps:** remaining uncovered lines in M7 modules are predominantly defensive guard branches (e.g., missing coordinator/advisor profiles, defensive validation checks) and admin permission methods; all workflow paths and RBAC branches are exercised by tests.

## Recommended next step

**Milestone 8 — Frontend Integration, Reporting and Dashboards:** build React screens for Milestones 5–7 (advisor assignment, logbooks/attendance, evaluations, final reports/acknowledgement, defenses, grading/certificate download, company change requests) and dashboard/reporting views against the existing APIs.
