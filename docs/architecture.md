# System Architecture — AMU Internship Management System

> Status: **Milestone 1 baseline, extended through Milestone 8**. This document records the confirmed stack and architectural decisions. It is extended as each module is implemented (documents/downloads in Milestone 4; advisor assignment, logbooks, attendance, absence monitoring and mid-term check-ins in Milestone 5; evaluation criteria, supervisor evaluations, final reports, late acknowledgement and missing-evaluation alerts in Milestone 6; defense scheduling/outcome, final grading, placement completion/certificates and company change requests in Milestone 7; React session/CSRF auth integration, role-aware shell, dashboards/reporting and M5–M7 workflow screens in Milestone 8; see `docs/milestone-4-report.md` through `docs/milestone-8-report.md`).

## 1. Confirmed technology stack

| Layer | Technology | Notes |
|---|---|---|
| Presentation | React (JavaScript, ES6+), Vite, React Router, Axios, Bootstrap 5 + CSS design tokens | **No TypeScript, no `.ts`/`.tsx` files.** React Context API holds authentication state. |
| Application | Python, Django 5.2 LTS, Django REST Framework | Session authentication (no JWT, no access/refresh tokens). |
| Auth | Django server-side sessions, HttpOnly session cookie, CSRF protection, Argon2 password hashing | No credentials or tokens in `localStorage`. |
| Data | PostgreSQL 16+, Django ORM, Django migrations | 3NF relational design. |
| Documents | ReportLab (PDF generation), private media storage, authenticated downloads | Official letters, certificates, and uploaded documents. |
| Infrastructure | Docker, Docker Compose, Git, GitHub, GitHub Actions | Production image serves the built React app through Django/WhiteNoise. |
| API docs | OpenAPI 3 via `drf-spectacular` + Swagger UI | `/api/schema/`, `/api/docs/`. |
| Testing | pytest, pytest-django, DRF APIClient, Vitest, React Testing Library | Backend tests run against PostgreSQL in CI. |

Source documents:

- `Project Proposal AMU Internship Management System.pdf` (dated Dec 24, 2026)
- `Internship_Management_System_Research_and_Requirements.docx` (FR-01…FR-20, NFR-01…NFR-08, RBAC matrix, edge cases)

## 2. Architectural style

**Modular monolith, three-tier architecture.** No microservices.

```
React SPA  ──HTTPS/JSON──▶  Django REST API  ──Django ORM──▶  PostgreSQL
(presentation)              (application)                    (data)
```

### Backend request flow

```
URL Router → View / Controller → Serializer → Permission Layer → Service Layer → Django ORM → PostgreSQL
                                                      │
                                                      └── Selectors for complex read queries
```

Rules:

- **Views are thin.** They validate input through serializers, call a service, and return the result.
- **Services own every workflow transition and multi-record write.** They run inside `transaction.atomic()` and are the only place business state changes. `PATCH /status/` endpoints do not exist.
- **Selectors own complex reads and role scoping.** Every list/detail queryset is filtered by the requesting user's role and relationship before it reaches a view.
- **Permissions are enforced on the backend.** Role checks live in DRF permission classes; object-level checks (department, ownership, active advisor assignment, company membership) are repeated inside services so a workflow cannot be triggered by an unauthorized caller even if a route is misconfigured.
- **Validators** hold reusable field/file validation (uploads, dates, cross-field rules).
- **Audit** is written inside the same database transaction as the action it records.

### Django applications

