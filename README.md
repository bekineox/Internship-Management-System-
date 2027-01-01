# AMU Internship Management System

Web-based Internship Management System for **Arba Minch University (AMU), Faculty of Computing and Software Engineering (FCSE)** — Software Engineering Tools and Practices, 2019 E.C., Section G3SE B, Groups 7 & 8.

The system manages the complete internship workflow: eligibility verification → opportunity discovery → application → coordinator review → request letter → company acceptance → placement verification → advisor assignment → logbooks & attendance → supervisor evaluation → final report → defense → final grading → completion certificate.

> **Status: Milestones 1–8 complete and merged into `main`.** Foundation (architecture, database design, Django/React scaffolding, Docker assets, CI), identity (custom user model, session authentication, five roles, RBAC, first-login password gate, audit trail), master data / eligibility (departments, academic programs, host organizations, internship positions with lifecycle/search, coordinator eligibility verification, in-app notifications, supervisor company binding), applications / placements (student applications, coordinator approve/reject/release, official request-letter PDFs, acceptance-letter upload, placement verification, UIL endorsement option, placement cancellation, private document downloads), advisor assignment / logbooks / attendance / mid-term check-ins (advisor assignment history and advisor-scoped access, daily/weekly log entries and append-only advisor feedback, attendance recording and absence classification, unexcused-absence threshold flagging with notifications, supervisor read-only log summary, mid-term check-in notes), supervisor evaluations / final reports (evaluation criteria master data with placeholder seed, supervisor evaluation draft/submit with per-criterion scores, scoring lock, advisor/coordinator notifications, PDF-only final report upload with private storage and supersession, deadline setting, `Africa/Addis_Ababa` lateness, coordinator late acknowledgement, role-scoped final report reads, missing-evaluation alerts), defense scheduling / final grading / certificates / company change requests (defense attempts and outcomes, provisional/proposed/finalized grades with prerequisite checks, atomic placement completion and automatic completion-certificate PDF issuance, company change-request workflow with Coordinator and UIL decisions), and frontend integration (React session/CSRF auth, role-aware shell and dashboards, notifications inbox, workflow screens for Milestones 5–7, CSV exports) are implemented and verified. Milestones 9 (testing, security review, performance validation, documentation) and 10 (staging deployment, demo preparation, final submission) remain planned; see [`docs/roadmap.md`](docs/roadmap.md).

## Source requirements

The two authoritative source documents remain in the repository root unchanged:

- `Internship_Management_System_Research_and_Requirements.docx` — FR-01…FR-20, NFR-01…NFR-08, five roles, RBAC matrix, edge cases.
- `Project Proposal AMU Internship Management System.pdf` — background, scope, stack, schedule, team.

Conflicts between the documents and assumptions needing stakeholder validation are tracked in [`docs/requirements/conflict-register.md`](docs/requirements/conflict-register.md).

## Technology stack

| Area | Technology |
|---|---|
| Frontend | React (JavaScript only — no TypeScript), Vite, React Router, Axios, Bootstrap 5 + CSS design tokens, React Context API session auth |
| Backend | Python 3.13+, Django 5.2 LTS, Django REST Framework, Django session authentication, custom RBAC, Argon2 |
| Database | PostgreSQL 16+, Django ORM, Django migrations |
| API docs | OpenAPI 3 + Swagger UI via `drf-spectacular` (`/api/schema/`, `/api/docs/`) |
| Testing | pytest, pytest-django, DRF APIClient, Vitest, React Testing Library |
| Tooling | Docker, Docker Compose, Git, GitHub, GitHub Actions, Ruff, ESLint |

**Authentication rules:** server-side Django sessions, HttpOnly session cookie, CSRF protection, Argon2 hashing. **No JWT, no access/refresh tokens, no credentials in `localStorage`.**

## Repository structure

