# Milestone 2 Report — Custom User Model, Session Auth, Roles, RBAC and Audit

Date: 2026-12-27
Branch: `feat/auth-rbac`

## What was implemented

### 1. Foundation models and migrations (custom user first)

| App | Models |
|---|---|
| `accounts` | `User` (custom `AUTH_USER_MODEL` with exactly five roles), `Student`, `Coordinator`, `Advisor`, `Supervisor` |
| `departments` | `Department`, `AcademicProgram` |
| `companies` | `Company` |
| `audit` | `AuditLog` (append-only) |
| `common` | Abstract `TimeStampedModel` |

- `accounts.User` extends `AbstractBaseUser` + `PermissionsMixin` with `username` (unique), `email` (unique), `full_name`, `role`, `is_active`, `is_staff`, `must_change_password`, `date_joined` and a custom `UserManager`. `REQUIRED_FIELDS = ["email", "full_name"]`.
- The five roles are exactly `STUDENT`, `COORDINATOR`, `UIL_ADMIN`, `ADVISOR`, `SUPERVISOR`; one role per account. Role and username are immutable after creation.
- Profiles are separate one-to-one tables (no nullable role-specific columns on `User`):
  - `Student` → `AcademicProgram` (department derived through the program, per conflict C-11), `student_number` (unique), `academic_year`, eligibility fields for Milestone 3.
  - `Coordinator` → `Department`.
  - `Advisor` → `Department`.
  - `Supervisor` → `Company`, `job_title`.
- `Company.name` has a case-insensitive unique constraint (`Lower("name")`) and active/industry and active/location indexes.
- `AuditLog` overrides `save()`/`delete()` to reject updates and deletions; `record_audit()` captures actor, actor role, action, entity, summary, metadata, client IP (first `X-Forwarded-For` entry or `REMOTE_ADDR`) and user agent.
- Migrations generated and applied on the test database: `departments.0001`, `companies.0001`, `accounts.0001`, `audit.0001`. `makemigrations --check --dry-run` reports no pending changes. The custom user migration exists before any persistent database is migrated (the Milestone 1 database was never migrated).

### 2. Session authentication API

| Method | Endpoint | Behaviour |
|---|---|---|
| GET | `/api/auth/csrf/` | Sets the readable `csrftoken` cookie (public) |
| POST | `/api/auth/login/` | Validates username/password via Django `authenticate`, enforces CSRF even for anonymous callers, starts the server-side session, returns the user profile, sets `Cache-Control: no-store`. No token/JWT is returned. Throttled by client IP **and** username (`LOGIN_RATE_LIMIT`, default `5/min`). Success and failure are audited. |
| POST | `/api/auth/logout/` | Requires authentication + CSRF; audits and flushes the session (204) |
| GET | `/api/auth/me/` | Returns the signed-in account with role profile summary (reachable while a password change is pending) |
| POST | `/api/auth/change-password/` | Requires current password, applies Django password validators, rejects reusing the current password, clears `must_change_password`, keeps the current session valid via `update_session_auth_hash`, audits the change |

Cookies and headers: `ims_sessionid` is `HttpOnly`, `SameSite=Lax`, `Secure` in production, 8-hour lifetime; CSRF failures return JSON `{"detail": ..., "code": "csrf_failed"}`.

### 3. First-login password gate (FR-01)

`apps.common.middleware.PasswordChangeGateMiddleware` is now active with the real `User` model. When `must_change_password` is true, every `/api/...` request returns `403` with `code: "password_change_required"` except `/api/auth/me/`, `/api/auth/change-password/`, `/api/auth/logout/`, `/api/auth/csrf/`, health checks, and schema/docs endpoints.

### 4. User management API and RBAC

Reusable DRF permissions live in `apps/common/permissions.py` (`RolePermission`, `IsStudent`, `IsCoordinator`, `IsUILAdmin`, `IsAdvisor`, `IsSupervisor`, `IsUILAdminOrCoordinator`).