| App | Responsibility | Primary requirements |
|---|---|---|
| `accounts` | Custom `User`, role profiles, authentication, password change, user management | FR-01, FR-02, FR-03 |
| `departments` | Departments and academic programs | FR-03, department scoping |
| `students` | Student profile and eligibility verification | Eligibility workflow, edge cases |
| `companies` | Host organization master data | FR-04 |
| `opportunities` | Internship positions and slot availability | FR-05, FR-06, rule 3 |
| `applications` | Applications, coordinator decisions, acceptance letters | FR-07, FR-08, FR-10 |
| `placements` | Placement verification, cancellation, advisor assignment history, company-change appeals | FR-10, placement rules 4–8 |
| `logbooks` | Log entries, feedback, attendance, absence monitoring | FR-11, FR-12, FR-13, FR-15 |
| `evaluations` | Mid-term evaluations, supervisor evaluation form and criteria | FR-13, FR-14, FR-16 |
| `documents` | Protected file storage, request letters, certificates, downloads | FR-09, FR-10, FR-17, FR-20, NFR-08 |
| `reports` | Final internship report submissions and late flags | FR-17 |
| `defenses` | Defense scheduling and outcome records | FR-18 |
| `grading` | Provisional and final grades, certificate issuance trigger | FR-19, FR-20 |
| `notifications` | In-app notifications | FR-13, FR-15, missing-evaluation alerts |
| `audit` | Immutable audit trail and CSV export | NFR-06 |
| `common` | Shared utilities: Ethiopian/Gregorian dates, pagination, exception handling, base models | Rule 15, 16, NFR-07 |

Each app only creates files it needs (`models.py`, `serializers.py`, `views.py`, `urls.py`, `permissions.py`, `services.py`, `selectors.py`, `validators.py`, `tests/`). Empty placeholder layers are not created.

### React organization

```
src/frontend/src/
  app/          # App root (providers) and router.jsx route table
  auth/         # AuthContext/useAuth, AuthProvider, ProtectedRoute/RoleRoute guards
  components/   # Shared, domain-agnostic UI (public surface: components/index.js)
    ui/         # Primitives: PageHeader, StatusBadge, alerts, states, StatCard, download button
    data/       # Composed shared widgets: Pagination
  layouts/      # PublicLayout and role-aware AppLayout shell
  features/     # One folder per backend domain: auth, system, dashboard, placements,
                # logbooks, evaluations, reports, defenses, grading, changeRequests, notifications
    dashboard/  # DashboardPage (thin role router), useDashboardData/useDashboardExport hooks,
                # components/{Student,Advisor,Coordinator,UilAdmin,Supervisor}Dashboard + shared parts
  services/     # Axios client/CSRF handling, authService, imsApi API modules
  hooks/        # Shared hooks (usePlacementOptions)
  utils/        # Role/status constants, date formatting, safe CSV export/link routing
  styles/       # Design tokens and global styles
  test/         # Vitest/RTL setup and shared test utilities only (feature tests live beside pages)
```

**Frontend conventions:**

- Imports flow one way: `app → features → shared` (`components/`, `services/`, `hooks/`, `utils/`, `auth/`). A feature must never import another feature's internals; shared code is promoted to a shared layer and imported through `components/index.js`.
- Role divergence follows three patterns: a thin role router (`DashboardPage` → one dashboard component per role), a shared page plus role-specific action panels (`PlacementsPage` + `CoordinatorPlacementActions`/`UilEndorseAction`), or a standalone page when a role's screen is genuinely unique (`SupervisorLogSummaryPage`). Pages do not branch on role inline.
- All HTTP access goes through `services/`; feature hooks (`useDashboardData`, `useDashboardExport`) own loading, error, and refresh state so pages and components stay declarative.
- Component tests are colocated as `*.test.jsx` next to the feature they cover; `test/` holds only the shared setup and `testUtils.jsx`.

**Frontend integration (Milestone 8):**

- `services/api.js` is the single Axios client (`withCredentials: true`, `csrftoken` → `X-CSRFToken` on unsafe methods), with a `password_change_required` 403 interceptor, DRF field-error unpackers, `fetchAllPages`, and authenticated blob downloads from `GET /api/documents/<id>/download/`.
- `AuthProvider` holds the session user and unread notification count in memory only; no credentials or tokens are stored in `localStorage` or `sessionStorage`.
- `ProtectedRoute` redirects anonymous users to `/login` and temporary-password users to `/change-password`; `RoleRoute` renders a permission-denied state for unauthorized roles. Route guards improve UX only; the backend remains the security boundary.
- `AppLayout` provides role-scoped navigation and a live unread badge; dashboards load role-specific counts with `Promise.allSettled` and provide formula-injection-safe CSV exports for Coordinator/UIL Admin placements and grades.
- All Milestone 5–7 workflows are surfaced in the SPA: placements/advisor assignment, logbooks/attendance/supervisor log summary, evaluations/criteria, final reports/late acknowledgement, defenses, final grades/certificates, company change requests, and notifications. Milestone 8 added no backend schema or API changes.

