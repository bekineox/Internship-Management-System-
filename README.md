# AMU Internship Management System

Web-based Internship Management System for **Arba Minch University (AMU), Faculty of Computing and Software Engineering (FCSE)** — Software Engineering Tools and Practices, 2019 E.C., Section G3SE B, Groups 7 & 8.

The system manages the complete internship workflow: eligibility verification → opportunity discovery → application → coordinator review → request letter → company acceptance → placement verification → advisor assignment → logbooks & attendance → supervisor evaluation → final report → defense → final grading → completion certificate.

> **Status: Milestones 1–4 complete.** Foundation (architecture, database design, Django/React scaffolding, Docker assets, CI), identity (custom user model, session authentication, five roles, RBAC, first-login password gate, audit trail), master data / eligibility (departments, academic programs, host organizations, internship positions with lifecycle/search, coordinator eligibility verification, in-app notifications, supervisor company binding), and applications / placements (student applications, coordinator approve/reject/release, official request-letter PDFs, acceptance-letter upload, placement verification, UIL endorsement option, placement cancellation, private document downloads) are implemented and verified. Later modules are implemented incrementally in Milestones 5–10 (see [`docs/roadmap.md`](docs/roadmap.md)).

## Source requirements

The two authoritative source documents remain in the repository root unchanged:

- `Internship_Management_System_Research_and_Requirements.docx` — FR-01…FR-20, NFR-01…NFR-08, five roles, RBAC matrix, edge cases.
- `Project Proposal AMU Internship Management System.pdf` — background, scope, stack, schedule, team.

Conflicts between the documents and assumptions needing stakeholder validation are tracked in [`docs/requirements/conflict-register.md`](docs/requirements/conflict-register.md).

## Technology stack

| Area | Technology |
|---|---|
| Frontend | React (JavaScript only — no TypeScript), Vite, React Router, Axios, Bootstrap 5 + CSS design tokens, React Context API (auth screens from Milestone 8) |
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
│   ├── requirements/{conflict-register.md,workflows.md}
│   └── database/{erd.md,data-dictionary.md}
├── src/
│   ├── backend/                  # Django project (config/, apps/, requirements/)
│   │   └── apps/                 # common, accounts, departments, companies, opportunities, notifications, students, applications, placements, documents, audit, ...
│   └── frontend/                 # Vite + React app
├── tests/                        # system / end-to-end tests (from Milestone 8–9)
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

> **Database note:** the custom `accounts.User` model owns migration `accounts.0001_initial`, so `migrate` creates the correct auth tables from scratch. If you already have an old local database created before Milestone 2, recreate it (do not reuse it). Milestone 3 adds `accounts.0002_student_student_eligibility_valid`, `notifications.0001_initial`, and `opportunities.0001_initial`; Milestone 4 adds `applications.0001_initial`, `placements.0001_initial`, and `documents.0001_initial` — run `python manage.py migrate` to apply them. `createsuperuser` creates a UIL Admin account and is the only way to bootstrap the first administrator — no default credentials exist. Uploaded/generated documents require `reportlab` (in `requirements/base.txt`); local uploads are stored under `src/backend/media/` (git-ignored) and served only through authenticated download endpoints.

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

## API overview (Milestones 1–4)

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
| GET, POST | `/api/applications/` | GET: UIL Admin (all), Coordinator (own department), Student (own), Advisor (empty until assignments in M5) · POST: Student submits to an active position (deadline/slot/eligibility/duplicate rules; out-of-scope position → 404) |
| GET | `/api/applications/<id>/` | Scoped as above; out-of-scope `404` |
| POST | `/api/applications/<id>/approve/`, `/api/applications/<id>/reject/`, `/api/applications/<id>/cancel/` | Department Coordinator only — approve (generates request letter), reject (reason required), release an APPROVED application (blocked if a placement exists) |
| POST | `/api/applications/<id>/withdraw/` | Owning Student — `PENDING → CANCELLED` |
| POST | `/api/applications/<id>/request-letter/` | Department Coordinator — regenerate request-letter PDF for `APPROVED`/`PLACED` applications (new row, prior superseded) |
| POST | `/api/applications/<id>/acceptance-letter/` | Owning Student (multipart `file`: pdf/jpg/jpeg/png, MIME + magic + ≤ `MAX_UPLOAD_SIZE_MB`); replaces prior current letter |
| POST | `/api/applications/<id>/verify-acceptance/` | Department Coordinator — `start_date`/`end_date` (`end_date > start_date`); creates placement (`OFFICIAL`, or `PENDING_ENDORSEMENT` if `REQUIRE_UIL_PLACEMENT_ENDORSEMENT=true`), places application and auto-cancels other pending applications when official |
| GET | `/api/placements/`, `/api/placements/<id>/` | GET role-scoped: UIL Admin (all), Coordinator (own department), Student (own), Supervisor (own company), Advisor (assigned placements, empty until M5); filters `status`, `company`, `search` |
| POST | `/api/placements/<id>/endorse/` | UIL Admin only — endorses a `PENDING_ENDORSEMENT` placement (promotes to `OFFICIAL`, places application, auto-cancels other pending) or records endorsement on an `OFFICIAL` placement |
| POST | `/api/placements/<id>/cancel/` | Department Coordinator only — cancel `OFFICIAL`/`PENDING_ENDORSEMENT` placement with required `reason`; cancels application and releases the reserved slot |
| GET | `/api/documents/<id>/download/` | Scoped reader (UIL Admin, Coordinator own department, Student own, Advisor assigned placements in M5; Supervisor `403`/`404` out of scope) — streams stored file as attachment; missing file `404` |