| Method | Endpoint | Who |
|---|---|---|
| GET | `/api/users/` | UIL Admin (all accounts) and Coordinator (only `STUDENT`/`ADVISOR` accounts in their own department). Filters: `role`, `is_active`, `search`. Paginated. |
| POST | `/api/users/` | UIL Admin creates any role; Coordinator creates only `STUDENT` and `ADVISOR` accounts inside their own department. |
| GET | `/api/users/<id>/` | Within the caller's visible scope; out-of-scope accounts return 404 (no existence leak). |
| PATCH | `/api/users/<id>/` | Update `full_name`, `email`, `is_active`. Role and username changes are ignored. Self-deactivation is rejected (400). Deactivation immediately invalidates existing sessions and future logins. |
| POST | `/api/users/<id>/reset-password/` | UIL Admin only; issues a new one-time temporary password and re-arms the first-login gate. |

Account creation rules:

- Temporary passwords are 14 characters from `secrets`, guaranteed to contain upper-case, lower-case and digit characters, returned once in the `201` response with `Cache-Control: no-store`, and stored only as a hash. The new account has `must_change_password = true`.
- Username and email uniqueness are enforced case-insensitively (`username__iexact`, `email__iexact`) in addition to database uniqueness. Duplicate student numbers are rejected case-insensitively.
- Role-specific validation: student requires `student_number`, `program`, `academic_year`; coordinator/advisor require `department`; supervisor requires `company`; inactive program/department/company are rejected.
- Coordinator escalation attempts (creating another role, or a student/advisor linked to another department) return 403 before any account is created.
- All create/update/deactivate/reactivate/reset actions write an audit entry with actor and client context.

### 5. Admin and Docker updates

- Django admin registrations for `User` (add disabled; role/active/staff flags editable; password hash never shown), profiles, departments/programs, companies, and read-only `AuditLog`.
- `docker/entrypoint.sh` now runs `migrate --noinput` then `collectstatic --noinput`; `docker-compose.yml` backend command runs `migrate --noinput` before `runserver` because the custom user migration now exists.
- `conftest.py` provides reusable fixtures for departments, programs, companies, users/profiles, and a CSRF-enforcing API client.

## Files created or changed

- Backend apps: `apps/common/{models,permissions}.py`, `apps/common/middleware.py` (docstring),
  `apps/accounts/{__init__,apps,models,selectors,throttles,services,serializers,views,urls,admin}.py`,
  `apps/accounts/migrations/0001_initial.py`,
  `apps/departments/{__init__,apps,models,admin}.py`, `apps/departments/migrations/0001_initial.py`,
  `apps/companies/{__init__,apps,models,admin}.py`, `apps/companies/migrations/0001_initial.py`,
  `apps/audit/{__init__,apps,models,services,admin}.py`, `apps/audit/migrations/0001_initial.py`
- Backend config: `config/settings/base.py` (local apps, `AUTH_USER_MODEL`, cache), `config/settings/test.py` (cache, throttle default), `config/urls.py` (auth and user routes)
- Backend tests: `conftest.py`, `apps/accounts/tests/{__init__,helpers,test_auth,test_user_management,test_models}.py`
- Docker: `docker/entrypoint.sh`, `docker-compose.yml`
- Docs: `docs/milestone-2-report.md`, `docs/roadmap.md`, `README.md`
- No frontend source changes were required for this milestone (the Axios client already sends credentials and the CSRF header). No models were changed after `accounts.0001` was generated.

## Requirements addressed

- **FR-01 (account and first-login security):** custom accounts with one-time temporary passwords and forced password change before any business action.
- **FR-02 (RBAC):** five roles modeled on the user; role permissions on views; ownership/department checks in `selectors.py`, `services.py` and `permissions.py`; Coordinator cannot manage accounts outside their department or create privileged roles.
- **NFR-02 (security):** Argon2 primary hasher (verified with override test), session cookie flags, CSRF enforcement on login and unsafe endpoints, login throttling per IP and username, audit of login/logout/failures/account changes.
- **NFR-06 (auditability):** immutable `AuditLog` with actor, role, action, entity, metadata, IP and user agent.
- **Data design (`docs/database/data-dictionary.md`):** `User`, profiles, `Department`, `AcademicProgram`, `Company`, `AuditLog` schema implemented as designed; later milestone tables remain for M3+.