## 3. Authentication and session design

- `POST /api/auth/login/` authenticates with Django's session framework and rotates the session key. The response body contains the user profile and `must_change_password`; no token is returned or stored.
- **First-login password change (FR-01):** accounts are created with `must_change_password=True`. A middleware/permission blocks every API endpoint except `me`, `change-password`, `logout`, `csrf`, and health until the user sets a new password.
- **CSRF:** `GET /api/auth/csrf/` sets the `csrftoken` cookie. Axios sends it back in `X-CSRFToken`. The CSRF cookie is intentionally readable by JavaScript (standard double-submit pattern); the session cookie is `HttpOnly`.
- **Cookies:** `SESSION_COOKIE_HTTPONLY=True`, `SameSite=Lax`, `Secure=True` in production. Development uses a Vite proxy (`/api` → Django) so the browser sees a same-origin request; CORS is still configured from environment variables for separated origins.
- **Production proxy:** `SECURE_PROXY_SSL_HEADER` supports Render/Heroku-style TLS termination; `SECURE_SSL_REDIRECT`, HSTS, and secure cookies are enabled.
- **Rate limiting:** login attempts are throttled per IP and per username with a cache-backed throttle (configurable); a shared cache (Redis/Memcached) is recommended in production.
- **Passwords:** Argon2 is the primary hasher. Django password validators remain enabled. `change-password` requires the current password and updates the session hash so the user stays signed in.

## 4. Role and object-scoping model

Exactly five primary roles on `User.role`: `STUDENT`, `COORDINATOR`, `UIL_ADMIN`, `ADVISOR`, `SUPERVISOR`. One user has one role; profile tables carry the role-specific relations.

| Capability | Student | Coordinator | UIL Admin | Advisor | Supervisor |
|---|---|---|---|---|---|
| Own profile | RW | RW | RW | RW | RW |
| Create accounts | — | Students & advisors in own department | All roles (students, coordinators, advisors, supervisors, UIL admins) | — | — |
| Companies / positions | Read active (`View / Search`) | Read | Full CRUD | Read | Own company only |
| Applications | Own: submit, withdraw pending, upload acceptance letter | Department: review, approve, reject, request letter, verify acceptance | All: view, endorse placements | Own assigned placements: view | — |
| Placements | Own: view, submit/withdraw company change request | Department: verify, cancel, assign/reassign advisor, decide change requests | All: view, endorse; final UIL change-request decision | Assigned (active or historical on own placements): view, monitor | Company placements: view intern info |
| Logbooks / attendance | Own: create/edit until internship end, record attendance | Department: view, classify absences | All: view | Assigned: view, comment, classify absences | Company placements: read-only log summary |
| Mid-term evaluation | View own | View department | View all | Create for assigned placements | — |
| Supervisor evaluation | View own (submitted only) | View department (submitted only) | View all (submitted only) | View assigned (submitted only) | Create/save draft/submit for own company interns |
| Final report | Own: upload | Department: view, set deadline | View all | Assigned: view | — |
| Defense / grades | View own | Schedule/cancel defense, record outcome; enter provisional grade; finalize proposed grade | View all | Propose final grade; enter provisional grade for active assignments | — |
| Certificates | View/download own | View/download department | View/download all | View/download assigned placements | — |
| Notifications | Own | Own | Own | Own | Own |
| Audit log | — | — | View + export | — | — |

Where the requirements document and the proposal differ, the resolution is recorded in `docs/requirements/conflict-register.md`.