User accounts created through the API receive a one-time temporary password and must change it before any other business endpoint works (`403 password_change_required`). Role scoping is enforced on the backend; out-of-scope detail requests return `404`. Milestone 3 assumptions (A-21 position deadline, A-22 deactivation behaviour, A-23 eligibility transitions/notifications) and Milestone 4 assumptions/resolutions (C-04/C-05, A-21, A-24…A-32) are documented in [`docs/requirements/conflict-register.md`](docs/requirements/conflict-register.md); transition tables are in [`docs/requirements/workflows.md`](docs/requirements/workflows.md). Endpoint details are in Swagger UI at `/api/docs/` — call `GET /api/auth/csrf/` first, then send the `X-CSRFToken` header on unsafe requests.

## Testing summary (locally executed)

| Suite | Command | Result |
|---|---|---|
| Backend lint | `ruff check .` (in `src/backend`) | Passed — all checks passed |
| Backend tests | `pytest` (SQLite in-memory) | 174 passed |
| Backend coverage | `pytest --cov=apps --cov-report=term-missing` | 97% total app coverage |
| Django check | `python manage.py check` (test settings) | No issues |
| Migration drift | `manage.py makemigrations --check --dry-run` | No changes detected |
| OpenAPI schema | `manage.py spectacular --validate` | No warnings, 0 errors |
| Frontend lint | `npm run lint` | Passed |
| Frontend tests | `npm test` (Vitest) | 5 passed (2 files) |
| Frontend build | `npm run build` | Succeeded |

Docker build and PostgreSQL-backed tests run in GitHub Actions; see [`docs/milestone-1-report.md`](docs/milestone-1-report.md), [`docs/milestone-2-report.md`](docs/milestone-2-report.md), [`docs/milestone-3-report.md`](docs/milestone-3-report.md) and [`docs/milestone-4-report.md`](docs/milestone-4-report.md) for exact verification notes, including environment limitations on the development machine.

## Security practices

- Secrets come from environment variables; `.env` is never committed.
- No JWT, no tokens in `localStorage`; session cookie is `HttpOnly`, `SameSite=Lax`, and `Secure` in production.
- CSRF middleware enabled; login enforces CSRF explicitly; Axios echoes the `csrftoken` cookie in `X-CSRFToken`.
- Login is throttled per client IP and per username; failed and successful attempts are audited.
- Accounts created by administrators get a random one-time temporary password (shown once, stored only as a hash) and cannot use business endpoints until it is changed.
- Production settings fail fast on missing secret key, wildcard hosts, `DEBUG=true`, or missing trusted origins.
- Role-based permissions are enforced on the backend; object-level checks (department, ownership, active advisor assignment, company membership) are enforced in selectors/services.
- Uploaded documents live in private storage with randomized filenames, type/MIME/magic-byte/size validation and SHA-256 checksums, and are served only through authenticated, permission-checked download endpoints with `Content-Disposition: attachment`, `X-Content-Type-Options: nosniff` and `Cache-Control: private, no-store` (Milestone 4 for acceptance letters; extended to later document types in Milestones 6–7).
- Audit log entries are append-only (updates/deletes rejected at model level) and cover authentication, account-management, master-data, position-lifecycle, eligibility-verification, application, placement and document actions (NFR-06).

## Branching and collaboration

- `main` is protected; no direct pushes.
- Work happens on clearly named feature branches (e.g., `feat/auth-rbac`, `fix/...`, `docs/...`) and enters `main` via pull request with at least one peer approval and green CI.
- Commit messages are meaningful and prefixed (`feat:`, `fix:`, `test:`, `docs:`, `chore:`); vague messages like "update" are avoided.
- Track tasks with GitHub Issues and the GitHub Project Board (To Do → In Progress → In Review → Done); use the issue templates under `.github/ISSUE_TEMPLATE/`.
- Each PR uses `.github/pull_request_template.md`, requires at least one approval from another group member, and needs green CI checks before merging.
- Full workflow, branch protection recommendations, and commit examples: [`CONTRIBUTING.md`](CONTRIBUTING.md).