```
.
├── .github/
│   ├── workflows/ci.yml          # CI: backend (PostgreSQL), frontend, Docker build
│   ├── ISSUE_TEMPLATE/           # task and bug report templates
│   └── pull_request_template.md  # PR summary, testing and review checklist
├── docs/
│   ├── architecture.md
│   ├── roadmap.md
│   ├── milestone-1-report.md
│   ├── milestone-2-report.md
│   ├── milestone-3-report.md
│   ├── milestone-4-report.md
│   ├── milestone-5-report.md
│   ├── milestone-6-report.md
│   ├── milestone-7-report.md
│   ├── milestone-8-report.md
│   ├── requirements/{conflict-register.md,workflows.md}
│   └── database/{erd.md,data-dictionary.md}
├── src/
│   ├── backend/                  # Django project (config/, apps/, requirements/)
│   │   └── apps/                 # common, accounts, departments, companies, opportunities, notifications, students, applications, placements, documents, logbooks, evaluations, reports, defenses, grading, audit
│   └── frontend/                 # Vite + React app (auth, dashboards, workflow screens)
├── tests/                        # system / end-to-end tests (planned for Milestone 9)
├── docker/entrypoint.sh
├── .dockerignore
├── .env.example
├── .gitignore
├── Dockerfile                    # multi-stage production image
├── docker-compose.yml            # dev stack: PostgreSQL + Django + Vite
├── CONTRIBUTING.md               # branching, PR review, issues/board, commit standards
└── README.md
```

## Documentation

| Document | Purpose |
|---|---|
| [`docs/architecture.md`](docs/architecture.md) | Stack, three-tier modular monolith, layering, auth/session design, RBAC scoping, deployment |
| [`docs/database/erd.md`](docs/database/erd.md) | Conceptual + logical ERD, constraints, indexes, 3NF verification, transactional operations |
| [`docs/database/data-dictionary.md`](docs/database/data-dictionary.md) | Column-level schema for every entity |
| [`docs/requirements/conflict-register.md`](docs/requirements/conflict-register.md) | Requirement conflicts, resolutions, assumptions to validate with AMU, FR/NFR traceability |
| [`docs/roadmap.md`](docs/roadmap.md) | Milestones, acceptance criteria, next milestone scope |
| [`docs/milestone-1-report.md`](docs/milestone-1-report.md) | What was built in Milestone 1 and verification results |
| [`docs/milestone-2-report.md`](docs/milestone-2-report.md) | Custom user, session auth, RBAC, audit and Milestone 2 verification results |
| [`docs/milestone-3-report.md`](docs/milestone-3-report.md) | Master data, opportunities, eligibility verification, notifications and Milestone 3 verification results |
| [`docs/milestone-4-report.md`](docs/milestone-4-report.md) | Applications, coordinator approvals, request-letter PDFs, acceptance letters, placements and Milestone 4 verification results |
| [`docs/milestone-5-report.md`](docs/milestone-5-report.md) | Advisor assignment, logbooks, attendance/absence monitoring, supervisor log summary, mid-term check-ins and Milestone 5 verification results |
| [`docs/milestone-6-report.md`](docs/milestone-6-report.md) | Evaluation criteria, supervisor evaluation forms, final report upload/lateness/acknowledgement, missing-evaluation alerts and Milestone 6 verification results |
| [`docs/milestone-7-report.md`](docs/milestone-7-report.md) | Defense scheduling/outcome, final grading, completion certificates, company change requests and Milestone 7 verification results |
| [`docs/milestone-8-report.md`](docs/milestone-8-report.md) | React session auth, role shell/dashboards, M5–M7 workflow screens, CSV exports, frontend tests and Milestone 8 verification results |
| [`docs/requirements/workflows.md`](docs/requirements/workflows.md) | Authoritative workflow transition tables, guards, locks and side effects |
| [`CONTRIBUTING.md`](CONTRIBUTING.md) | Branching strategy, PR/code-review rules, issue board, commit standards, local checks |
| `/api/docs/` | Live Swagger UI (once the server is running) |

Later academic deliverables (SRS, use cases, activity/sequence diagrams, test plan/report, Gantt chart) are added under `docs/` in their respective phases.

## Local development

### Prerequisites

- Python 3.13+ (3.14 is fine)
- Node.js 24+ and npm
- PostgreSQL 16+ (or Docker Desktop)
- Git

### 1. Configure environment

```bash
cp .env.example .env
```

