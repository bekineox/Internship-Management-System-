# Workflows, State Machines and Guards

This document is the authoritative reference for workflow transitions, guards and side effects implemented in services (`apps/*/services.py`). Sections are added milestone by milestone; every state transition runs in `transaction.atomic()` with the listed row locks and writes audit entries in the same transaction.

Status codes are stored as `VARCHAR` with database `CHECK` constraints; views never expose direct status PATCH endpoints.

## 1. Application workflow (Milestone 4 — FR-07, FR-08, FR-10, C-05)

States: `PENDING` (initial) · `APPROVED` · `REJECTED` · `PLACED` · `CANCELLED`.

| Transition | Actor / scope | Guards (all re-checked in the service) | Side effects |
|---|---|---|---|
| → `PENDING` (submit) | Authenticated Student with a student profile, for own student record | Lock position + student row. Position visible to students (`ACTIVE` status, `ACTIVE` company) else `404`. Deadline not passed in `Africa/Addis_Ababa` (`today <= application_deadline`, A-21/A-26). Eligibility not `INELIGIBLE` (A-25). Reserved slots `< slots`. No `APPROVED`/`PLACED` application for the student. No `PENDING`/`APPROVED` application for the same position. | Create `Application(PENDING)`, audit `application.submitted`, notify student and all active coordinators of the student's department. |
| `PENDING → APPROVED` | Coordinator of the student's department (other departments `404`) | Lock application → position → student row. Application is `PENDING`. Student account active and `ELIGIBLE`. Position `ACTIVE`, company active. Reserved slots `< slots`. No other `APPROVED`/`PLACED` application for the student. | Set `status`, `reviewed_by`, `reviewed_at`, `decision_note`. Generate request-letter PDF `Document(REQUEST_LETTER, is_generated=True)` (supersedes any previous letter), audit `document.generated`, audit `application.approved`, notify student. |
| `PENDING → REJECTED` | Coordinator of the student's department | Lock application. Application is `PENDING`. Non-empty reason (`note`). | Set `status`, `reviewed_by`, `reviewed_at`, `decision_note=reason`. Audit `application.rejected`, notify student with reason. |
| `PENDING → CANCELLED` (withdraw) | Owning Student | Lock application. Application is `PENDING`. | Set `status=CANCELLED`, `decision_note="Withdrawn by student."`. Audit `application.withdrawn`. Student may apply again (new row). |
| `APPROVED → CANCELLED` (release) | Coordinator of the student's department | Lock application. Application is `APPROVED`. No placement record exists for the application (if a `PENDING_ENDORSEMENT` placement exists, cancel the placement instead). Non-empty reason. | Set `status=CANCELLED`, `reviewed_by`, `reviewed_at`, `decision_note=reason` (slot released because reserved = count of `APPROVED`/`PLACED`). Audit `application.cancelled`, notify student. |
| `APPROVED → PLACED` | Coordinator verification of acceptance letter (or UIL endorsement when endorsement is required) | See placement workflow below. | Set `status=PLACED`. |
| `PLACED → CANCELLED` | Placement cancellation by Coordinator | Always happens together with `Placement → CANCELLED` (slot released). | Set `status=CANCELLED`, `decision_note=reason`. |
| `PENDING → CANCELLED` (auto) | System side effect when a placement becomes official (`PLACED`) | All other `PENDING` applications of the same student. | Set `status=CANCELLED`, `decision_note` with recorded reason, `reviewed_at`. Audit `application.cancelled` (`auto_cancelled: true`). |

Guards shared by writes:

- Only the owning Student may submit, withdraw, and upload/download their acceptance letter.
- Only a Coordinator with a profile in the student's department may approve, reject, release, verify or cancel; UIL Admin, Advisor and Supervisor receive `403`, and applications/placements of other departments return `404`.
- `reviewed_by` / `reviewed_at` record the coordinator decision that produced the current status; audit metadata preserves previous values on later transitions.

Database backstops: CHECK `status IN (...)`, partial unique `(student, position)` WHERE `status IN ('PENDING','APPROVED')`, partial unique `(student)` WHERE `status IN ('APPROVED','PLACED')`.

Re-application (A-24): only active rows (`PENDING`/`APPROVED`) block a new application to the same position. A student whose application was `REJECTED`, `CANCELLED` (withdrawn, released or auto-cancelled), or a student whose placement was cancelled may apply again; the new application is a new row and history is preserved.

## 2. Placement workflow (Milestone 4 — FR-10, C-04, C-05)

States: `PENDING_ENDORSEMENT` (only when `REQUIRE_UIL_PLACEMENT_ENDORSEMENT=true`) · `OFFICIAL` · `COMPLETED` (Milestone 7) · `CANCELLED`.

