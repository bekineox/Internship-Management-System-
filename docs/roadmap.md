# Implementation Plan and Milestones

Development follows the ten milestones from the project brief, one at a time. A milestone is complete only when its acceptance criteria are verified with executed commands and the results are recorded in the milestone report.

## Milestone status

| # | Milestone | Status |
|---|---|---|
| 1 | Architecture, repository setup, database design, Docker, CI foundation | **In progress (this change set)** |
| 2 | Custom user model, session auth, five roles, RBAC | Planned |
| 3 | Departments, students, companies, opportunities, eligibility | Planned |
| 4 | Applications, coordinator approvals, official letters, placement confirmation | Planned |
| 5 | Advisor assignment, logbooks, attendance, absence monitoring, notifications | Planned |
| 6 | Supervisor evaluations, advisor feedback, final reports, documents | Planned |
| 7 | Defense scheduling, final grading, completion certificates | Planned |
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

## Milestone 2 — planned scope (next)

- `accounts.User` custom user model (`AUTH_USER_MODEL`) with five roles, manager, admin registration; initial migration created **before** any `migrate`.
- Profile models (`Student`, `Coordinator`, `Advisor`, `Supervisor`) and minimal `Department`/`AcademicProgram`/`Company` FKs required by profiles — schema finalized in earlier migrations where dependencies require it.
- Session login/logout/CSRF/me/change-password endpoints; `must_change_password` enforcement; login throttling and lockout messaging.
- RBAC permission base classes, role/profile serializers, UIL-Admin user management and Coordinator department user creation (students/advisors only).
- Audit logging foundation for authentication and account events.
- Tests: authentication, first-login enforcement, role permissions, account deactivation, coordinator scope escalation attempts, Argon2 hash verification.