Edit `.env` and set real local values for `DJANGO_SECRET_KEY`, `DATABASE_URL`, and `POSTGRES_PASSWORD`. `.env` is git-ignored.

### 2. Backend (without Docker)

```bash
python -m venv .venv
# Windows PowerShell: .\.venv\Scripts\Activate.ps1
# macOS/Linux:        source .venv/bin/activate
pip install -r src/backend/requirements/development.txt

cd src/backend
python manage.py check
python manage.py migrate
python manage.py createsuperuser   # prompts for username, email, full name, password
python manage.py runserver 0.0.0.0:8000
```

> **Database note:** the custom `accounts.User` model owns migration `accounts.0001_initial`, so `migrate` creates the correct auth tables from scratch. If you already have an old local database created before Milestone 2, recreate it (do not reuse it). Milestone 3 adds `accounts.0002_student_student_eligibility_valid`, `notifications.0001_initial`, and `opportunities.0001_initial`; Milestone 4 adds `applications.0001_initial`, `placements.0001_initial`, and `documents.0001_initial`; Milestone 5 adds `placements.0002_advisorassignment`, `logbooks.0001_initial`, `logbooks.0002_attendance_attendance_hours_absence`, and `evaluations.0001_initial`; Milestone 6 adds `evaluations.0002_evaluationcriterion_supervisorevaluation_and_more` and `reports.0001_initial`; Milestone 7 adds `defenses.0001_initial`, `grading.0001_initial`, `placements.0003_placementchangerequest`, `documents.0002_completioncertificate`, and `documents.0003_document_change_request_document_doc_appeal_owner_and_more`; Milestone 8 added no database schema changes — run `python manage.py migrate` to apply them. Optional management commands: `python manage.py seed_demo_criteria` (idempotent `[PLACEHOLDER]` criteria; never overwrites existing rows) and `python manage.py check_missing_supervisor_evaluations` (deduplicated coordinator alerts for overdue supervisor evaluations, safe to schedule daily). `createsuperuser` creates a UIL Admin account and is the only way to bootstrap the first administrator — no default credentials exist. Uploaded/generated documents require `reportlab` (in `requirements/base.txt`); local uploads are stored under `src/backend/media/` (git-ignored) and served only through authenticated download endpoints.

Backend tests (SQLite in-memory by default, or PostgreSQL when `TEST_DATABASE_URL` is set):

```bash
cd src/backend
pytest
ruff check .
```

To run tests against PostgreSQL:

```bash
TEST_DATABASE_URL=postgres://ims_user:password@localhost:5432/ims_test pytest
```

### 3. Frontend

```bash
cd src/frontend
npm ci
npm run dev        # http://localhost:5173 — proxies /api to http://localhost:8000
npm run lint
npm test
npm run build
```

The frontend reads `VITE_*` variables from the repository-root `.env` (configured through `envDir` in `vite.config.js`).

### 4. Docker Compose (development)

After creating `.env` with local values:

```bash
docker compose up --build
```

- Frontend: <http://localhost:5173>
- Backend API / Swagger: <http://localhost:8000/api/health/>, <http://localhost:8000/api/docs/>
- PostgreSQL: exposed on host port `5433` (container `db:5432`)

The backend container applies migrations (`manage.py migrate --noinput`) before starting the development server. Create an initial administrator with `docker compose exec backend python manage.py createsuperuser`.

### 5. Production image

```bash
docker build -t amu-ims:latest .
```

The multi-stage image builds the React app, installs production Python dependencies, runs Gunicorn as a non-root user, and serves the SPA + Django admin static files through WhiteNoise. Run it with `DJANGO_SETTINGS_MODULE=config.settings.prod` and the production environment variables documented in `.env.example`.

## Backend API overview (Milestones 1–7)