## 5. Workflow and state machines (summary)

All state changes go through service functions. Full transition tables, guards and side effects are in `docs/requirements/workflows.md` (added with Milestone 4 before those services are coded).

- **Application:** `PENDING → APPROVED | REJECTED`; `PENDING → CANCELLED` (student withdraw); `APPROVED → CANCELLED` (coordinator releases reservation); `APPROVED → PLACED` (acceptance verified); `PLACED → CANCELLED` only when the linked placement is cancelled.
- **Placement:** a record is created only when the coordinator verifies the company acceptance letter. By default it starts `OFFICIAL`; when `REQUIRE_UIL_PLACEMENT_ENDORSEMENT=true` it starts `PENDING_ENDORSEMENT` and becomes `OFFICIAL` on UIL endorsement (C-04, A-30). `PENDING_ENDORSEMENT | OFFICIAL → CANCELLED` (coordinator, reason required, releases the application slot); `OFFICIAL → COMPLETED` when the final grade is finalized. When a placement becomes `OFFICIAL` the application moves to `PLACED` and the student's other `PENDING` applications are auto-cancelled (C-05). An approved company change request cancels the old `OFFICIAL` placement/`PLACED` application, creates a new `PLACED` application and `OFFICIAL` placement for the target position with the same dates/deadline, and carries over the same advisor only when still active and in the student's department; old records stay attached to the cancelled placement (A-45, workflows §13).
- **Advisor assignment:** active row on `AdvisorAssignment`; reassignment requires a reason, closes the current row (`is_active=False`, `ended_at`) and inserts a new one. Historical rows are never deleted; placement cancellation closes active assignments. Advisors with any assignment row (active or historical) can read the placement, application and documents; writes require an active assignment (A-33). Full table in `docs/requirements/workflows.md` §4.
- **Logbooks:** owning students create/edit `DAILY` (≤ 24 h) or `WEEKLY` (≤ 168 h) entries while the placement is `OFFICIAL` and `today <= end_date`; the currently assigned advisor adds append-only feedback. No delete endpoint (A-34, workflows §5). Supervisors cannot call the general logbook/attendance endpoints; they use `GET /api/supervisor/log-summary/` for own-company `OFFICIAL`/`COMPLETED` placements (placement/student/position basics, entries, counts and total hours only; C-03, A-35).
- **Attendance failure flag:** one attendance row per placement/day (`PRESENT` with `0 < hours <= 24`, or `ABSENT_EXCUSED`/`ABSENT_UNEXCUSED` with NULL hours). Students record `PRESENT`/`ABSENT_UNEXCUSED` and may edit only unclassified non-excused rows; the active advisor or department coordinator classifies absences. Every attendance write recomputes `Placement.absence_failure_triggered = COUNT(ABSENT_UNEXCUSED) >= UNEXCUSED_ABSENCE_LIMIT` (configurable, default 10); crossing the threshold audits `placement.absence_threshold_triggered` and notifies the active advisor plus active department coordinators with a per-generation dedupe key, and dropping below audits `placement.absence_threshold_cleared` (A-35, workflows §6).
- **Mid-term check-in:** `evaluations.MidTermEvaluation` notes are created only by the currently assigned advisor on an `OFFICIAL` placement (date within placement and ≤ today, non-empty comments, multiple notes allowed, no update/delete) and are readable by student, assigned advisor (active or historical), department coordinator and UIL Admin; supervisors get `403` (FR-14, A-36, workflows §7).
- **Evaluation criteria and supervisor evaluations:** `EvaluationCriterion` master data is readable by UIL Admin, Coordinator, Advisor and Supervisor (Students `403`) and writable by UIL Admin only (no DELETE; deactivate via `is_active`; `max_score` cannot drop below an existing score). One `SupervisorEvaluation` per placement is created by an active supervisor at the placement's company for an `OFFICIAL`/`COMPLETED` placement, edited as a `DRAFT` by its owner with per-criterion `EvaluationScore` rows validated against active criteria and `max_score`, then submitted and locked (`DRAFT → SUBMITTED`). Submission requires an evaluation date and a score for every active criterion, audits `evaluation.supervisor_submitted`, and notifies the active assigned advisor and active department coordinators. Drafts are visible only to the owning supervisor; submitted forms are readable by the owning supervisor, owning student, advisors with any assignment row, department coordinator and UIL Admin; other roles/ids `403`/`404` (FR-16, A-02, A-37/A-38, workflows §8).
- **Final report, deadline and late acknowledgement:** the department Coordinator sets `Placement.report_deadline` (`PATCH /api/placements/<id>/report-deadline/`) while the placement is `OFFICIAL` and before any report exists; the owning student uploads/replaces a PDF (`POST /api/placements/<id>/final-report/`) stored privately as `Document(FINAL_REPORT, is_late)` with SHA-256. Lateness is derived from the `Africa/Addis_Ababa` local date of submission against the deadline (deadline day is on time); previous report PDFs are kept and marked superseded; resubmission resets late acknowledgement. Every submission audits `report.submitted` and notifies the active advisor and active department coordinators (late title `Late final report submitted`). Coordinators acknowledge late reports (`POST /api/final-reports/<id>/acknowledge-late/`, optional note ≤ 2000 chars) once, audited and notified to the student; final grade finalization (Milestone 7) requires the acknowledgement when `is_late` (FR-17, C-08, A-06, A-39/A-40, workflows §9).
- **Missing supervisor evaluation alerts:** `python manage.py check_missing_supervisor_evaluations` notifies every active coordinator of each eligible student's department when an `OFFICIAL`/`COMPLETED` placement has passed `end_date + SUPERVISOR_EVALUATION_GRACE_DAYS` (default 0) without a `SUBMITTED` evaluation (missing or `DRAFT`). Notifications use category `EVALUATION`, title `Missing supervisor evaluation` and a per-placement dedupe key; a `SYSTEM` audit row is written only when at least one new notification is created, and the command changes no placement/evaluation state (A-05, A-41, workflows §10).
- **Defense scheduling and outcome:** the department Coordinator schedules one `SCHEDULED` defense at a time for an `OFFICIAL` placement (`POST /api/placements/<id>/defenses/`), records a `PASSED`/`FAILED` outcome on a scheduled defense (`POST /api/defenses/<id>/complete/`), or cancels it (`POST /api/defenses/<id>/cancel/`) so a new attempt can be scheduled; history rows are immutable and never deleted (DB partial unique backs one `SCHEDULED` per placement). Each action audits and notifies the owning student and active assigned advisor; defenses are readable by UIL Admin (all), department Coordinator, owning Student and Advisors with any assignment row; Supervisors `403`; out-of-scope ids `404` (FR-18, A-07, A-42, workflows §11).
- **Final grade, completion and certificate:** `FinalGrade` is 1:1 with a placement and moves `PROVISIONAL | PROPOSED | FINALIZED`. The department Coordinator or active assigned Advisor may enter/replace a `PROVISIONAL` grade (non-empty reason) only while no `SUBMITTED` supervisor evaluation exists; it never completes the placement or issues a certificate. The active assigned Advisor proposes (`PROPOSED`) once the placement is `OFFICIAL`, a `SUBMITTED` supervisor evaluation exists and a `FinalReport` exists. The department Coordinator finalizes only from `PROPOSED`, re-checking supervisor evaluation, final report (and late acknowledgement when late), latest completed defense `PASSED`, absence rule (`letter_grade` must be `F` when `absence_failure_triggered`), and placement `OFFICIAL`. On finalization the placement becomes `COMPLETED`, a one-time `CompletionCertificate` (`AMU-IMS-CERT-<issue-year>-<6-digit sequence>`) and generated placeholder PDF `Document(COMPLETION_CERTIFICATE, is_generated=True)` are created in the same transaction, and audit rows `document.generated`, `certificate.issued`, `grade.finalized` and `placement.completed` plus notifications are written. Finalized grades and certificates are immutable in Milestone 7; grades/certificates are read-scoped with Supervisors `403` (FR-19, FR-20, C-07, C-08, A-03, A-04, A-08, A-43, A-44, workflows §12).
- **Company change requests:** an owning Student submits a multipart request with a private appeal document for an `OFFICIAL` placement against a different, active, slot-available company position (and no active application by the student for it); one open request (`PENDING`/`AWAITING_UIL`) is allowed per placement. The department Coordinator decides first (`APPROVED → AWAITING_UIL` or `REJECTED` with required note), then an active UIL Admin rejects (keeping the original placement) or approves. Approval revalidates the old placement/application and target position, closes active advisor assignments, cancels the old placement/application, creates a new `PLACED` application and `OFFICIAL` placement with the same dates/deadline and records the UIL Admin as verifier, and carries over the same advisor only when active and in the same department; old logbooks/attendance/evaluations/reports/documents stay on the cancelled placement. The Student may withdraw an open request; reads are scoped and Supervisors `403` (A-13, A-45, workflows §13).

