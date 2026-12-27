# Implementation Plan and Milestones

Development follows the ten milestones from the project brief, one at a time. A milestone is complete only when its acceptance criteria are verified with executed commands and the results are recorded in the milestone report.

## Milestone status

| # | Milestone | Status |
|---|---|---|
| 1 | Architecture, repository setup, database design, Docker, CI foundation | **Complete** (verified, see milestone 1 report) |
| 2 | Custom user model, session auth, five roles, RBAC | **Complete** (verified, see milestone 2 report) |
| 3 | Departments, students, companies, opportunities, eligibility | **Complete** (verified, see milestone 3 report) |
| 4 | Applications, coordinator approvals, official letters, placement confirmation | **Next** |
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

## Milestone 2 — delivered scope (verified)

- `accounts.User` custom user model (`AUTH_USER_MODEL`) with exactly five roles, manager, admin registration; initial migration created before any persistent `migrate`.
- Profile models (`Student`, `Coordinator`, `Advisor`, `Supervisor`) with `Department`, `AcademicProgram`, `Company` dependencies.
- Session endpoints: CSRF cookie, login (CSRF enforced, throttled per IP and username), logout, me, change-password (keeps session).
- `must_change_password` gate middleware (FR-01) blocking business endpoints until a temporary password is replaced.
- RBAC permission classes; UIL Admin user management for all roles; Coordinator-scoped creation/listing/editing of own-department students and advisors; UIL-only password resets; role/username immutability; deactivation ends sessions.
- Immutable `AuditLog` and audit events for login, failed login, logout, password change/reset, and account create/update/deactivate/reactivate.
- Docker entrypoint and compose run migrations now that the custom user migration exists.
- Tests: 48 backend tests covering the above; verification details in `docs/milestone-2-report.md`.

## Milestone 3 — delivered scope (verified)

- Master data APIs for departments and academic programs (UIL Admin writes; Coordinators/Advisors read only their own department; case-insensitive uniqueness; program department immutable; deactivation does not cascade; audit on create/update).
- Host-organization APIs (UIL Admin writes; Coordinators/Advisors read all, Students read active companies only, Supervisors read their own company; case-insensitive unique name; deactivation never cascades; audit on create/update).
- Internship positions/opportunities with slots, optional `application_deadline` (A-21; enforced in M4), `ACTIVE`/`RETIRED` lifecycle actions, immutable company/status on PATCH, reserved/available slot fields, audit events for create/update/retire/activate, and role-scoped student search/filter/detail (FR-05, FR-06).
- Coordinator eligibility verification (`PENDING → ELIGIBLE/INELIGIBLE` with note requirements, verifier/timestamp metadata, row lock, audit with reclassification metadata, and an in-app notification to the student on every status change; A-01, A-23).
- In-app notification model, dedupe service, own-inbox API with read/read-all actions and filters (A-19).
- Supervisor company/job-title rebinding through the existing UIL user-management PATCH endpoint, with inactive-company and role checks and audit metadata.
- Database CHECK constraints for `Position` and `Student.eligibility_status` plus the notification partial unique dedupe constraint; verified locally on SQLite and in CI on PostgreSQL 16.
- OpenAPI documentation for all 16 new paths (`spectacular --validate` clean); 76 new backend tests (124 total, 97% app coverage); assumptions A-21/A-22/A-23 recorded in the conflict register; verification details in `docs/milestone-3-report.md`.

## Milestone 4 — next scope

- Student applications (FR-07) against active positions of active companies, enforcing `application_deadline`, slot availability, one active application per position, one approved/placed internship per student, and eligibility.
- Department Coordinator review/approve/reject (FR-08) with reserved-slot locking, auto-cancellation of other pending applications on official placement, and notifications/audit.
- Official request letters, scanned company acceptance letters, and placement confirmation (C-04, A-22 follow-ups).
- Replace the Milestone 3 `reserved_slots_for` fallback with the real `Application` model query and keep position slot guards transactionally consistent.
- Tests, OpenAPI documentation, and PostgreSQL verification in CI.