| Method | Endpoint | Access |
|---|---|---|
| GET | `/api/health/`, `/api/health/ready/` | Public liveness / database readiness |
| GET | `/api/schema/`, `/api/docs/`, `/api/redoc/` | Public OpenAPI schema, Swagger UI, ReDoc |
| GET | `/api/auth/csrf/` | Public — sets `csrftoken` cookie |
| POST | `/api/auth/login/` | Public + CSRF + throttled — starts session |
| POST | `/api/auth/logout/` | Authenticated + CSRF |
| GET | `/api/auth/me/` | Authenticated |
| POST | `/api/auth/change-password/` | Authenticated — required on first login |
| GET, POST | `/api/users/` | UIL Admin (all roles) / Coordinator (own-department students & advisors only) |
| GET, PATCH | `/api/users/<id>/` | Within caller's scope; out-of-scope returns 404. UIL Admin may also change a supervisor's `company`/`job_title` binding. |
| POST | `/api/users/<id>/reset-password/` | UIL Admin only — issues one-time temporary password |
| GET, POST | `/api/departments/` | GET: UIL Admin/Coordinator/Advisor (scoped) · POST: UIL Admin |
| GET, PATCH | `/api/departments/<id>/` | GET scoped · PATCH UIL Admin (no DELETE; deactivate via `is_active`) |
| GET, POST | `/api/programs/` | GET: UIL Admin/Coordinator/Advisor (scoped) · POST: UIL Admin (active department required) |
| GET, PATCH | `/api/programs/<id>/` | GET scoped · PATCH UIL Admin (`department` immutable) |
| GET, POST | `/api/companies/` | GET: staff all, Student active only, Supervisor own company · POST: UIL Admin |
| GET, PATCH | `/api/companies/<id>/` | GET scoped (404 outside scope) · PATCH UIL Admin (no DELETE) |
| GET, POST | `/api/positions/` | GET role-scoped (Students see only ACTIVE positions of ACTIVE companies) with `search`, `company`, `industry`, `location`, `year`, `semester`, `status` filters · POST UIL Admin |
| GET, PATCH | `/api/positions/<id>/` | GET scoped · PATCH UIL Admin (company/status immutable) |
| POST | `/api/positions/<id>/retire/`, `/api/positions/<id>/activate/` | UIL Admin only — lifecycle transitions with audit |
| GET | `/api/students/` | UIL Admin (all) / Coordinator (own department only); filters `eligibility_status`, `program`, `department`, `academic_year`, `is_active`, `search` |
| GET | `/api/students/<id>/` | UIL Admin / Coordinator (own department) / Student (own record); out-of-scope 404 |
| POST | `/api/students/<id>/eligibility/` | Department Coordinator only — set `ELIGIBLE`/`INELIGIBLE` with note (note required for `INELIGIBLE`); audits and notifies the student |
| GET | `/api/notifications/` | Authenticated — own inbox only; filters `is_read`, `category` |
| POST | `/api/notifications/<id>/read/`, `/api/notifications/read-all/` | Authenticated — mark own notification(s) read |
| GET, POST | `/api/applications/` | GET: UIL Admin (all), Coordinator (own department), Student (own), Advisor (placements with any assignment row, active or historical) · POST: Student submits to an active position (deadline/slot/eligibility/duplicate rules; out-of-scope position → 404) |
| GET | `/api/applications/<id>/` | Scoped as above; out-of-scope `404` |
| POST | `/api/applications/<id>/approve/`, `/api/applications/<id>/reject/`, `/api/applications/<id>/cancel/` | Department Coordinator only — approve (generates request letter), reject (reason required), release an APPROVED application (blocked if a placement exists) |
| POST | `/api/applications/<id>/withdraw/` | Owning Student — `PENDING → CANCELLED` |
| POST | `/api/applications/<id>/request-letter/` | Department Coordinator — regenerate request-letter PDF for `APPROVED`/`PLACED` applications (new row, prior superseded) |
| POST | `/api/applications/<id>/acceptance-letter/` | Owning Student (multipart `file`: pdf/jpg/jpeg/png, MIME + magic + ≤ `MAX_UPLOAD_SIZE_MB`); replaces prior current letter |
| POST | `/api/applications/<id>/verify-acceptance/` | Department Coordinator — `start_date`/`end_date` (`end_date > start_date`); creates placement (`OFFICIAL`, or `PENDING_ENDORSEMENT` if `REQUIRE_UIL_PLACEMENT_ENDORSEMENT=true`), places application and auto-cancels other pending applications when official |
| GET | `/api/placements/`, `/api/placements/<id>/` | GET role-scoped: UIL Admin (all), Coordinator (own department), Student (own), Supervisor (own company), Advisor (placements with any advisor assignment row for them); filters `status`, `company`, `search`; includes embedded active `advisor` summary |
| POST | `/api/placements/<id>/endorse/` | UIL Admin only — endorses a `PENDING_ENDORSEMENT` placement (promotes to `OFFICIAL`, places application, auto-cancels other pending) or records endorsement on an `OFFICIAL` placement |
| POST | `/api/placements/<id>/cancel/` | Department Coordinator only — cancel `OFFICIAL`/`PENDING_ENDORSEMENT` placement with required `reason`; closes active advisor assignments, cancels application and releases the reserved slot |
| POST | `/api/placements/<id>/advisor/` | Department Coordinator only — assign or reassign an active same-department advisor on an `OFFICIAL` placement (`advisor`, optional `reason`; reason required for reassignment); closes previous row and preserves history |
| GET | `/api/placements/<id>/advisor-assignments/` | Any viewer of the placement — advisor assignment history ordered by `assigned_at` |
| GET, POST | `/api/log-entries/` | GET: Student own, Advisor any assignment row, Coordinator own department, UIL Admin all, Supervisor `403`; filters `placement`, `entry_type`, `date_from`, `date_to` · POST: owning Student creates a `DAILY`/`WEEKLY` entry for own `OFFICIAL` placement (hours caps, date window, non-empty activities; notifies active advisor) |
| GET, PATCH | `/api/log-entries/<id>/` | Scoped as above (Supervisor `403`, out-of-scope `404`); owning Student edits fields with same validation; includes feedback list; no delete |
| POST | `/api/log-entries/<id>/feedback/` | Currently assigned Advisor only — append-only non-empty `comment` on entry of an `OFFICIAL` placement; audits and notifies student |
| GET, POST | `/api/attendance/` | GET role-scoped as log entries (Supervisor `403`); filters `placement`, `status`, `date_from`, `date_to` · POST: owning Student records `PRESENT` (hours `0 < h <= 24`) or `ABSENT_UNEXCUSED` (NULL hours), one row per placement/date, inside placement and ≤ today |
| GET, PATCH | `/api/attendance/<id>/` | Scoped GET; owning Student edits only unclassified non-`ABSENT_EXCUSED` rows (`PRESENT`/`ABSENT_UNEXCUSED`); recomputes absence threshold flag |
| POST | `/api/attendance/<id>/classify/` | Active assigned Advisor or department Coordinator — classify an absence to `ABSENT_EXCUSED`/`ABSENT_UNEXCUSED` (must differ from current), optional `remarks` replacement; audits, notifies student, recomputes threshold flag |
| GET | `/api/supervisor/log-summary/` | Supervisor only (`IsSupervisor`; other roles `403`) — read-only log summary for own-company `OFFICIAL`/`COMPLETED` placements: placement/student/position basics, entries, log count, total hours, latest entry date; filter `placement`; no attendance/feedback/documents/grades/applications |
| GET, POST | `/api/midterm-evaluations/` | GET scoped: Student own, Advisor any assignment row, Coordinator own department, UIL Admin all, Supervisor `403`; filters `placement`, `date_from`, `date_to` · POST: currently assigned Advisor creates a mid-term note for an `OFFICIAL` placement (`evaluation_date`, non-empty `comments`) |
| GET | `/api/midterm-evaluations/<id>/` | Scoped reader as above; out-of-scope `404`; no update/delete endpoints |
| GET, POST | `/api/evaluation-criteria/` | GET: UIL Admin, Coordinator, Advisor, Supervisor (Student `403`); filters `is_active`, `search` · POST: UIL Admin only — create criterion (`code` case-insensitive unique, `name`, `max_score > 0` two decimals, `display_order >= 0`, `is_active`) |
| GET, PATCH | `/api/evaluation-criteria/<id>/` | GET as above · PATCH UIL Admin only — partial update; lowering `max_score` below an existing score rejected; no DELETE |
| GET, POST | `/api/supervisor-evaluations/` | GET: own forms for Supervisor (draft + submitted); Student own submitted, Advisor any assignment row, Coordinator own department, UIL Admin all submitted only (draft invisible); filters `placement`, `status`, `date_from`, `date_to` · POST: active Supervisor creates the one draft form for an `OFFICIAL`/`COMPLETED` placement at own company (optional `evaluation_date`, `comments`, `scores` list) |
| GET, PATCH | `/api/supervisor-evaluations/<id>/` | Scoped GET as above; PATCH owning Supervisor only while `DRAFT` (date/comments/`scores`; supplying `scores` replaces the full set; no-op no audit); submitted forms locked; no PUT/DELETE (405) |
| POST | `/api/supervisor-evaluations/<id>/submit/` | Owning Supervisor only — requires valid `evaluation_date`, every active criterion scored, no inactive criterion scores; locks form, audits and notifies active assigned advisor + active department coordinators |
| PATCH | `/api/placements/<id>/report-deadline/` | Department Coordinator of the student only — set `report_deadline` on an `OFFICIAL` placement with no final report yet (deadline ≥ `start_date`); same date no-op; audits and notifies student |
| POST | `/api/placements/<id>/final-report/` | Owning Student only (multipart `file` PDF-only; JPG/PNG rejected) — `OFFICIAL` placement with deadline set; private storage with SHA-256, supersedes earlier report PDF, computes lateness in `Africa/Addis_Ababa`, resets late acknowledgement on resubmission, audits and notifies active advisor + active department coordinators (late title `Late final report submitted`) |
| GET | `/api/final-reports/`, `/api/final-reports/<id>/` | Scoped: Student own, Advisor any assignment row, Coordinator own department, UIL Admin all; Supervisor `403`; filters `placement`, `is_late`, `acknowledged`; embeds current `Document` metadata/download URL; superseded PDFs remain downloadable via `/api/documents/<id>/download/` |
| POST | `/api/final-reports/<id>/acknowledge-late/` | Department Coordinator of the student only — late unacknowledged report; optional `note` (max 2000 chars); audits and notifies student; no un-acknowledge |
| POST | `/api/placements/<id>/defenses/` | Department Coordinator only — schedule a `SCHEDULED` defense (`scheduled_at`, non-empty `venue` ≤ 200, optional `notes` ≤ 5000) on an `OFFICIAL` placement; one pending attempt per placement; audits and notifies student + active advisor |
| GET | `/api/defenses/`, `/api/defenses/<id>/` | Scoped reads: UIL Admin all, Coordinator own department, Student own, Advisor any assignment row; Supervisor `403`, out-of-scope `404`; filters `placement`, `status`; immutable history (`PUT`/`PATCH`/`DELETE` `405`) |
| POST | `/api/defenses/<id>/complete/`, `/api/defenses/<id>/cancel/` | Department Coordinator — complete a `SCHEDULED` defense with `PASSED`/`FAILED` outcome (optional notes), or cancel with optional reason; completed/cancelled rows immutable; audits and notifications |
| POST | `/api/placements/<id>/final-grade/provisional/` | Department Coordinator or active assigned Advisor — enter/replace a `PROVISIONAL` grade with required reason while no `SUBMITTED` supervisor evaluation exists; never completes placement or issues certificate |
| POST | `/api/placements/<id>/final-grade/propose/` | Active assigned Advisor — propose a grade (`PROPOSED`) on an `OFFICIAL` placement with a `SUBMITTED` supervisor evaluation and final report |
| POST | `/api/placements/<id>/final-grade/finalize/` | Department Coordinator — finalize a `PROPOSED` grade after re-checking supervisor evaluation, final report/late acknowledgement, latest completed defense `PASSED`, absence-failure `F` rule and `OFFICIAL` placement; atomically marks placement `COMPLETED` and issues completion certificate |
| GET | `/api/final-grades/`, `/api/final-grades/<placement_id>/` | Scoped reads: UIL Admin all, Coordinator own department, Student own, Advisor any assignment row; Supervisor `403`, out-of-scope `404`; filters `placement`, `status`; includes certificate metadata/download reference |
| POST | `/api/placements/<id>/change-requests/` | Owning Student (multipart with PDF/JPG/PNG appeal document) — request a company/position change on an `OFFICIAL` placement against a different active position with a free slot; one open request per placement; audits and notifies Coordinator |
| GET | `/api/change-requests/`, `/api/change-requests/<id>/` | Scoped reads: UIL Admin all, Coordinator own department, Student own, Advisor any assignment row; Supervisor `403`, out-of-scope `404`; filters `placement`, `status`; decision timeline and appeal document reference |
| POST | `/api/change-requests/<id>/coordinator-decision/` | Own-department Coordinator — decide a `PENDING` request (`APPROVED` moves to `AWAITING_UIL`; `REJECTED` requires note) |
| POST | `/api/change-requests/<id>/uil-decision/` | Active UIL Admin — decide an `AWAITING_UIL` request; rejection keeps original placement, approval atomically cancels old placement/application and creates the new `OFFICIAL` placement with same dates/deadline; optional advisor carry-over only when active and same department; audits and notifications |
| POST | `/api/change-requests/<id>/withdraw/` | Owning Student — withdraw an open `PENDING`/`AWAITING_UIL` request |
| GET | `/api/documents/<id>/download/` | Scoped reader (UIL Admin, Coordinator own department, Student own, Advisor placements with any assignment row; Supervisor `403`/`404` out of scope) — streams stored file as attachment; missing file `404`; covers request letters, acceptance letters, final reports, appeal documents and completion certificates |