## 6. Documents and PDF generation

- Uploaded files are stored under a **private media root** that is never exposed as a static URL. Downloads go through `GET /api/documents/{id}/download/`, which authenticates the user, checks object-level access, and streams the file with `Content-Disposition: attachment` and `X-Content-Type-Options: nosniff`.
- Upload validation: allowed extensions (`pdf`, `jpg`, `jpeg`, `png`), MIME allow-list, magic-byte signature check, size limit (default 5 MB, environment-configurable), randomized stored filename (UUID + safe extension), SHA-256 checksum recorded.
- Every generated document is stored as a `Document` row with `is_generated=True`, the generating actor, and an audit entry (`document.generated`). Uploaded evidence is stored with `is_generated=False`, `uploaded_by`, `sha256` and validated `content_type`/`size_bytes`; the audit action is `document.uploaded`.
- **Supersession:** a newer request letter, acceptance letter or final report for the same owner is stored as a new `Document` row and the previous current row is marked `superseded_at` / `superseded_by_id`; nothing is overwritten on disk.
- **Upload validation (Milestone 4 acceptance letters; extended in Milestones 6–7):** acceptance letters and change-request appeal documents allow `pdf`/`jpg`/`jpeg`/`png`; final reports are PDF-only (`.pdf`, `application/pdf`, `%PDF-` magic, non-empty, ≤ `MAX_UPLOAD_SIZE_MB`, default 5 MB; JPG/PNG rejected on `file`). The original filename is reduced to a basename for display only; stored names are random (`documents/<YYYY>/<MM>/<uuid>.<ext>`). An `APPEAL_DOCUMENT` is linked only to its `PlacementChangeRequest` (`change_request_id` set, `application_id` and `placement_id` null, enforced by `doc_appeal_owner`).
- **Download endpoint (Milestones 4–7):** `GET /api/documents/<id>/download/` is role-scoped in `apps.documents.selectors` (UIL Admin any; Coordinator own-department students; Student own; Advisor placements with any advisor assignment row for them, active or historical since Milestone 5; Supervisor none). Appeal documents are scoped through `change_request → placement → student/department/advisor` for the same roles; no other role can retrieve them. Missing stored files return `404` rather than a server error. `MEDIA_URL` is never served by URLconf in any environment. `Document` types `FINAL_REPORT` and `COMPLETION_CERTIFICATE` use the same protected pipeline; superseded final report PDFs remain downloadable under this scoping (A-39).
- **PDFs (ReportLab):** internship request letter implemented in Milestone 4 (`apps/documents/pdf.py`, `REPORTLAB` added to requirements); completion certificate/notice implemented in Milestone 7 (`build_completion_certificate_pdf`, issued automatically inside final-grade finalization with unique number `AMU-IMS-CERT-<issue-year>-<6-digit sequence>`). Dates on official documents show **both Ethiopian and Gregorian** formats (rule 16; `apps/common/ethiopian_date.py`); the database stores Gregorian dates only. The certificate PDF contains the neutral text header, placeholder banner, student/program/company/position/period/grade details and placeholder Coordinator/Registrar signature lines; no seal, official letterhead or signature image is fabricated (A-14, A-44).
- **Letterhead caveat:** no official AMU letterhead, seal, logo, or template was supplied in the source documents. Generated PDFs use a clearly labelled text header ("Arba Minch University — Faculty of Computing and Software Engineering") and an explicit placeholder banner, and are marked as placeholder templates pending validation with the UIL office (A-14, A-27). No official wording, reference-number format, or signature block is invented as policy.

