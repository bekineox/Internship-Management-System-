# Milestone 6 Report — Supervisor Evaluations, Final Reports, Late Acknowledgement and Missing-Evaluation Alerts

Date: 2026-12-28
Branch: `feat/evaluations-reports` (Issue [#14](https://github.com/bekineox/Internship-Management-System-/issues/14), PR [#15](https://github.com/bekineox/Internship-Management-System-/pull/15))
Docs-first commit: `0d920f6` (`docs/requirements/workflows.md` §8–§10, conflict-register assumptions A-37…A-41)
Implementation commits: `5006901` (evaluations, reports, commands and tests), `76fc96d` (case-insensitive placeholder seed matching)

## What was implemented

### 1. Schema additions and migrations

| App | Model / change | Migration |
|---|---|---|
| `evaluations` | New `EvaluationCriterion` master-data model with positive `max_score` and non-negative `display_order` CHECK constraints | `evaluations.0002_evaluationcriterion_supervisorevaluation_and_more` |
| `evaluations` | New `SupervisorEvaluation` model (one per placement, `DRAFT`/`SUBMITTED` status and state consistency CHECKs, supervisor/status index) | `evaluations.0002_evaluationcriterion_supervisorevaluation_and_more` |
| `evaluations` | New `EvaluationScore` model (unique evaluation+criterion, non-negative score CHECK, ordered by criterion display order) | `evaluations.0002_evaluationcriterion_supervisorevaluation_and_more` |
| `reports` | New app with `FinalReport` model (one per placement, current document FK, `submitted_at`, `is_late`, late acknowledgement fields, acknowledgement-queue index) | `reports.0001_initial` |

- **`evaluations.EvaluationCriterion`** (FR-16, A-02, A-37): `code` (`VARCHAR(50)`, UNIQUE at database level with case-insensitive service uniqueness check), `name` (`VARCHAR(150)`), `description` (blank text), `max_score` (`NUMERIC(5,2)`), `display_order` (`SMALLINT`, default 0), `is_active` (default `True`), `created_at`/`updated_at`; ordering `display_order, id`; CHECKs `criterion_max_score_positive` (`max_score > 0`) and `criterion_display_order_nonnegative` (`display_order >= 0`).
- **`evaluations.SupervisorEvaluation`** (FR-16, A-38): `placement` (OneToOne → `Placement`, `PROTECT`), `supervisor` (FK → `accounts.Supervisor`, `PROTECT`), `status` (`DRAFT` default / `SUBMITTED`), nullable `evaluation_date`, `comments` (blank text), nullable `submitted_at`, `created_at`/`updated_at`; ordering `-created_at, -id`; index `supeval_supervisor_status_idx` on `(supervisor, status)`.
  - CHECK `supervisor_evaluation_status_valid`: `status IN ('DRAFT','SUBMITTED')`.
  - CHECK `supervisor_evaluation_state_valid`: `(status = 'DRAFT' AND submitted_at IS NULL) OR (status = 'SUBMITTED' AND submitted_at IS NOT NULL AND evaluation_date IS NOT NULL)`.
- **`evaluations.EvaluationScore`** (A-38): `evaluation` (FK → `SupervisorEvaluation`, `PROTECT`), `criterion` (FK → `EvaluationCriterion`, `PROTECT`), `score` (`NUMERIC(5,2)`); unique `uniq_evaluation_criterion_score` on `(evaluation, criterion)`; CHECK `evaluation_score_nonnegative` (`score >= 0`); ordering `criterion__display_order, criterion_id, id`. Upper bound `score <= criterion.max_score` and active-criterion checks are enforced in the service against current criteria.
- **`reports.FinalReport`** (FR-17, C-08, A-06, A-39, A-40): `placement` (OneToOne → `Placement`, `PROTECT`), `document` (FK → `documents.Document`, `PROTECT`), `submitted_at`, `is_late` (default `False`), nullable `late_acknowledged_by` (FK → `User`, `SET_NULL`), nullable `late_acknowledged_at`, `created_at`/`updated_at`; ordering `-submitted_at, -id`; index `finalreport_late_ack_idx` on `(is_late, late_acknowledged_at)`.
  - Uses the existing `Document` model, which already allows `FINAL_REPORT` / `COMPLETION_CERTIFICATE` and enforces `doc_placement_owner` (a `FINAL_REPORT` document must reference a placement).
  - Previous report PDFs remain in `documents_document` with `superseded_at`/`superseded_by` set; nothing is overwritten or deleted.
- Existing migrations were not edited; new migrations were generated with `manage.py makemigrations`, checked with `makemigrations --check --dry-run`, and applied cleanly on a fresh database.

### 2. Evaluation criteria master data (FR-16, A-02, A-37)

New models/services/selectors/serializers/views in `apps/evaluations`. Transition table in `docs/requirements/workflows.md` §8.

| Method | Endpoint | Access / behaviour |
|---|---|---|
| GET | `/api/evaluation-criteria/` | Readable by UIL Admin, Coordinator, Advisor and Supervisor; Students and unauthenticated `403`. Filters `is_active`, `search` (code/name/description); invalid `is_active` returns field-keyed `400`. Ordered `display_order, id`; paginated. |
| POST | `/api/evaluation-criteria/` | UIL Admin only (other roles/unauthenticated `403`). Requires trimmed non-empty `code` (case-insensitively unique) and `name`, `max_score > 0` (two decimals), optional `description`, `display_order >= 0` (default 0), `is_active` (default `true`). Audits `evaluation.criterion_created`. Returns `201`. |
| GET | `/api/evaluation-criteria/<id>/` | Same read roles as list; Students `403`; unknown id `404`. |
| PATCH | `/api/evaluation-criteria/<id>/` | UIL Admin only; partial update; case-insensitive `code` uniqueness excluding self; lowering `max_score` below an existing recorded score is rejected (`400` on `max_score`); no-op changes produce no audit; real changes audit `evaluation.criterion_updated` with field changes. No DELETE, PUT or model deletion (`405`); deactivate via `is_active`. |
| — | `python manage.py seed_demo_criteria` | Optional idempotent command that creates five explicitly `[PLACEHOLDER]` criteria when no case-insensitive matching code exists; never overwrites existing rows; audits `evaluation.criterion_seeded` (`actor_role="SYSTEM"`) only for newly created rows; prints created/existing counts. |

### 3. Supervisor evaluation workflow (FR-16, A-38)

| Method | Endpoint | Access / behaviour |
|---|---|---|
| GET | `/api/supervisor-evaluations/` | Supervisors see their own forms (`DRAFT` and `SUBMITTED`, including other-company checks not applicable to own forms). Students see their own submitted forms; Advisors see submitted forms for placements with any assignment row (active or historical); Coordinators see submitted forms in their department; UIL Admin sees all submitted forms. Drafts are never visible to non-owners. Filters `placement`, `status` (`DRAFT`/`SUBMITTED`; invalid `400`), `date_from`, `date_to` (invalid `400`); paginated, newest first; responses embed score rows. |
| POST | `/api/supervisor-evaluations/` | Active Supervisor only (other roles/unauthenticated `403`); placement must belong to the supervisor's company and exist (`404` otherwise); placement must be `OFFICIAL` or `COMPLETED` (`400` on `placement`); one form per placement (`400` on duplicate). Optional `evaluation_date` (within `[start_date, end_date]` and `<= today` in `Africa/Addis_Ababa`), `comments`, and partial `scores` (each active criterion once, `0 <= score <= max_score`). Creates `DRAFT`; audits `evaluation.supervisor_draft_created`; no notification. Returns `201`. |
| GET | `/api/supervisor-evaluations/<id>/` | Same scoping as list; out-of-scope/unknown `404`; draft owner-only; submitted readable by owning supervisor, owning student, advisors with any assignment row, department coordinator and UIL Admin. |
| PATCH | `/api/supervisor-evaluations/<id>/` | Owning Supervisor only (`403` non-supervisor; other supervisors `404`) while `DRAFT`; partial `evaluation_date`, `comments`, `scores` (when supplied, replaces the entire score set; validated against active criteria). No-op returns `200` without audit; real changes audit `evaluation.supervisor_draft_updated` with changed fields and score count. Submitted forms are locked (`400` on `status`). No PUT/DELETE (`405`). |
| POST | `/api/supervisor-evaluations/<id>/submit/` | Owning Supervisor only; `DRAFT` required (`400` if already submitted). Requires non-null valid `evaluation_date`, at least one active criterion, a score for every active criterion, no inactive-criterion scores, and re-validates each score range. Sets `status=SUBMITTED` and `submitted_at=now` once; audits `evaluation.supervisor_submitted` with scores, totals and notified ids; notifies active assigned Advisor (if any) and every active Coordinator of the student's department with category `EVALUATION`, title `Supervisor evaluation submitted`. Locked afterwards. |
| PUT/PATCH/DELETE | `/api/supervisor-evaluations/<id>/` | PUT/DELETE not allowed (`405`); PATCH allowed only for owning supervisor draft as above. |

### 4. Final report deadline, upload, lateness and acknowledgement (FR-17, C-08, A-06, A-39, A-40)

New app modules: `apps/reports/{models,selectors,serializers,services,views,urls,admin}.py`. Transition table in `docs/requirements/workflows.md` §9.

| Method | Endpoint | Access / behaviour |
|---|---|---|
| PATCH | `/api/placements/<id>/report-deadline/` | Own-department Coordinator only (other roles/unauthenticated `403`; other department or unknown placement `404`; non-PATCH `405`). Placement must be `OFFICIAL` (`400` on `status`); `report_deadline` required date on or after `placement.start_date`; rejected (`400` on `report_deadline`) once a `FinalReport` exists; setting the same date is a no-op. Real changes lock the placement, set `report_deadline`, audit `placement.report_deadline_set` (previous/new date) and notify the owning Student (`REPORT`, title `Final report deadline set` or `Final report deadline updated`). Returns the updated placement. |
| POST | `/api/placements/<id>/final-report/` | Owning Student only (other roles/unauthenticated `403`; other student's/unknown placement `404`). Placement must be `OFFICIAL` and have `report_deadline` set (`400` otherwise). Multipart `file` validated by the shared upload validator as PDF only (`.pdf`, `application/pdf`, `%PDF-` magic, non-empty, `<= MAX_UPLOAD_SIZE_MB` default 5 MB; JPG/PNG rejected). Stores a private `Document(FINAL_REPORT, placement, uploaded_by, is_late)` with randomized path and SHA-256. Lateness is `local_date(submitted_at in Africa/Addis_Ababa) > placement.report_deadline` (deadline day is on time). Creates/updates the placement's single `FinalReport` with the new document, `submitted_at=now`, `is_late`; supersedes previous `FINAL_REPORT` documents; resubmission resets `late_acknowledged_by`/`late_acknowledged_at` and recomputes `is_late`. Audits `report.submitted` with document metadata, deadline, local submission date, supersession/resubmission metadata; notifies active assigned Advisor and active department Coordinators (`REPORT`, title `Final report submitted` or `Late final report submitted`). Returns `201` with embedded current document metadata/download URL. |
| GET | `/api/final-reports/`, `/api/final-reports/<id>/` | Scoped: Student own, Advisor placements with any assignment row, Coordinator own department, UIL Admin all; Supervisor `403`; out-of-scope/unknown `404`; unauthenticated `403`. Filters `placement`, `is_late`, `acknowledged` (invalid values field-keyed `400`); paginated. Responses include `document` metadata and `download_url`, `submitted_local_date`, late acknowledgement details. No PATCH/PUT/DELETE (`405`). Superseded PDFs remain downloadable via `GET /api/documents/<id>/download/` under existing scoping. |
| POST | `/api/final-reports/<id>/acknowledge-late/` | Own-department Coordinator only (other roles/unauthenticated `403`; other department/unknown report `404`). Optional `note` (max 2000 chars, trimmed). Report must have `is_late=True` and no prior acknowledgement (`400` on `is_late` or `late_acknowledged_at`). Locks the placement then the report, sets `late_acknowledged_by`/`late_acknowledged_at` once, audits `report.late_acknowledged` with note and document/placement metadata, notifies the owning Student (`REPORT`, title `Late final report acknowledged`). No un-acknowledge action; replacement reports reset acknowledgement. |

### 5. Missing supervisor evaluation alerts (A-05, A-41)

`python manage.py check_missing_supervisor_evaluations`:

- Computes `today = localdate()` in `Africa/Addis_Ababa` and `grace = max(0, SUPERVISOR_EVALUATION_GRACE_DAYS)` (default `0` from environment).
- Eligible placements: status `OFFICIAL` or `COMPLETED`, `end_date + grace < today` (i.e. `end_date < today - grace`), and no `SUBMITTED` `SupervisorEvaluation` (missing or `DRAFT` both count as missing). `CANCELLED` and `PENDING_ENDORSEMENT` are excluded.
- For each eligible placement, notifies every active Coordinator of the student's department with category `EVALUATION`, title `Missing supervisor evaluation`, message naming student, student number, company, placement id and end date, and dedupe key `missing-supervisor-evaluation-p<placement_id>-e<placement_end_date>`.
- Writes `evaluation.missing_alert_sent` audit with `actor_role="SYSTEM"` only when at least one new notification is created; re-runs create no duplicate notifications or audits; a newly added coordinator receives only the missing notification while existing recipients are skipped.
- Prints `checked=<n> notified_placements=<n> duplicates_skipped=<n>`. Changes no placement or evaluation state.

### 6. Audit, notifications and scoping

- Audit actions added: `evaluation.criterion_created`, `evaluation.criterion_updated`, `evaluation.criterion_seeded`, `evaluation.supervisor_draft_created`, `evaluation.supervisor_draft_updated`, `evaluation.supervisor_submitted`, `evaluation.missing_alert_sent`, `placement.report_deadline_set`, `report.submitted`, `report.late_acknowledged`. All writes occur inside the same transaction as the state change with actor/entity/metadata; no-op requests produce no audit rows.
- In-app notifications: criterion seeds create none; supervisor draft saves create none; supervisor submission notifies active assigned advisor + active department coordinators; report deadline changes notify owning student; report submissions/resubmissions notify active assigned advisor + active department coordinators (late title variant); late acknowledgement notifies owning student; missing-evaluation alerts notify active department coordinators with dedupe keys. Inactive accounts and other departments are excluded.
- Every selector raises `403` for forbidden roles, filters lists by scope, and returns `404` for unknown/out-of-scope ids; role/scope checks run before state validation so existence is not leaked.
- OpenAPI schema annotations cover all new endpoints; `SupervisorEvaluationStatusEnum` override keeps enum naming consistent across serializers; `spectacular --validate` passes with no errors.

## Files created or changed

- Existing app extended: `src/backend/apps/evaluations/{models,selectors,serializers,services,views,urls,admin}.py` (criteria, supervisor evaluations, kept M5 mid-term endpoints).
- New commands: `src/backend/apps/evaluations/management/commands/{check_missing_supervisor_evaluations,seed_demo_criteria}.py`.
- New migration: `src/backend/apps/evaluations/migrations/0002_evaluationcriterion_supervisorevaluation_and_more.py`.
- New app: `src/backend/apps/reports/` (`__init__`, `apps`, `models`, `selectors`, `serializers`, `services`, `views`, `urls`, `admin`, `migrations/0001_initial.py`, `tests/{__init__,test_final_reports}.py`).
- New evaluation tests: `src/backend/apps/evaluations/tests/{test_supervisor_evaluations,test_missing_alerts}.py`.
- Config: `src/backend/config/settings/base.py` (`LOCAL_APPS` registers `apps.reports`, OpenAPI enum override), `src/backend/config/urls.py` (includes `report_urlpatterns` at `/api/`). `.env.example` already contained `SUPERVISOR_EVALUATION_GRACE_DAYS=0` and `MAX_UPLOAD_SIZE_MB=5`.
- Docs: `docs/requirements/workflows.md`, `docs/requirements/conflict-register.md` (docs-first commit `0d920f6`), `docs/database/data-dictionary.md`, `docs/database/erd.md`, `docs/architecture.md`, `docs/roadmap.md`, `docs/milestone-6-report.md`, `README.md`.
- No frontend source changes; React screens for these APIs are scheduled for Milestone 8.

## Assumptions recorded before implementation

Committed in `docs/requirements/workflows.md` §8–§10 and `docs/requirements/conflict-register.md` before code was written (commit `0d920f6`):

- **A-37 — criteria management:** readable by UIL Admin/Coordinator/Advisor/Supervisor (Students `403`), UIL Admin writes only; trimmed case-insensitive unique `code`, required `name`, `max_score > 0` two decimals, `display_order >= 0`, `is_active`; no DELETE; `max_score` cannot drop below an existing score; filters `is_active`, `search`; audits create/update; optional idempotent `seed_demo_criteria` creates `[PLACEHOLDER]` rows without overwriting.
- **A-38 — supervisor evaluation draft/submission/visibility/locking:** one form per placement; active own-company supervisor creates for `OFFICIAL`/`COMPLETED`; drafts support optional date/comments/partial scores and full score-set replacement on PATCH; no-op updates not audited; submit requires valid date, at least one active criterion, all active criteria scored, no inactive scores; submit locks form and notifies active advisor + active coordinators; drafts owner-only; submitted readable by owner/student/advisor (any assignment row)/department coordinator/UIL Admin; list filters `placement`, `status`, `date_from`, `date_to`.
- **A-39 — final report upload/supersession/visibility:** owning student only; `OFFICIAL` placement with deadline set; PDF-only via shared validator; private `Document(FINAL_REPORT)` with SHA-256 and randomized path; lateness in `Africa/Addis_Ababa` (`local_date(submitted_at) > deadline`; deadline day on time); one `FinalReport` per placement, supersession of previous report documents, resubmission resets late acknowledgement; audit `report.submitted`; notify active advisor + active coordinators; scoped list/detail filters; Supervisor `403`; superseded PDFs remain downloadable; embedded document metadata.
- **A-40 — deadline and late acknowledgement:** `PATCH /api/placements/<id>/report-deadline/` own-department Coordinator, `OFFICIAL`, deadline `>= start_date`, rejected once report exists, same date no-op, audit/notification; `POST /api/final-reports/<id>/acknowledge-late/` own-department Coordinator, `is_late=True` and unacknowledged, optional note <= 2000 chars, locks placement then report, sets fields once, audit/notify student, no un-acknowledge.
- **A-41 — missing evaluation detection/dedupe:** `check_missing_supervisor_evaluations` formula, grace clamping, active department coordinator recipients, category/title/message, per-placement dedupe key, `SYSTEM` audit only on newly created notifications, summary output, no state mutation.

## Requirements addressed

- **FR-16 (supervisor evaluation):** configurable `EvaluationCriterion` master data, per-placement supervisor evaluation drafts with per-criterion scores, submission validation and locking, notifications to advisor/coordinator, role-scoped visibility.
- **FR-17 (final report):** PDF-only final report upload stored privately, Coordinator-set deadline, lateness computed in `Africa/Addis_Ababa`, supersession preserving prior PDFs, late acknowledgement workflow and scoped report reads/downloads.
- **FR-20 / C-08 / A-05 (monitoring and alerts):** Coordinator alert when a placement has ended without a submitted supervisor evaluation, with grace days, deduplication and audit; late report requires explicit Coordinator acknowledgement before grade finalization (finalization guard implemented in Milestone 7).
- **RBAC / FR-02:** backend role and object scoping on every endpoint; forbidden roles `403`; out-of-scope/unknown ids `404`; drafts visible only to owner; supervisors blocked from final report endpoints.
- **NFR-02 / NFR-06 / NFR-08:** transactional writes with row locks, preserved history (no delete of criteria or report PDFs), append-only audit trail, private upload validation with SHA-256, in-app notifications.

## Verification executed (actual results)

Working directory: `src/backend`, interpreter `.venv` (Python 3.14.7), test settings `config.settings.test` (in-memory SQLite locally because `TEST_DATABASE_URL` is not set).

| Check | Command | Actual result |
|---|---|---|
| Backend lint | `ruff check .` | `All checks passed!` (exit 0) |
| Backend tests | `python -m pytest -q` | `215 passed` (exit 0; ~26.6 s) |
| Coverage | `python -m pytest --cov=apps --cov-report=term-missing -q` | `215 passed`, total app coverage `98%` (9904 statements, 234 missed) |
| Django check | `python manage.py check --settings=config.settings.test` | `System check identified no issues (0 silenced).` |
| Migration drift | `python manage.py makemigrations --check --dry-run --settings=config.settings.test` | `No changes detected` |
| Migration apply | `python manage.py migrate --settings=config.settings.test` | Fresh database applied all migrations including `evaluations.0002_evaluationcriterion_supervisorevaluation_and_more` and `reports.0001_initial` cleanly |
| OpenAPI schema | `python manage.py spectacular --validate --settings=config.settings.test --file ...` | exit 0, no warnings, 0 errors; all 10 new path templates present |
| Frontend | unchanged in this milestone; CI `Frontend` job passed | — |

### CI verification on PostgreSQL 16 (GitHub Actions, PR #15)

Workflow run [`52179538400`](https://github.com/bekineox/Internship-Management-System-/actions/runs/52179538400) on head `75eda63` (docs-first assumptions, implementation, case-insensitive seed fix, docs/report): `Backend` **success** (PostgreSQL 16 service via `TEST_DATABASE_URL`, Ruff, Django check, migration drift, OpenAPI validation, full pytest suite with coverage), `Frontend` **success**, `Docker` **success**. The later report-verification commit is documentation-only and re-runs CI on the PR.

Test breakdown: **215 total = 202 previous + 13 new** tests:

| Area | Tests | Highlights |
|---|---|---|
| Supervisor evaluation criteria and forms (`test_supervisor_evaluations.py`) | 5 | Model constraints (criterion positive max/order, case-sensitive duplicate DB code, one evaluation per placement, status/state CHECKs, unique evaluation+criterion, non-negative score); criteria API permissions/validation/audit/filters and idempotent placeholder seed (including case-insensitive existing code preserved); draft creation/patch validation, trimming, one-per-placement, full score-set replacement/order, no-op no audit, PUT/DELETE 405, owner-only draft visibility; submit validation (date, active criteria coverage, inactive-criterion rejection, no active criteria), notifications to active advisor + active coordinators only, totals in audit, lock after submit, post-submit role visibility; role-scoped list/detail, filters and invalid params, historical/new advisor access after reassignment |
| Missing-evaluation alerts (`test_missing_alerts.py`) | 2 | Eligibility and exclusions (`OFFICIAL`, `COMPLETED` draft/missing, `SUBMITTED` excluded, end-today excluded, cancelled/pending excluded), active-coordinator recipients only, message contents, dedupe keys, `SYSTEM` audit only on new notifications, idempotent rerun and newly added coordinator partial notification; `SUPERVISOR_EVALUATION_GRACE_DAYS=5` boundary behaviour and negative grace clamped to zero with cross-run dedupe |
| Final reports and deadlines (`test_final_reports.py`) | 6 | Model constraints (one report per placement, `FINAL_REPORT` requires placement); deadline permissions/404/405/field guards, `OFFICIAL` guard, set/update audit and student notification, same-date no-op, immutable once report exists; report upload role/ownership guards, placement/deadline guards, PDF/JPG/PNG/magic mismatch/empty/size validation, on-time upload with SHA-256/randomized storage/private document metadata/audit/notifications, protected download scoping, no update/delete; late upload title/audit, acknowledgement permissions/note limit/trim/audit/student notification/double-ack rejection, resubmission superseding old PDF + resetting acknowledgement + notifications + re-acknowledgement, old/new downloads, on-time ack rejection and list filters; `Africa/Addis_Ababa` local-date boundary where 23:30 on deadline day is on time and 00:30 next day is late despite the same UTC date; role-scoped list/detail, Supervisor `403`, filter/invalid-param behaviour and advisor read access across reassignment |

Key behaviours proven by tests:

- Database CHECK and unique constraints reject invalid criteria, supervisor evaluation states, duplicate scores and duplicate/misplaced final report records; service validation enforces score bounds, active-criterion coverage and case-insensitive criterion codes.
- Every workflow write writes its audit entry and in-app notifications in the same transaction; rejected, denied or no-op attempts change nothing and create no notifications or audit rows.
- Out-of-scope role/department/ownership requests return `403`/`404` consistently; drafts stay owner-only, submitted evaluations become visible to the scoped roles, and supervisors cannot access final report endpoints.
- Lateness uses the `Africa/Addis_Ababa` local date of submission (deadline day on time), is recorded consistently on `Document`, `FinalReport` and audit metadata, and resubmission preserves prior PDFs while resetting late acknowledgement.
- Missing-evaluation alerts are deduplicated per recipient and placement/end-date key, skip already-submitted evaluations, exclude cancelled/pending placements, and only audit when a new notification is created.

## Environment limitations

- Local tests ran on SQLite because the local PostgreSQL password is unknown; the GitHub Actions `Backend` job runs the same suite against PostgreSQL 16 via `TEST_DATABASE_URL`, which verifies PostgreSQL-specific CHECK constraints, unique indexes, `select_for_update(of=("self",))` locking and migrations.
- Docker CLI is not installed on this machine; the production image build is verified by the CI `Docker` job.
- The React frontend is unchanged in this milestone (backend-only milestone); supervisor evaluation, criteria, final report and late-acknowledgement screens are scheduled for Milestone 8.
- The branch is pushed as PR #15; `main` is protected and requires at least one approving review from another group member before merge, so peer approval and merge are pending at the time of writing. The GitHub Project Board item for Issue #14 must be moved manually (the available token lacks `project` scope).

## Remaining issues / follow-ups

1. **Milestone 7 defense, grading and completion workflows:** defense scheduling/outcome (FR-18, A-07), advisor proposed/provisional grades (A-08), Coordinator finalization requiring submitted supervisor evaluation + final report (late acknowledged when late), placement completion and completion certificate PDF/generation (FR-19, FR-20), and company change requests (A-13).
2. **Frontend screens (Milestone 8):** criteria management, supervisor evaluation form with criterion scores, final report upload/status/acknowledgement views, missing-evaluation alert surfaces, and notification links for `EVALUATION`/`REPORT` categories.
3. **Stakeholder confirmations:** A-37 official criteria/weights and edit/deactivation rules, A-38 multi-supervisor collaboration/comments/total weighting, A-39 deadline source/replacement after acknowledgement, A-40 deadline extension/acknowledgement note requirement, A-41 official evaluation deadline/grace and supervisor reminder/escalation.
4. **Race-condition hardening:** criteria code uniqueness relies on the case-sensitive DB unique constraint plus service check; a concurrent case-variant insert on PostgreSQL could still raise `IntegrityError` and may be mapped to a field-keyed `400` if observed. Row locks cover evaluation/report/deadline/acknowledgement transitions.
5. **Notification delivery:** in-app only (A-19); no email/SMS delivery is attempted. `check_missing_supervisor_evaluations` is safe to schedule daily and deduplicates per recipient.

## Recommended next step

**Milestone 7 — Defense Scheduling, Final Grading, Completion Certificates and Company Change Requests:** implement defense scheduling/outcome, grade proposal/finalization with the supervisor-evaluation and final-report prerequisites (including late acknowledgement), placement completion and completion certificate generation, company change requests, and their tests/OpenAPI/docs/CI verification.
