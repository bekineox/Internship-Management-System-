# AMU Internship Management System

Web-based Internship Management System for **Arba Minch University (AMU), Faculty of Computing and Software Engineering (FCSE)** — Software Engineering Tools and Practices, 2019 E.C., Section G3SE B, Groups 7 & 8.

The system manages the complete internship workflow: eligibility verification → opportunity discovery → application → coordinator review → request letter → company acceptance → placement verification → advisor assignment → logbooks & attendance → supervisor evaluation → final report → defense → final grading → completion certificate.

> **Status: Milestone 1 — Foundation.** Architecture, database design, Django/React scaffolding, Docker assets, and CI pipeline are in place. Authentication and business modules are implemented incrementally in Milestones 2–10 (see [`docs/roadmap.md`](docs/roadmap.md)).

## Source requirements

The two authoritative source documents remain in the repository root unchanged:

- `Internship_Management_System_Research_and_Requirements.docx` — FR-01…FR-20, NFR-01…NFR-08, five roles, RBAC matrix, edge cases.
- `Project Proposal AMU Internship Management System.pdf` — background, scope, stack, schedule, team.

Conflicts between the documents and assumptions needing stakeholder validation are tracked in [`docs/requirements/conflict-register.md`](docs/requirements/conflict-register.md).

## Technology stack

| Area | Technology |
|---|---|
| Frontend | React (JavaScript only — no TypeScript), Vite, React Router, Axios, Bootstrap 5 + CSS design tokens, React Context API (auth, Milestone 2) |
| Backend | Python 3.13+, Django 5.2 LTS, Django REST Framework, Django session authentication, custom RBAC, Argon2 |
| Database | PostgreSQL 16+, Django ORM, Django migrations |
| API docs | OpenAPI 3 + Swagger UI via `drf-spectacular` (`/api/schema/`, `/api/docs/`) |
| Testing | pytest, pytest-django, DRF APIClient, Vitest, React Testing Library |
| Tooling | Docker, Docker Compose, Git, GitHub, GitHub Actions, Ruff, ESLint |

**Authentication rules:** server-side Django sessions, HttpOnly session cookie, CSRF protection, Argon2 hashing. **No JWT, no access/refresh tokens, no credentials in `localStorage`.**

## Repository structure

```
.
├── .github/workflows/ci.yml      # CI: backend (PostgreSQL), frontend, Docker build
├── docs/
│   ├── architecture.md
│   ├── roadmap.md
│   ├── milestone-1-report.md
│   ├── requirements/conflict-register.md
│   └── database/{erd.md,data-dictionary.md}
├── src/
│   ├── backend/                  # Django project (config/, apps/, requirements/)
│   └── frontend/                 # Vite + React app
├── tests/                        # system / end-to-end tests (from Milestone 8–9)
├── docker/entrypoint.sh
├── .dockerignore
├── .env.example
├── .gitignore
├── Dockerfile                    # multi-stage production image
├── docker-compose.yml            # dev stack: PostgreSQL + Django + Vite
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
python manage.py runserver 0.0.0.0:8000
```

> **Milestone 1 note:** there are intentionally **no project models or migrations yet**. The custom `accounts.User` model and its initial migration land in Milestone 2 **before** any `migrate` is run. Do not run `migrate` against a long-lived database until Milestone 2 is merged.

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

The backend container runs the Django development server without migrations until Milestone 2.

### 5. Production image

```bash
docker build -t amu-ims:latest .
```

The multi-stage image builds the React app, installs production Python dependencies, runs Gunicorn as a non-root user, and serves the SPA + Django admin static files through WhiteNoise. Run it with `DJANGO_SETTINGS_MODULE=config.settings.prod` and the production environment variables documented in `.env.example`.

## Testing summary (Milestone 1, locally executed)

| Suite | Command | Result |
|---|---|---|
| Backend lint | `ruff check .` (in `src/backend`) | Passed — all checks passed |
| Backend tests | `pytest` (SQLite in-memory) | 6 passed |
| Django check | `python manage.py check` (dev settings) | No issues |
| Frontend lint | `npm run lint` | Passed |
| Frontend tests | `npm test` (Vitest) | 5 passed (2 files) |
| Frontend build | `npm run build` | Succeeded |

Docker build and PostgreSQL-backed tests run in GitHub Actions; see [`docs/milestone-1-report.md`](docs/milestone-1-report.md) for exact verification notes, including environment limitations on the development machine.

## Security practices

- Secrets come from environment variables; `.env` is never committed.
- No JWT, no tokens in `localStorage`; session cookie is `HttpOnly`, `SameSite=Lax`, and `Secure` in production.
- CSRF middleware enabled; Axios echoes the `csrftoken` cookie in `X-CSRFToken`.
- Production settings fail fast on missing secret key, wildcard hosts, `DEBUG=true`, or missing trusted origins.
- Role-based permissions are enforced on the backend; object-level checks (department, ownership, active advisor assignment, company membership) are enforced in services.
- Uploaded documents live in private storage and are served only through authenticated, permission-checked download endpoints (Milestone 6).
- Audit logging covers critical actions (NFR-06).

## Branching and collaboration

- `main` is protected; no direct pushes.
- Work happens on feature branches and enters `main` via pull request with at least one peer review and green CI.
- Commit messages follow `feat:`, `fix:`, `test:`, `docs:`, `chore:` prefixes.
- Track work in GitHub Issues and the GitHub Project Board.