| Transition | Actor / scope | Guards | Side effects |
|---|---|---|---|
| Create `OFFICIAL` placement + `Application → PLACED` (verify acceptance) | Coordinator of the student's department | Lock application → position → student. Application is `APPROVED`. No placement exists for the application. A current (non-superseded) `ACCEPTANCE_LETTER` document exists. Valid Gregorian dates with `end_date > start_date`. `REQUIRE_UIL_PLACEMENT_ENDORSEMENT=false`. | Create `Placement(application, start_date, end_date, status=OFFICIAL, verified_by, verified_at)`. Set application `PLACED`. Auto-cancel other `PENDING` applications of the student (recorded reason + audit each). Audit `placement.created`, notify student. |
| Create `PENDING_ENDORSEMENT` placement (verify acceptance) | Coordinator of the student's department | Same guards, but `REQUIRE_UIL_PLACEMENT_ENDORSEMENT=true`. | Create `Placement(..., status=PENDING_ENDORSEMENT)`. Application stays `APPROVED`; other pending applications are **not** cancelled yet. Audit `placement.created`, notify student and active UIL admins. |
| `PENDING_ENDORSEMENT → OFFICIAL` + `Application → PLACED` (endorse) | UIL Admin | Lock placement → application. Placement is `PENDING_ENDORSEMENT`, not already endorsed. | Set `status=OFFICIAL`, `uil_endorsed_by`, `uil_endorsed_at`. Set application `PLACED`. Auto-cancel other `PENDING` applications of the student. Audit `placement.endorsed`, notify student. |
| Record endorsement on `OFFICIAL` placement | UIL Admin | Placement is `OFFICIAL`, `uil_endorsed_at` is null. | Set `uil_endorsed_by`, `uil_endorsed_at`. Audit `placement.endorsed`, notify student. |
| `OFFICIAL / PENDING_ENDORSEMENT → CANCELLED` | Coordinator of the student's department | Lock placement → application. Placement is `OFFICIAL` or `PENDING_ENDORSEMENT`. Non-empty `reason`. | Set `status=CANCELLED`, `cancelled_at`, `cancellation_reason`. Set application `CANCELLED` with `decision_note=reason`; slot released. Audit `placement.cancelled`, notify student. |

Derived fields: `student`, `company` and `position` are never stored on `Placement`; they are reached through `application → student` and `application → position → company` (3NF, C-11). `COMPLETED` is set only when the final grade is finalized (Milestone 7).

## 3. Document workflow (Milestone 4 — FR-09, FR-10, NFR-08)

| Action | Actor / scope | Guards | Result |
|---|---|---|---|
| Request letter generated | System, triggered by Coordinator approval or regeneration | On approval: application becomes/remains `APPROVED`/`PLACED`. On regeneration: application is `APPROVED` or `PLACED`. | `Document(REQUEST_LETTER, is_generated=True)`. Previous non-superseded request letters for the application get `superseded_at` / `superseded_by`. Audit `document.generated`. |
| Upload acceptance letter | Owning Student | Application is `APPROVED` and has no placement record. Multipart field `file`: extension `pdf`/`jpg`/`jpeg`/`png`, matching allow-listed MIME type, matching magic bytes, non-empty, ≤ `MAX_UPLOAD_SIZE_MB` (default 5 MB). | New `Document(ACCEPTANCE_LETTER, application, uploaded_by)`, stored under a randomized private path with SHA-256 recorded. Previous current acceptance letter is marked superseded. Audit `document.uploaded`, notify active coordinators of the student's department. |
| Download document | Scoped reader | UIL Admin: any. Coordinator: documents of own-department students. Student: own documents. Advisor: assigned placements (enabled when advisor assignments arrive in Milestone 5; empty until then). Supervisor: none. Out-of-scope or missing → `404`. | Streams the stored file as an attachment (`Content-Disposition: attachment`, `X-Content-Type-Options: nosniff`, `Cache-Control: private, no-store`). `GET /api/documents/{id}/download/`. |

Storage rules: files live under `MEDIA_ROOT` (never exposed as a static URL), stored names are `documents/<YYYY>/<MM>/<uuid>.<ext>`; original filenames are basenames only and used only for download. Uploaded files are re-read and validated by content, not just by client-supplied type.

PDF request letter template (A-14, A-27): generated with ReportLab; neutral text header ("Arba Minch University — Faculty of Computing and Software Engineering"), explicit placeholder banner stating that official letterhead/reference/signature are to be supplied by the UIL office, student/company/position/duration details, a placeholder signature line, and the generation date in both Gregorian and Ethiopian calendars (dual date formatting from `apps.common.ethiopian_date`).

## 4. Later workflows (to be completed with their milestones)

The following rows from `docs/database/erd.md` §7 are implemented in later milestones, in this order:

- **Milestone 5:** advisor assignment/reassignment, logbook entries and feedback, attendance recording/classification and absence-failure flag, absence/threshold notifications.
- **Milestone 6:** supervisor evaluation form (criteria, scores, submit), mid-term evaluation, final report upload with lateness and late acknowledgement.
- **Milestone 7:** defense scheduling/outcome, provisional/proposed/final grades, placement completion, completion certificate, company change requests (A-13).

Until a workflow is implemented, its tables/models are not created, so no half-enforced transitions can occur.