User accounts created through the API receive a one-time temporary password and must change it before any other business endpoint works (`403 password_change_required`). Role scoping is enforced on the backend; out-of-scope detail requests return `404`. Milestone 3 assumptions (A-21 position deadline, A-22 deactivation behaviour, A-23 eligibility transitions/notifications), Milestone 4 assumptions/resolutions (C-04/C-05, A-21, A-24…A-32), Milestone 5 assumptions (A-33…A-36), Milestone 6 assumptions (A-37…A-41) and Milestone 7 assumptions (A-42…A-45) are documented in [`docs/requirements/conflict-register.md`](docs/requirements/conflict-register.md); transition tables are in [`docs/requirements/workflows.md`](docs/requirements/workflows.md). Endpoint details are in Swagger UI at `/api/docs/` — call `GET /api/auth/csrf/` first, then send the `X-CSRFToken` header on unsafe requests.

## Frontend routes (Milestone 8)

The React SPA uses Django session cookies with CSRF echoing (no tokens in `localStorage`) and guards that are UX-only; the backend remains authoritative.

| Route | Screen | Main roles / capabilities |
|---|---|---|
| `/` | `HomePage` | Public landing page with live backend health status |
| `/login` | `LoginPage` | Session + CSRF sign-in; redirects temporary-password accounts to `/change-password` |
| `/change-password` | `ChangePasswordPage` | Forced first-login and voluntary password change |
| `/dashboard` | `DashboardPage` | Role-specific live counts for all five roles; student progress/certificate card; Coordinator/UIL Admin CSV exports |
| `/notifications` | `NotificationsPage` | Own inbox filters, mark-one/mark-all read, live unread badge, safe deep links |
| `/placements`, `/placements/:id` | `PlacementsPage`, `PlacementDetailPage` | Search/filter, CSV export, UIL endorsement, Coordinator cancellation and report deadline, advisor assignment history and assign/reassign |
| `/logbooks` | `LogbooksPage` | Student log entries and attendance, Advisor feedback, Advisor/Coordinator absence classification |
| `/supervisor/log-summary` | `SupervisorLogSummaryPage` | Supervisor-only read-only log summary |
| `/evaluations` | `EvaluationsPage` | Mid-term check-ins, supervisor evaluation drafts/submission, evaluation criteria master data |
| `/reports` | `FinalReportsPage` | Student PDF-only final report upload; Coordinator late acknowledgement; protected downloads |
| `/defenses` | `DefensesPage` | Coordinator scheduling, outcome recording, cancellation and attempt history |
| `/grades` | `GradesPage` | Provisional/proposed/finalized grades, prerequisite errors, CSV export, completion certificate download |
| `/change-requests` | `ChangeRequestsPage` | Student change-request submission/withdrawal, Coordinator and UIL decisions, timeline and appeal document download |

