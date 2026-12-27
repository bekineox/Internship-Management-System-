# Milestone 1 Report — Architecture and Foundation

Date: 2026-12-27

## What was implemented

1. **Repository inspection and requirements extraction.** The repository contained only two untracked source documents (`Internship_Management_System_Research_and_Requirements.docx` and `Project Proposal AMU Internship Management System.pdf`) and no commits. Both documents were read in full (including the RBAC table, FR-01…FR-20, NFR-01…NFR-08, edge cases, proposal scope/limitations/schedule). They remain unchanged at the repository root.
2. **Architecture baseline** (`docs/architecture.md`): confirmed stack, modular-monolith three-tier design, layered backend flow, 17 Django app boundaries, session/CSRF cookie design, role/object scoping matrix, workflow state summaries, document/PDF handling, Ethiopian calendar handling, API conventions, deployment topology, backup approach.
3. **Requirements conflict register** (`docs/requirements/conflict-register.md`): 11 conflicts between the proposal, requirements document, and brief with resolutions; 20 assumptions/gaps needing stakeholder validation; FR/NFR → module → milestone traceability.
4. **Database design** (`docs/database/erd.md`, `docs/database/data-dictionary.md`): conceptual and logical ERDs, keys/cardinalities, partial unique and check constraints, indexes, 3NF verification, transactional operation table, retention policy, full data dictionary.
5. **Implementation plan** (`docs/roadmap.md`): milestones 1–10 with status and explicit Milestone 1 acceptance criteria plus Milestone 2 planned scope.
6. **Backend foundation** (`src/backend/`):
   - Django 5.2 project `config` with split settings `base.py`, `dev.py`, `prod.py`, `test.py` and env helpers (`config/env.py`).
   - PostgreSQL through `DATABASE_URL`; SQLite fallback for local tests only (CI uses PostgreSQL via `TEST_DATABASE_URL`).
   - Argon2 primary password hasher, standard password validators.
   - DRF: `SessionAuthentication`, `IsAuthenticated` default, page-number pagination (20, max 100), JSON renderer, drf-spectacular schema at `/api/schema/`, Swagger UI at `/api/docs/`, ReDoc at `/api/redoc/`.
   - Cookie/security settings: HttpOnly session cookie, `SameSite=Lax`, CSRF trusted origins from env, CORS with credentials, production-only Secure cookies + HSTS + SSL redirect + explicit-host validation + fail-fast secret/host checks.
   - `apps.common`: public liveness `GET /api/health/`, DB readiness `GET /api/health/ready/`, JSON CSRF failure view, SPA index view for production, `PasswordChangeGateMiddleware` (inert until the custom user model exists; enforces FR-01 from Milestone 2), pagination class, DRF exception handler for Django `ValidationError`.
   - No models or migrations created — the custom user model will be created first in Milestone 2.
7. **Frontend foundation** (`src/frontend/`):
   - Vite + React 19 (JavaScript only, `.jsx`), React Router route shell, Bootstrap 5 CSS + custom design tokens (`theme.css`, `global.css`).
   - Axios instance with `withCredentials`, `csrftoken`/`X-CSRFToken` wiring, `/api` base URL, `fetchHealth`, `ensureCsrfCookie` helper.
   - Public layout with skip link, accessible heading hierarchy, responsive landing page that reports live API health, 404 page.
   - ESLint flat config, Vitest + React Testing Library setup, 5 tests.
8. **Docker assets**: multi-stage root `Dockerfile` (`frontend-build`, `backend-dev`, production `runtime` running as non-root `app` user with Gunicorn), `docker/entrypoint.sh` (collectstatic; migrations deliberately deferred until accounts.0001 exists), `docker-compose.yml` (PostgreSQL 16 on host port 5433, backend dev, Vite dev), `.dockerignore`.
9. **CI pipeline** (`.github/workflows/ci.yml`): triggers on push/PR to `main`; backend job with PostgreSQL 16 service (pip install, Ruff, Django check, pytest with coverage); frontend job (npm ci, lint, test, build); Docker job (production image build, no push).
10. **Repository hygiene**: `.gitignore`, `.env.example`, `.gitattributes`, `README.md`, `tests/README.md`.

## Files created or changed