## 7. Ethiopian calendar handling

- All `DateField`/`DateTimeField` values are Gregorian. Timezone is `Africa/Addis_Ababa` (UTC+3, no DST); timestamps are stored in UTC by PostgreSQL/Django and rendered in local time.
- `common/ethiopian_date.py` converts Gregorian dates to the Ethiopian calendar (Amete Mihret) and formats dual dates for official documents. The conversion is tested against known reference pairs in unit tests.
- Academic year fields on student/position records use an explicit labelled convention and are documented in the data dictionary; they are not silently converted.

## 8. API conventions

- Base path `/api/`. JSON only (except multipart uploads and CSV/PDF downloads).
- Authentication: session cookie + CSRF header. Errors use DRF's standard error shape; validation errors use field-keyed dictionaries.
- Pagination: page-number pagination, default 20, max 100. List endpoints support role-scoped filtering and search.
- Naming: plural nouns (`/api/placements/`), action endpoints as verbs (`POST /api/applications/{id}/approve/`).
- HTTP status usage: `200/201` success, `204` no content, `400` validation/business-rule violation, `401` unauthenticated, `403` permission denied, `404` out of scope or missing, `409` state conflict where appropriate.
- OpenAPI schema is generated from DRF serializers/views via `drf-spectacular`.

## 9. Repository structure

