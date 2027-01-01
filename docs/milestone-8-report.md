# Milestone 8 Report — Frontend Integration, Reporting and Dashboards

Date: 2026-12-29
Branch: `feat/frontend-integration` (branched from `main` at `968cd93`, merge of Milestone 7 PR [#17](https://github.com/bekineox/Internship-Management-System-/pull/17))
GitHub Issue / PR: Issue [#18](https://github.com/bekineox/Internship-Management-System-/issues/18); PR [#19](https://github.com/bekineox/Internship-Management-System-/pull/19)
Merge status: **Merged** into `main` at merge commit `df66ca6` on 2026-12-29 (Issue #18 closed)

## Prerequisite check — Milestone 7 closeout (Part A)

- PR [#17](https://github.com/bekineox/Internship-Management-System-/pull/17) (`feat/defenses-grading`, latest branch commit `7b082a1`) was already merged into `main` at commit `968cd93` (`Merge pull request #17 from bekineox/feat/defenses-grading`).
- `git show --stat 968cd93` confirmed the 59 files match the documented Milestone 7 scope in `docs/milestone-7-report.md` (new `defenses` and `grading` apps, `PlacementChangeRequest`, `CompletionCertificate`, `Document.change_request`, OpenAPI enum overrides, docs, and 30 backend tests).
- The new feature branch `feat/frontend-integration` was already checked out from `main` (`968cd93`). No new Milestone 8 work was placed on `feat/defenses-grading`.

## What was implemented

All screens use the confirmed stack only: **React 19 (JavaScript only, no `.ts`/`.tsx`), Vite 8, React Router 7, Axios, Bootstrap 5 CSS + design tokens (no Bootstrap JS), and React Context**. Authentication uses Django HTTP-only server-side sessions (`ims_sessionid`) with CSRF cookie echoing (`csrftoken` → `X-CSRFToken`); no JWTs or tokens are stored in `localStorage`.

### 1. API client, auth context, guards, and shared UI

- **`src/frontend/src/services/api.js`**: Axios client (`withCredentials: true`, `xsrfCookieName: 'csrftoken'`, `xsrfHeaderName: 'X-CSRFToken'`, plus request interceptor for unsafe methods), `403 password_change_required` response interceptor hook, `getApiErrorMessage` / `getFieldErrors` DRF error unpackers, `downloadProtectedDocument` (authenticated blob streaming via `GET /api/documents/<id>/download/`), `cleanParams`, and `fetchAllPages` (up to 2,000 rows with explicit truncation flag).
- **`src/frontend/src/services/authService.js`**: `fetchCurrentUser`, `loginWithSession` (fetches CSRF cookie first), `logoutSession`, `changeOwnPassword`.
- **`src/frontend/src/services/imsApi.js`**: typed-by-convention thin JS API wrappers for placements, advisor assignments, report deadlines, endorsement/cancellation, log entries/feedback, attendance/classification, supervisor log summaries, mid-term evaluations, evaluation criteria, supervisor evaluations, final reports/late acknowledgement, defenses, final grades, company change requests, notifications, and count lookups (`students`, `applications`, `positions`, `users`).
- **`src/frontend/src/auth/{authContext.js,useAuth.js,AuthProvider.jsx,RouteGuards.jsx}`**: React Context holding session user and live unread notification count in memory only; `ProtectedRoute` redirects unauthenticated users to `/login` and `must_change_password` users to `/change-password`; `RoleRoute` displays an accessible permission-denied screen for unauthorized roles (UX only; backend remains authoritative).
- **`src/frontend/src/components/UiPrimitives.jsx`**: `PageHeader`, `StatusBadge`, `LoadingState`, `EmptyState`, `ErrorAlert`, `SuccessAlert`, `FieldError`, `Pagination`, `StatCard`, and `DocumentDownloadButton`.
- **`src/frontend/src/utils/{constants.js,format.js}`**: role labels, status tone mappings, notification category → route mapping with open-redirect protection (`resolveNotificationLink`), `Africa/Addis_Ababa` date/time formatting, `toAddisIsoString` (`+03:00` explicit offset for `datetime-local`), `formatBytes`, `formatDecimal`, and formula-injection-safe CSV export (`csvEscape`, `downloadCsv`).
- **`src/frontend/src/hooks/usePlacementOptions.js`**: shared paginated loader for scoped placement selectors.
- **`src/frontend/src/layouts/{PublicLayout.jsx,AppLayout.jsx}`** and **`src/frontend/src/styles/{theme.css,global.css}`**: responsive academic workspace shell with mobile collapsible navigation (pure React state, no Bootstrap JS), live unread inbox badge, role/scope subtitle, focus rings, and reduced-motion support.

### 2. Auth screens and role-specific dashboards / reporting

| Route | Component | Roles / capabilities |
|---|---|---|
| `/` | `HomePage` | Public landing page with live backend health status and sign-in CTA |
| `/login` | `LoginPage` | Session + CSRF sign-in, inline errors, FR-01 temporary-password redirect |
| `/change-password` | `ChangePasswordPage` | Forced first-login (`must_change_password`) and voluntary password change keeping session active |
| `/dashboard` | `DashboardPage` | Live `Promise.allSettled` API counts tailored per role (`STUDENT`, `COORDINATOR`, `ADVISOR`, `SUPERVISOR`, `UIL_ADMIN`); Student progress & certificate download card; Coordinator and UIL Admin CSV exports (`placements` and `grades`, timestamped, formula-safe, A-18) |
| `/notifications` | `NotificationsPage` | Own inbox with `is_read` and `category` filters (all 11 categories), mark-one/mark-all read updating topbar badge, safe deep-links for `DEFENSE`, `GRADE`, `CERTIFICATE`, `PLACEMENT`, etc. |

### 3. Milestone 5–7 workflow screens

| Route | Component | Backend APIs integrated |
|---|---|---|
| `/placements` | `PlacementsPage` | `GET /api/placements/` (status/search filters, pagination, absence alert badge, Coordinator/UIL CSV export) |
| `/placements/:id` | `PlacementDetailPage` | `GET /api/placements/<id>/`, `GET /api/placements/<id>/advisor-assignments/`, `POST /api/placements/<id>/advisor/` (loads active department advisors via `GET /api/users/?role=ADVISOR&is_active=true` and submits advisor profile ID), `PATCH /api/placements/<id>/report-deadline/`, `POST /api/placements/<id>/endorse/` (UIL Admin), `POST /api/placements/<id>/cancel/` (Coordinator) |
| `/logbooks` | `LogbooksPage` | `GET/POST /api/log-entries/`, `PATCH /api/log-entries/<id>/`, `POST /api/log-entries/<id>/feedback/` (active Advisor), `GET/POST /api/attendance/`, `PATCH /api/attendance/<id>/`, `POST /api/attendance/<id>/classify/` (Advisor/Coordinator); tabs + filters |
| `/supervisor/log-summary` | `SupervisorLogSummaryPage` | `GET /api/supervisor/log-summary/` (Supervisor-only read-only log entries, counts, total hours, latest entry date) |
| `/evaluations` | `EvaluationsPage` | Role-scoped tabs: `GET/POST /api/midterm-evaluations/` (Advisor create); `GET/POST /api/supervisor-evaluations/`, `PATCH /api/supervisor-evaluations/<id>/`, `POST /api/supervisor-evaluations/<id>/submit/` (Supervisor draft/edit/lock, read-only submitted breakdown + score sum for permitted roles); `GET/POST /api/evaluation-criteria/`, `PATCH /api/evaluation-criteria/<id>/` (UIL Admin CRUD, deactivate via `is_active`) |
| `/reports` | `FinalReportsPage` | `POST /api/placements/<id>/final-report/` (Student PDF-only multipart upload), `GET /api/final-reports/` (filters `placement`, `is_late`, `acknowledged`), `POST /api/final-reports/<id>/acknowledge-late/` (Coordinator optional note), protected PDF download |
| `/defenses` | `DefensesPage` | `GET /api/defenses/`, `POST /api/placements/<id>/defenses/` (Coordinator, `Africa/Addis_Ababa` `+03:00` serialization), `POST /api/defenses/<id>/complete/` (`PASSED`/`FAILED`, optional notes replacement), `POST /api/defenses/<id>/cancel/` (optional reason), immutable attempt history |
| `/grades` | `GradesPage` | `GET /api/final-grades/`, `POST /api/placements/<id>/final-grade/provisional/` (Coordinator or active Advisor with required reason), `POST /api/placements/<id>/final-grade/propose/` (active Advisor), `POST /api/placements/<id>/final-grade/finalize/` (Coordinator atomic completion + certificate issuance), prerequisite error display, CSV export, protected completion certificate PDF download |
| `/change-requests` | `ChangeRequestsPage` | `GET /api/change-requests/`, `POST /api/placements/<id>/change-requests/` (Student multipart with appeal PDF/JPG/PNG; loads active positions and filters out same-company/inactive/full targets), `POST /api/change-requests/<id>/withdraw/`, `POST /api/change-requests/<id>/coordinator-decision/` (note required on reject), `POST /api/change-requests/<id>/uil-decision/` (note required on reject), decision timeline, protected appeal document download |

### 4. Backend changes

- **None.** All required M5–M7 capabilities already existed in the DRF backend. No models, views, serializers, settings, or migrations were modified.

## Files created or changed

- Updated: `src/frontend/src/styles/theme.css`, `src/frontend/src/styles/global.css`, `src/frontend/src/services/api.js`, `src/frontend/src/layouts/PublicLayout.jsx`, `src/frontend/src/features/system/HomePage.jsx`, `src/frontend/src/app/App.jsx`.
- Added services/auth/hooks/utils/components: `src/frontend/src/services/{authService,imsApi}.js`, `src/frontend/src/auth/{authContext,useAuth}.js`, `src/frontend/src/auth/{AuthProvider,RouteGuards}.jsx`, `src/frontend/src/hooks/usePlacementOptions.js`, `src/frontend/src/utils/{constants,format}.js`, `src/frontend/src/components/UiPrimitives.jsx`, `src/frontend/src/layouts/AppLayout.jsx`.
- Added feature pages: `src/frontend/src/features/auth/{LoginPage,ChangePasswordPage}.jsx`, `src/frontend/src/features/dashboard/DashboardPage.jsx`, `src/frontend/src/features/placements/{PlacementsPage,PlacementDetailPage}.jsx`, `src/frontend/src/features/logbooks/{LogbooksPage,SupervisorLogSummaryPage}.jsx`, `src/frontend/src/features/evaluations/EvaluationsPage.jsx`, `src/frontend/src/features/reports/FinalReportsPage.jsx`, `src/frontend/src/features/defenses/DefensesPage.jsx`, `src/frontend/src/features/grading/GradesPage.jsx`, `src/frontend/src/features/changeRequests/ChangeRequestsPage.jsx`, `src/frontend/src/features/notifications/NotificationsPage.jsx`.
- Added/updated tests: `src/frontend/src/test/testUtils.jsx`, `src/frontend/src/app/App.test.jsx`, `src/frontend/src/features/system/HomePage.test.jsx`, `src/frontend/src/features/auth/LoginPage.test.jsx`, `src/frontend/src/features/dashboard/DashboardPage.test.jsx`, `src/frontend/src/features/placements/PlacementDetailPage.test.jsx`, `src/frontend/src/features/logbooks/LogbooksPage.test.jsx`, `src/frontend/src/features/evaluations/EvaluationsPage.test.jsx`, `src/frontend/src/features/reports/FinalReportsPage.test.jsx`, `src/frontend/src/features/defenses/DefensesPage.test.jsx`, `src/frontend/src/features/grading/GradesPage.test.jsx`, `src/frontend/src/features/changeRequests/ChangeRequestsPage.test.jsx`, `src/frontend/src/features/notifications/NotificationsPage.test.jsx`, `src/frontend/src/utils/format.test.js`.
- Updated docs: `docs/roadmap.md`, `docs/milestone-8-report.md`.
- Untouched: both original source documents at repo root, `src/backend/`, `Dockerfile`, `docker-compose.yml`, `.github/workflows/ci.yml`.

## Verification executed (actual results)

### Frontend (`src/frontend`, Node v24.22.3, npm 11.19.1)

| Check | Command | Actual result |
|---|---|---|
| Lint | `npm run lint` | exit 0 (0 errors, 0 warnings; React 19 `react-hooks/set-state-in-effect` clean) |
| Unit / component tests | `npm test` | `Test Files 13 passed (13)`, `Tests 32 passed (32)` (exit 0; ~6.40 s) |
| Production build | `npm run build` | `dist/index.html 0.62 kB`, `dist/assets/index-CnHxtvx2.css 236.74 kB`, `dist/assets/index-DIr_KoNQ.js 467.92 kB` (exit 0; built in 1.51 s) |

### Backend sanity checks (`src/backend`, `.venv`, settings `config.settings.test`)

| Check | Command | Actual result |
|---|---|---|
| Backend lint | `.venv/bin/ruff check .` | `All checks passed!` (exit 0) |
| Django check | `.venv/bin/python manage.py check --settings=config.settings.test` | `System check identified no issues (0 silenced).` |
| Migration drift | `.venv/bin/python manage.py makemigrations --check --dry-run --settings=config.settings.test` | `No changes detected` |
| OpenAPI schema | `.venv/bin/python manage.py spectacular --validate --settings=config.settings.test --file /tmp/amu-ims-schema-verify.yaml` | exit 0, no warnings/errors |

Test breakdown (**32 tests across 13 files**):

| Test file | Tests | Highlights |
|---|---|---|
| `src/app/App.test.jsx` | 5 | Landing page, 404 route, anonymous redirect to `/login`, forced `must_change_password` redirect to `/change-password`, Supervisor `403` guard on `/defenses` |
| `src/features/system/HomePage.test.jsx` | 3 | Service online, unreachable fallback, re-check button |
| `src/features/auth/LoginPage.test.jsx` | 4 | Session login → `/dashboard`, first-login temporary password redirect, invalid credential error alert, password mismatch block |
| `src/features/dashboard/DashboardPage.test.jsx` | 2 | Student progress summary + certificate download button; Coordinator queue metrics + CSV export |
| `src/features/placements/PlacementDetailPage.test.jsx` | 1 | Coordinator advisor reassignment using advisor profile ID + report deadline update |
| `src/features/logbooks/LogbooksPage.test.jsx` | 3 | Student log entry creation + Advisor feedback posting; Coordinator absence classification; Supervisor read-only log summary |
| `src/features/evaluations/EvaluationsPage.test.jsx` | 3 | Advisor mid-term check-in creation; Supervisor evaluation draft submit & lock + score sum; UIL Admin criterion creation |
| `src/features/reports/FinalReportsPage.test.jsx` | 2 | Student PDF-only upload + late notice; Coordinator late acknowledgement with note |
| `src/features/defenses/DefensesPage.test.jsx` | 1 | Coordinator schedule (`+03:00` offset), record `PASSED` outcome, cancel with reason |
| `src/features/grading/GradesPage.test.jsx` | 2 | Coordinator provisional grade + finalize proposed grade with certificate number; Advisor prerequisite error display |
| `src/features/changeRequests/ChangeRequestsPage.test.jsx` | 2 | Student excludes same-company targets, submits multipart appeal, withdraws; Coordinator reject-note guard, approve → UIL, UIL approve |
| `src/features/notifications/NotificationsPage.test.jsx` | 1 | Mapped `DEFENSE` link, mark one read, mark all read, unread badge sync |
| `src/utils/format.test.js` | 3 | CSV formula-injection escaping, `Africa/Addis_Ababa` ISO serialization, notification category mapping & open-redirect blocking |

### CI verification (GitHub Actions)

Workflow run [`52534681089`](https://github.com/bekineox/Internship-Management-System-/actions/runs/52534681089) on `5a0c56d` (PR [#19](https://github.com/bekineox/Internship-Management-System-/pull/19)) completed with conclusion **success**:

| Job | Result | Duration | URL |
|---|---|---|---|
| Backend (PostgreSQL 16 + Ruff + Django check + OpenAPI validation + pytest coverage) | success | 1m31s | [job 162536774124](https://github.com/bekineox/Internship-Management-System-/actions/runs/52534681089/job/162536774124) |
| Frontend (`npm ci`, lint, tests, build) | success | 18s | [job 162536774591](https://github.com/bekineox/Internship-Management-System-/actions/runs/52534681089/job/162536774591) |
| Docker (production image build, no push) | success | 45s | [job 162537760344](https://github.com/bekineox/Internship-Management-System-/actions/runs/52534681089/job/162537760344) |

A docs-only commit recording these results follows on `feat/frontend-integration` and is verified by the same CI workflow.

Post-merge `main` workflow run [`52544752261`](https://github.com/bekineox/Internship-Management-System-/actions/runs/52544752261) on merge commit `df66ca6` completed with conclusion **success** across the Backend, Frontend and Docker jobs.

Current local re-verification on the synced docs branch confirms the documented state: backend `ruff` clean, `pytest` 245 passed with 98% app coverage (13118 statements, 299 missed), Django check and migration drift clean, OpenAPI validation clean; frontend lint clean, 32 tests passed across 13 files, production build succeeded.

## Environment limitations

- Local HTTPS `git push` had no stored credential helper configured, so `feat/frontend-integration` commits were pushed through the authenticated GitHub plugin (`gh api` Git Data API), preserving the 4 logical commits on top of `968cd93`.
- Local verification ran `npm run lint`, `npm test`, and `npm run build` against the existing `node_modules` directory (matching `package-lock.json`); CI verified `npm ci --no-audit --no-fund`.
- `pytest` on PostgreSQL 16 was not re-run locally because `src/backend/` is unchanged and no PostgreSQL password is available locally; CI verified PostgreSQL 16 in job `162536774124`.
- No live browser E2E run against a running Django + PostgreSQL stack was performed in this session; full integration/system testing is tracked for Milestone 9.
- Project Board status updates remain manual because the connected GitHub token does not include `project` scope.

## Remaining issues / follow-ups

1. **Peer review & merge (completed):** PR [#19](https://github.com/bekineox/Internship-Management-System-/pull/19) (closing Issue [#18](https://github.com/bekineox/Internship-Management-System-/issues/18)) was reviewed and merged into `main` at `df66ca6` on 2026-12-29; post-merge CI run `52544752261` passed. Move the Project Board card for Issue #18 to `Done` manually (token lacks `project` scope).
2. **Audit log viewer/export (NFR-06):** no `/api/audit/` REST endpoint exists on the backend yet (only Django Admin). If in-app UIL Admin audit log viewing/export is required, add it with a docs-first decision in a follow-up milestone.
3. **M2–M4 management screens:** user management, master data CRUD (departments, programs, companies), positions browser, student eligibility verification, and application review remain available via the API / Django Admin and can be surfaced in the SPA in a follow-up PR if needed for the Milestone 10 demo.
4. **Stakeholder validation:** all assumptions documented in `docs/requirements/conflict-register.md` (especially A-02, A-03, A-14, A-18, A-42…A-45) remain pending AMU confirmation; certificate PDFs retain explicit placeholder banners.
5. **Test coverage expansion (Milestone 9):** add Playwright/live E2E system tests against PostgreSQL 16 + Django + built React SPA, security review, and performance checks.