- Root: `.gitignore`, `.gitattributes`, `.env.example`, `.dockerignore`, `Dockerfile`, `docker-compose.yml`, `README.md`, `docker/entrypoint.sh`
- `.github/workflows/ci.yml`
- `docs/architecture.md`, `docs/roadmap.md`, `docs/milestone-1-report.md`, `docs/requirements/conflict-register.md`, `docs/database/erd.md`, `docs/database/data-dictionary.md`
- `tests/README.md`
- `src/backend/`: `manage.py`, `pyproject.toml`, `conftest.py`, `requirements/{base,development,production}.txt`, `config/{__init__,urls,wsgi,asgi,env}.py`, `config/settings/{__init__,base,dev,prod,test}.py`, `apps/__init__.py`, `apps/common/{__init__,apps,views,serializers,urls,pagination,exceptions,middleware}.py`, `apps/common/tests/{__init__,test_health}.py`
- `src/frontend/`: `package.json`, `package-lock.json`, `vite.config.js`, `eslint.config.js`, `index.html`, `src/main.jsx`, `src/app/{App.jsx,App.test.jsx}`, `src/layouts/PublicLayout.jsx`, `src/features/system/{HomePage.jsx,HomePage.test.jsx,NotFoundPage.jsx}`, `src/services/api.js`, `src/styles/{theme.css,global.css}`, `src/test/setup.js`
- Source documents were **not** modified.

## Requirements addressed

- **NFR-02:** Argon2 configured; RBAC architecture and scoped access designed; auth enforcement lands in Milestone 2.
- **NFR-03:** ORM-only design; DRF serializers planned for all input; Django templates auto-escape; React escapes output by default.
- **NFR-04:** mobile-first Bootstrap/responsive base, system fonts, lightweight bundle (no chart libraries), reduced-motion support.
- **NFR-08:** env-based secrets, production HTTPS/cookie/HSTS settings, private media root design, backup plan documented.
- **NFR-06:** audit app schema/design finalized; logging implementation from Milestone 2.
- **Rule 15/16:** Gregorian storage documented; dual-date formatting design and utility scheduled.
- **Foundation for FR-01…FR-20:** module map, workflow state machines, constraints and transactions documented for incremental implementation.

## Verification executed (actual results)

Working directory for backend commands: `src/backend`, using `.venv` (Python 3.14.7).

| Check | Command | Actual result |
|---|---|---|
| Dependency install | `pip install -r src/backend/requirements/development.txt` | Installed Django 5.2.20, DRF 3.16.1, psycopg 3.3.11, drf-spectacular 0.30.0, django-cors-headers 4.9.0, pytest 9.2.0, pytest-django 4.14.0, ruff 0.17.8 |
| Backend lint | `ruff check .` | `All checks passed!` (exit 0) |
| Backend tests | `pytest -q` | `6 passed in 0.64s` (SQLite in-memory; 3 liveness/readiness/schema + 3 middleware gate tests) |
| Django check (dev) | `DJANGO_SETTINGS_MODULE=config.settings.dev DATABASE_URL=... python manage.py check` | `System check identified no issues (0 silenced).` |
| Frontend install | `npm install` | 236 packages installed (first attempt hit a transient `ECONNRESET`; retry succeeded) |
| Frontend lint | `npm run lint` | exit 0, no findings |
| Frontend tests | `npm test` | `Test Files 2 passed (2)`, `Tests 5 passed (5)` |
| Frontend build | `npm run build` | Vite 8.4.6 build succeeded; `dist/index.html`, CSS 234.05 kB (gzip 31.90 kB), JS 323.40 kB (gzip 105.28 kB) |

## Environment limitations (not failures)

- **Docker CLI/daemon is not installed on this development machine**, so `docker build` and `docker compose config/up` could not be executed locally. The workflow includes a `docker build` job; the Dockerfile and compose file have not yet been verified by an actual build.
- **Local PostgreSQL requires a password not available to this session**, so local pytest used the SQLite test fallback. The CI workflow runs the same tests with `TEST_DATABASE_URL` against PostgreSQL 16.
- The GitHub remote was inspected (`origin` configured pointing at `bekineox/Internship-Management-System-.git`), but no push/PR was performed from this session.

## Remaining issues / follow-ups

1. Verify Docker build in CI or on a machine with Docker; fix any build issues if reported.
2. Confirm `docs/requirements/conflict-register.md` validation items (A-01…A-20) with the course instructor/AMU stakeholders where possible; document answers.
3. Academic deliverables not yet written: SRS, use case/activity/sequence diagrams, Gantt chart, wireframes, test plan/report. These are scheduled per the roadmap.
4. Proposal PDF still says "No file uploads"; per conflict C-01 the implemented behavior follows FR-10/FR-17. Update proposal text only if the team reissues it.

## Recommended next step

**Milestone 2:** custom `accounts.User` (before first migration), profiles, session authentication endpoints, first-login password change, RBAC base permissions, UIL user management, coordinator-scoped creation of students/advisors, audit foundation, and tests (auth, first-login enforcement, role permissions, deactivation). Then update `docker/entrypoint.sh` and compose to run migrations.