## Verification executed (actual results)

Working directory: `src/backend`, interpreter `.venv` (Python 3.14.7), test settings `config.settings.test` (SQLite in-memory unless `TEST_DATABASE_URL` is set).

| Check | Command | Actual result |
|---|---|---|
| Backend lint | `ruff check .` | `All checks passed!` (exit 0) |
| Backend tests | `python -m pytest -q` | `48 passed in 2.12s` (exit 0) |
| Django check | `python manage.py check --settings=config.settings.test` | `System check identified no issues (0 silenced).` |
| Migration drift | `python manage.py makemigrations --check --dry-run --settings=config.settings.test` | `No changes detected` |
| OpenAPI schema | `python manage.py spectacular --validate --settings=config.settings.test --file ...` | exit 0, no warnings, 0 errors |
| Migration apply | `python manage.py migrate --settings=config.settings.test` | applied `accounts.0001_initial` and all dependencies cleanly |

Test breakdown (48): 6 shared health/schema/gate tests (Milestone 1), 12 auth tests, 10 model/hashing/audit/constraint tests, 20 user-management tests (parametrized role and scope cases included).

Key behaviours proven by tests:

- Login sets an `HttpOnly` session cookie, returns no token/password fields, audits success and failure; wrong credentials, unknown user, inactive account and missing CSRF token are rejected.
- Login throttling returns 429 after the configured rate.
- First-login gate blocks `/api/users/` with `password_change_required` until the temporary password is replaced, then allows it.
- Password change validates current password, strength and non-reuse, keeps the session, and allows login only with the new password.
- UIL Admin creates all four profile roles; Coordinator creates own-department students/advisors and is blocked from privileged roles/other departments; students/advisors/supervisors get 403 on user APIs.
- Listing scope: Coordinator sees only own-department students/advisors; UIL sees all 8 fixture accounts; out-of-scope detail/update return 404.
- Deactivation invalidates an existing session and future logins; reactivation restores login; self-deactivation is rejected; UIL-issued temporary password re-arms the first-login gate.
- Argon2 hash format when Argon2 is enabled; audit entries reject update/delete at model level; company names are unique case-insensitively.

## Environment limitations (unchanged from Milestone 1)

- Docker CLI is not installed on this machine, so the updated entrypoint/compose files were not executed locally; the CI `docker` job builds the production image and the backend job runs the suite against PostgreSQL 16 when pushed.
- Local tests used the SQLite fallback because the local PostgreSQL password is unknown; PostgreSQL-specific behaviour will be exercised by CI via `TEST_DATABASE_URL`.
- Nothing has been pushed to GitHub from this session; `feat/auth-rbac` is committed locally and stacked on `feat/milestone-1-foundation`.

## Remaining issues / follow-ups

1. Login throttling uses `LocMemCache` by default; configure a shared cache (e.g., Redis/Memcached) in production so limits apply across Gunicorn workers (documented in `base.py`).
2. Frontend login/change-password screens and auth context are scheduled for Milestone 8; the API and CSRF/credential wiring are ready. Until then the endpoints are usable through Swagger UI/browser session.
3. Confirm open assumptions in `docs/requirements/conflict-register.md` (e.g., temporary password policy, single role per account) with stakeholders.
4. Passwords do not yet expire or lock accounts after repeated failures beyond the rate limit; lockout messaging can be added if stakeholders require it.

## Recommended next step

**Milestone 3 — Master Data and Eligibility:** UIL-managed departments/programs/companies CRUD, company registry views, internship positions/opportunities with slot management, coordinator eligibility verification (`PENDING → ELIGIBLE/INELIGIBLE` with reason and audit), advisor assignment groundwork, and their tests and OpenAPI documentation.