```
project-root/
├── .github/workflows/ci.yml
├── docs/
│   ├── architecture.md
│   ├── roadmap.md
│   ├── milestone-1-report.md … milestone-8-report.md
│   ├── requirements/
│   └── database/
├── src/
│   ├── backend/
│   └── frontend/
├── tests/                  # system / end-to-end tests (planned for Milestone 9)
├── .env.example
├── .gitignore
├── Dockerfile
├── docker-compose.yml
└── README.md
```

The two original source documents remain in the repository root unchanged; they are referenced by the docs.

## 10. Environment configuration

- All secrets and environment-specific settings come from environment variables; `.env` is git-ignored and `.env.example` documents required names with placeholder values.
- `DJANGO_SETTINGS_MODULE`: `config.settings.dev`, `config.settings.prod`, `config.settings.test`.
- `DATABASE_URL` (PostgreSQL): `postgres://USER:PASSWORD@HOST:PORT/DBNAME`.
- Production refuses to start with a missing/placeholder `DJANGO_SECRET_KEY`, `DEBUG=True`, or wildcard `ALLOWED_HOSTS`.

## 11. Deployment topology

- **Development:** `docker compose up` starts PostgreSQL, Django (`runserver`, with source bind mount), and Vite dev server. Vite proxies `/api` to Django.
- **Production image:** multi-stage Docker build compiles the React app with Node, then builds a Python image running Gunicorn as a non-root user. Django serves the API, admin, and built SPA via WhiteNoise; a catch-all view returns `index.html` for client-side routes outside `/api/`, `/django-admin/`, and `/static/`. The entrypoint runs migrations and `collectstatic` before starting Gunicorn.
- **Staging/demo:** intended for Render (per proposal) with a managed PostgreSQL instance; staging deployment steps are finalized in Milestone 10.

## 12. Backup and restoration (NFR-08)

- Daily logical backups with `pg_dump --format=custom`; weekly test restore into a scratch database.
- Media backup: copied private media volume/directory on the same schedule.
- Documented commands are added in Milestone 10 README section; backups must be stored encrypted and access-controlled.