## Testing summary (current codebase, locally executed)

| Suite | Command | Result |
|---|---|---|
| Backend lint | `ruff check .` (in `src/backend`) | Passed — all checks passed |
| Backend tests | `pytest` (SQLite in-memory, `config.settings.test`) | 245 passed |
| Backend coverage | `pytest --cov=apps --cov-report=term-missing` | 98% total app coverage (13118 statements, 299 missed) |
| Django check | `python manage.py check --settings=config.settings.test` | No issues |
| Migration drift | `manage.py makemigrations --check --dry-run --settings=config.settings.test` | No changes detected |
| OpenAPI schema | `manage.py spectacular --validate --settings=config.settings.test` | No warnings, 0 errors |
| Frontend lint | `npm run lint` | Passed |
| Frontend tests | `npm test` (Vitest) | 32 passed (13 files) |
| Frontend build | `npm run build` | Succeeded |

Docker build and PostgreSQL-backed tests run in GitHub Actions. The latest `main` run [`52544752261`](https://github.com/bekineox/Internship-Management-System-/actions/runs/52544752261) on merge commit `df66ca6` passed the Backend (PostgreSQL 16), Frontend and Docker jobs. See [`docs/milestone-1-report.md`](docs/milestone-1-report.md) through [`docs/milestone-8-report.md`](docs/milestone-8-report.md) for exact verification notes, including environment limitations on the development machine.

## Security practices

- Secrets come from environment variables; `.env` is never committed.
- No JWT, no tokens in `localStorage`; session cookie is `HttpOnly`, `SameSite=Lax`, and `Secure` in production.
- CSRF middleware enabled; login enforces CSRF explicitly; Axios echoes the `csrftoken` cookie in `X-CSRFToken`.
- Login is throttled per client IP and per username; failed and successful attempts are audited.
- Accounts created by administrators get a random one-time temporary password (shown once, stored only as a hash) and cannot use business endpoints until it is changed.
- Production settings fail fast on missing secret key, wildcard hosts, `DEBUG=true`, or missing trusted origins.
- Role-based permissions are enforced on the backend; object-level checks (department, ownership, active advisor assignment, company membership) are enforced in selectors/services.
- Uploaded documents live in private storage with randomized filenames, type/MIME/magic-byte/size validation and SHA-256 checksums, and are served only through authenticated, permission-checked download endpoints with `Content-Disposition: attachment`, `X-Content-Type-Options: nosniff` and `Cache-Control: private, no-store` (Milestone 4 acceptance letters; Milestone 6 adds PDF-only final reports with supersession; Milestone 7 adds change-request appeal documents and generated completion certificates).
- Audit log entries are append-only (updates/deletes rejected at model level) and cover authentication, account-management, master-data, position-lifecycle, eligibility-verification, application, placement, advisor-assignment, logbook, feedback, attendance, absence-threshold, mid-term check-in, evaluation-criteria, supervisor-evaluation, missing-evaluation-alert, final-report deadline/submission/acknowledgement, defense, final-grade, certificate-issuance, change-request and document actions (NFR-06).

## Branching and collaboration

- `main` is protected; no direct pushes.
- Work happens on clearly named feature branches (e.g., `feat/auth-rbac`, `fix/...`, `docs/...`) and enters `main` via pull request with at least one peer approval and green CI.
- Commit messages are meaningful and prefixed (`feat:`, `fix:`, `test:`, `docs:`, `chore:`); vague messages like "update" are avoided.
- Track tasks with GitHub Issues and the GitHub Project Board (To Do → In Progress → In Review → Done); use the issue templates under `.github/ISSUE_TEMPLATE/`.
- Each PR uses `.github/pull_request_template.md`, requires at least one approval from another group member, and needs green CI checks before merging.
- Full workflow, branch protection recommendations, and commit examples: [`CONTRIBUTING.md`](CONTRIBUTING.md).
