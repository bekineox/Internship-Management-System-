# Data Dictionary — AMU Internship Management System

> Logical schema for Milestone 1, implemented through Milestone 8 (Milestone 8 added no schema changes). Physical table/column names follow Django conventions: `<app>_<model>` and snake_case columns. Every table includes `id BIGSERIAL PRIMARY KEY` unless noted, and `created_at`/`updated_at` `TIMESTAMPTZ` where listed. All timestamps are stored in UTC (Gregorian) and displayed in `Africa/Addis_Ababa`. Enumerations are stored as `VARCHAR` with `CHECK` constraints.

Milestone 7 added `defenses_defense` (`defenses.0001_initial`), `grading_finalgrade` (`grading.0001_initial`), `documents_completioncertificate` (`documents.0002_completioncertificate`, with `placement`/`document`/`issued_by` added in `documents.0003_document_change_request_document_doc_appeal_owner_and_more`), `placements_placementchangerequest` (`placements.0003_placementchangerequest`), and `documents_document.change_request` plus the `doc_appeal_owner` constraint (`documents.0003_document_change_request_document_doc_appeal_owner_and_more`). Milestone 8 added no migrations or model changes.

## 1. `accounts`

### `accounts_user` (custom user model, created in Milestone 2 before first migrate)
| Column | Type | Null | Constraints / Notes |
|---|---|---|---|
| id | BIGSERIAL | no | PK |
| username | VARCHAR(150) | no | UNIQUE; login identifier (e.g., university email) |
| email | VARCHAR(254) | no | UNIQUE |
| full_name | VARCHAR(150) | no | Display name and name printed on documents |
| password | VARCHAR(128) | no | Argon2 hash (Django `AbstractBaseUser`) |
| role | VARCHAR(20) | no | `STUDENT`, `COORDINATOR`, `UIL_ADMIN`, `ADVISOR`, `SUPERVISOR`; indexed |
| is_active | BOOLEAN | no | Default TRUE; deactivation instead of deletion |
| is_staff / is_superuser | BOOLEAN | no | Django admin access only; not used for API RBAC |
| must_change_password | BOOLEAN | no | Default TRUE for admin-created accounts (FR-01) |
| date_joined | TIMESTAMPTZ | no | Set at creation |
| last_login | TIMESTAMPTZ | yes | Updated by Django login |

### `accounts_student`
| Column | Type | Null | Constraints / Notes |
|---|---|---|---|
| id | BIGSERIAL | no | PK |
| user_id | BIGINT | no | UNIQUE FK → `accounts_user` (PROTECT) |
| program_id | BIGINT | no | FK → `departments_academicprogram` (PROTECT); department derived via program |
| student_number | VARCHAR(50) | no | UNIQUE natural student identifier (A-12) |
| academic_year | VARCHAR(20) | no | Free text, e.g., "2019 E.C." |
| eligibility_status | VARCHAR(10) | no | `PENDING` (default), `ELIGIBLE`, `INELIGIBLE` |
| eligibility_note | TEXT | no | Default empty |
| eligibility_verified_by_id | BIGINT | yes | FK → `accounts_user` (SET_NULL) |
| eligibility_verified_at | TIMESTAMPTZ | yes | |
| created_at / updated_at | TIMESTAMPTZ | no | |

CHECK: `eligibility_status IN ('PENDING', 'ELIGIBLE', 'INELIGIBLE')`. Transition and note rules are service-enforced (A-23).

### `accounts_coordinator`
| Column | Type | Null | Constraints / Notes |
|---|---|---|---|
| id | BIGSERIAL | no | PK |
| user_id | BIGINT | no | UNIQUE FK → `accounts_user` (PROTECT) |
| department_id | BIGINT | no | FK → `departments_department` (PROTECT), indexed |
| created_at / updated_at | TIMESTAMPTZ | no | |

### `accounts_advisor`
Same structure as coordinator (`user_id` unique, `department_id` FK PROTECT, timestamps).

### `accounts_supervisor`
| Column | Type | Null | Constraints / Notes |
|---|---|---|---|
| id | BIGSERIAL | no | PK |
| user_id | BIGINT | no | UNIQUE FK → `accounts_user` (PROTECT) |
| company_id | BIGINT | no | FK → `companies_company` (PROTECT), indexed |
| job_title | VARCHAR(100) | no | Default empty |
| created_at / updated_at | TIMESTAMPTZ | no | |

## 2. `departments`

### `departments_department`
| Column | Type | Null | Constraints / Notes |
|---|---|---|---|
| id | BIGSERIAL | no | PK |
| name | VARCHAR(150) | no | UNIQUE |
| code | VARCHAR(20) | no | UNIQUE (e.g., `SE`, `CS`) |
| description | TEXT | no | Default empty |
| is_active | BOOLEAN | no | Default TRUE |
| created_at / updated_at | TIMESTAMPTZ | no | |

### `departments_academicprogram`
| Column | Type | Null | Constraints / Notes |
|---|---|---|---|
| id | BIGSERIAL | no | PK |
| department_id | BIGINT | no | FK → `departments_department` (PROTECT) |
| name | VARCHAR(150) | no | UNIQUE together with `department_id` |
| code | VARCHAR(20) | no | UNIQUE |
| is_active | BOOLEAN | no | Default TRUE |
| created_at / updated_at | TIMESTAMPTZ | no | |

## 3. `companies`

### `companies_company`
| Column | Type | Null | Constraints / Notes |
|---|---|---|---|
| id | BIGSERIAL | no | PK |
| name | VARCHAR(200) | no | UNIQUE on `Lower(name)` |
| industry | VARCHAR(100) | no | Indexed with `is_active` |
| location | VARCHAR(255) | no | Indexed with `is_active` |
| contact_person | VARCHAR(150) | no | |
| contact_email | VARCHAR(254) | no | Validated email |
| contact_phone | VARCHAR(30) | no | |
| organization_type | VARCHAR(20) | no | `PRIVATE`, `GOVERNMENT`, `NGO`, `OTHER` (matches examples in source document) |
| is_active | BOOLEAN | no | Default TRUE; deactivation = retire |
| created_at / updated_at | TIMESTAMPTZ | no | |

## 4. `opportunities`

### `opportunities_position`
| Column | Type | Null | Constraints / Notes |
|---|---|---|---|
| id | BIGSERIAL | no | PK |
| company_id | BIGINT | no | FK → `companies_company` (PROTECT), indexed |
| title | VARCHAR(200) | no | |
| description | TEXT | no | |
| requirements | TEXT | no | Prerequisites text |
| duration_weeks | SMALLINT | no | CHECK > 0 |
| year | SMALLINT | no | Ethiopian Calendar academic year label (A-15), e.g., 2019 |
| semester | SMALLINT | no | CHECK IN (1, 2) |
| slots | SMALLINT | no | Default 1; CHECK ≥ 1; cannot be lowered below reserved slots (service) |
| status | VARCHAR(10) | no | `ACTIVE` (default), `RETIRED`; only ACTIVE positions of active companies are visible to students |
| application_deadline | DATE | yes | Nullable Gregorian date (A-21); last day students may apply; enforced by the application service in Milestone 4 |
| created_by_id | BIGINT | yes | FK → `accounts_user` (SET_NULL) |
| created_at / updated_at | TIMESTAMPTZ | no | |

CHECK: `duration_weeks > 0`, `year >= 1`, `semester IN (1, 2)`, `slots >= 1`, `status IN ('ACTIVE', 'RETIRED')`.
Indexes: `(status, year, semester)`, `(status, title)`, FK index on `company_id`.
Derived (not stored): `reserved_slots` = count of `applications_application` rows for the position with status `APPROVED` or `PLACED` (`apps.opportunities.selectors.reserved_slots_for`); `available_slots = slots − reserved_slots`. Both are exposed by the API and recomputed on every read; approve and verification services lock the position row before checking them.

## 5. `applications`

### `applications_application`
| Column | Type | Null | Constraints / Notes |
|---|---|---|---|
| id | BIGSERIAL | no | PK |
| student_id | BIGINT | no | FK → `accounts_student` (PROTECT) |
| position_id | BIGINT | no | FK → `opportunities_position` (PROTECT) |
| status | VARCHAR(10) | no | `PENDING` (default), `APPROVED`, `REJECTED`, `PLACED`, `CANCELLED` |
| applied_at | TIMESTAMPTZ | no | Auto-set |
| reviewed_by_id | BIGINT | yes | FK → `accounts_user` (SET_NULL) |
| reviewed_at | TIMESTAMPTZ | yes | |
| decision_note | TEXT | no | Default empty; reason for rejection/cancellation |
| updated_at | TIMESTAMPTZ | no | |

CHECK: `application_status_valid` — `status IN ('PENDING', 'APPROVED', 'REJECTED', 'PLACED', 'CANCELLED')`.
Partial unique constraints: `uniq_active_app_student_pos` on `(student_id, position_id)` WHERE `status IN ('PENDING','APPROVED')`; `uniq_reserved_app_student` on `(student_id)` WHERE `status IN ('APPROVED','PLACED')`.
Indexes: `(student_id, status)`, `(position_id, status)`, `(status, applied_at)`.

- `PLACED` means the student's placement for this application is official (or, when `REQUIRE_UIL_PLACEMENT_ENDORSEMENT=true`, the UIL office has endorsed it).
- `CANCELLED` covers student withdrawal (`PENDING`), coordinator release of a reserved slot (`APPROVED`), placement cancellation (`PLACED` or `APPROVED` with a pending-endorsement placement), and automatic cancellation of other `PENDING` applications when a placement becomes official. `reviewed_by`, `reviewed_at` and `decision_note` describe the deciding action; the audit log preserves the prior status.
- `Application` rows are never deleted and re-application creates a new row (A-24).
- Uploaded acceptance letters are `Document` rows with `document_type='ACCEPTANCE_LETTER'` and `application_id` set; generated request letters are `Document` rows with `document_type='REQUEST_LETTER'` and `is_generated=True` (latest non-superseded row per application is current).

## 6. `placements`

### `placements_placement`
| Column | Type | Null | Constraints / Notes |
|---|---|---|---|
| id | BIGSERIAL | no | PK |
| application_id | BIGINT | no | UNIQUE FK → `applications_application` (PROTECT) |
| start_date | DATE | no | Gregorian |
| end_date | DATE | no | Gregorian; CHECK `end_date > start_date` |
| status | VARCHAR(19) | no | `PENDING_ENDORSEMENT`, `OFFICIAL` (default), `COMPLETED`, `CANCELLED` |
| report_deadline | DATE | yes | CHECK null OR `report_deadline >= start_date` |
| absence_failure_triggered | BOOLEAN | no | Default FALSE; recomputed on attendance writes |
| verified_by_id | BIGINT | yes | FK → `accounts_user` (SET_NULL) |
| verified_at | TIMESTAMPTZ | yes | |
| uil_endorsed_by_id | BIGINT | yes | FK → `accounts_user` (SET_NULL) |
| uil_endorsed_at | TIMESTAMPTZ | yes | |
| cancelled_at | TIMESTAMPTZ | yes | |
| cancellation_reason | TEXT | no | Default empty; required by service when cancelling |
| completed_at | TIMESTAMPTZ | yes | Set when final grade is finalized |
| created_at / updated_at | TIMESTAMPTZ | no | |

CHECK constraints: `placement_dates_valid` (`end_date > start_date`), `placement_report_dl_valid` (`report_deadline IS NULL OR report_deadline >= start_date`), `placement_status_valid` (`status IN ('PENDING_ENDORSEMENT','OFFICIAL','COMPLETED','CANCELLED')`).
Indexes: `(status, end_date)`, `(status, report_deadline)`.

Derived read-only: `student` = `application.student`; `company` = `application.position.company`; `position` = `application.position`. No student/company columns are stored (C-11, 3NF).

- `PENDING_ENDORSEMENT` is created by acceptance verification only when `REQUIRE_UIL_PLACEMENT_ENDORSEMENT=true`; the linked application stays `APPROVED` until a UIL Admin endorses it (A-30).
- `OFFICIAL` is created directly by acceptance verification when UIL endorsement is not required (default, C-04) or by UIL endorsement of a pending placement; the linked application is `PLACED`.
- `CANCELLED` is set by the coordinator (with a required `cancellation_reason`, `cancelled_at`); the linked application becomes `CANCELLED` and its reserved slot is released (A-31).
- `COMPLETED` is set only when the final grade is finalized (Milestone 7).

### `placements_advisorassignment`
| Column | Type | Null | Constraints / Notes |
|---|---|---|---|
| id | BIGSERIAL | no | PK |
| placement_id | BIGINT | no | FK → `placements_placement` (PROTECT) |
| advisor_id | BIGINT | no | FK → `accounts_advisor` (PROTECT); active advisor from the student's department (service) |
| assigned_by_id | BIGINT | yes | FK → `accounts_user` (SET_NULL) |
| assigned_at | TIMESTAMPTZ | no | Set by service (`timezone.now()`); index `(placement_id, assigned_at)` |
| ended_at | TIMESTAMPTZ | yes | Set on reassignment/placement cancellation |
| is_active | BOOLEAN | no | Default TRUE; partial unique `uniq_active_advisor_assignment` on `placement_id` WHERE `is_active` |
| change_reason | TEXT | no | Default empty; required non-empty reason on reassignment |

CHECK constraints: `advisor_assignment_state_valid` (`(is_active AND ended_at IS NULL) OR (NOT is_active AND ended_at IS NOT NULL)`).
Indexes: `(advisor_id, is_active)` (`advisor_assign_active_idx`), `(placement_id, assigned_at)` (`advisor_assign_hist_idx`).

History rows are never deleted. Reassignment closes the current active row (`is_active=False`, `ended_at=now`) and inserts a new active row; cancelling a placement closes its active assignment(s) (A-33, Milestone 5).

### `placements_placementchangerequest`
| Column | Type | Null | Constraints / Notes |
|---|---|---|---|
| id | BIGSERIAL | no | PK |
| placement_id | BIGINT | no | FK → `placements_placement` (PROTECT) |
| requested_position_id | BIGINT | no | FK → `opportunities_position` (PROTECT) |
| reason | TEXT | no | Student's written justification |
| status | VARCHAR(12) | no | `PENDING`, `AWAITING_UIL`, `APPROVED`, `REJECTED`, `WITHDRAWN`; partial unique open request per placement |
| coordinator_decision | VARCHAR(10) | no | `PENDING`, `APPROVED`, `REJECTED` |
| coordinator_decided_by_id | BIGINT | yes | FK → `accounts_user` (SET_NULL) |
| coordinator_decided_at | TIMESTAMPTZ | yes | |
| coordinator_note | TEXT | no | Default empty |
| uil_decision | VARCHAR(10) | no | `PENDING`, `APPROVED`, `REJECTED` |
| uil_decided_by_id | BIGINT | yes | FK → `accounts_user` (SET_NULL) |
| uil_decided_at | TIMESTAMPTZ | yes | |
| uil_note | TEXT | no | Default empty |
| created_at / updated_at | TIMESTAMPTZ | no | |

Ordering: `-created_at, -id`. The uploaded appeal file is a `documents_document` row with `document_type='APPEAL_DOCUMENT'` and `change_request_id` set; the new placement created when UIL approves is recorded in audit metadata (`new_placement_id`) rather than a stored FK on this table.

CHECK constraints: `change_request_status_valid` (`status IN ('PENDING','AWAITING_UIL','APPROVED','REJECTED','WITHDRAWN')`), `change_request_coord_decision_valid` and `change_request_uil_decision_valid` (`PENDING`/`APPROVED`/`REJECTED`), and `change_request_state_valid` tying status to decision actors/timestamps (`PENDING` ⇒ no decisions; `AWAITING_UIL` ⇒ coordinator approved, UIL pending; `APPROVED` ⇒ both approved; `REJECTED` ⇒ coordinator rejected with UIL pending, or coordinator approved then UIL rejected; `WITHDRAWN` unconstrained). Partial unique `uniq_open_change_request_per_placement` on `(placement_id)` WHERE `status IN ('PENDING','AWAITING_UIL')`.

## 7. `logbooks`

### `logbooks_logentry`
| Column | Type | Null | Constraints / Notes |
|---|---|---|---|
| id | BIGSERIAL | no | PK |
| placement_id | BIGINT | no | FK → `placements_placement` (PROTECT) |
| entry_type | VARCHAR(10) | no | `DAILY` (default), `WEEKLY`; CHECK `logentry_type_valid` |
| entry_date | DATE | no | Gregorian; must fall within placement dates and ≤ today (service, A-34) |
| hours_worked | NUMERIC(5,1) | no | CHECK `logentry_hours_positive` (> 0); daily ≤ 24, weekly ≤ 168 (service) |
| activities | TEXT | no | Tasks/activities; non-empty (service) |
| issues | TEXT | no | Default empty; issues/learning notes |
| created_at / updated_at | TIMESTAMPTZ | no | Index `logentry_placement_date_idx` on `(placement_id, entry_date)` |

Ordering: `-entry_date, -id`. Multiple entries (daily/weekly) may share the same date; duplicate dates are allowed.

### `logbooks_logentryfeedback`
| Column | Type | Null | Constraints / Notes |
|---|---|---|---|
| id | BIGSERIAL | no | PK |
| log_entry_id | BIGINT | no | FK → `logbooks_logentry` (PROTECT) |
| author_id | BIGINT | no | FK → `accounts_advisor` (PROTECT) — must be currently assigned at write time (service) |
| comment | TEXT | no | Non-empty (service) |
| created_at | TIMESTAMPTZ | no | Append-only; ordering `created_at, id` |

### `logbooks_attendance`
| Column | Type | Null | Constraints / Notes |
|---|---|---|---|
| id | BIGSERIAL | no | PK |
| placement_id | BIGINT | no | FK → `placements_placement` (PROTECT) |
| attendance_date | DATE | no | UNIQUE `uniq_attendance_placement_date` together with `placement_id`; within placement dates and ≤ today (service, A-35) |
| status | VARCHAR(16) | no | `PRESENT`, `ABSENT_EXCUSED`, `ABSENT_UNEXCUSED` (default `ABSENT_UNEXCUSED`); CHECK `attendance_status_valid` |
| hours_worked | NUMERIC(4,1) | yes | Required when `PRESENT`, NULL for absences; CHECK `attendance_hours_valid` (NULL or > 0 and ≤ 24), `attendance_hours_presence`, `attendance_hours_absence` |
| remarks | TEXT | no | Default empty; reason for absence |
| recorded_by_id | BIGINT | yes | FK → `accounts_user` (SET_NULL) |
| classified_by_id | BIGINT | yes | FK → `accounts_user` (SET_NULL); set when absence status is changed by staff |
| classified_at | TIMESTAMPTZ | yes | |
| created_at / updated_at | TIMESTAMPTZ | no | Index `attendance_place_status_idx` on `(placement_id, status)` |

Ordering: `-attendance_date, -id`.

## 8. `evaluations`

### `evaluations_evaluationcriterion`
| Column | Type | Null | Constraints / Notes |
|---|---|---|---|
| id | BIGSERIAL | no | PK |
| code | VARCHAR(50) | no | UNIQUE; case-insensitive uniqueness enforced by the service |
| name | VARCHAR(150) | no | Required |
| description | TEXT | no | Default empty |
| max_score | NUMERIC(5,2) | no | CHECK `criterion_max_score_positive` (`max_score > 0`); lowering below an existing score rejected (service, A-37) |
| display_order | SMALLINT | no | Default 0; CHECK `criterion_display_order_nonnegative` (`display_order >= 0`) |
| is_active | BOOLEAN | no | Default TRUE; deactivate instead of delete (scores PROTECT) |
| created_at / updated_at | TIMESTAMPTZ | no | Ordering `display_order, id` |

Criteria are **master data, not official policy**. Demo seed data is labelled as placeholder pending validation (A-02); `seed_demo_criteria` inserts idempotent `[PLACEHOLDER]` rows without overwriting existing codes (A-37).

### `evaluations_midtermevaluation`
| Column | Type | Null | Constraints / Notes |
|---|---|---|---|
| id | BIGSERIAL | no | PK |
| placement_id | BIGINT | no | FK → `placements_placement` (PROTECT); placement must be `OFFICIAL` at write (service) |
| advisor_id | BIGINT | no | FK → `accounts_advisor` (PROTECT); must be an active assignment at write (service, A-36) |
| evaluation_date | DATE | no | Gregorian; within placement dates and ≤ today (service) |
| comments | TEXT | no | Non-empty; CHECK `midterm_comments_nonempty` |
| created_at / updated_at | TIMESTAMPTZ | no | Index `midterm_place_date_idx` on `(placement_id, evaluation_date)` |

Ordering: `-evaluation_date, -id`. Multiple check-in notes per placement are allowed; there is no update or delete endpoint. `EvaluationCriterion`, `SupervisorEvaluation` and `EvaluationScore` were added by migration `evaluations.0002_evaluationcriterion_supervisorevaluation_and_more` (Milestone 6).

### `evaluations_supervisorevaluation`
| Column | Type | Null | Constraints / Notes |
|---|---|---|---|
| id | BIGSERIAL | no | PK |
| placement_id | BIGINT | no | UNIQUE FK → `placements_placement` (PROTECT); one form per placement |
| supervisor_id | BIGINT | no | FK → `accounts_supervisor` (PROTECT); creator/owner of the form (must be active at own-company placement, A-38) |
| status | VARCHAR(10) | no | `DRAFT` (default), `SUBMITTED`; CHECK `supervisor_evaluation_status_valid` |
| evaluation_date | DATE | yes | Required at submit; within placement dates and ≤ today (`Africa/Addis_Ababa`) |
| comments | TEXT | no | Default empty; trimmed optional text |
| submitted_at | TIMESTAMPTZ | yes | Set once on submit; CHECK `supervisor_evaluation_state_valid` (`DRAFT` ⇒ NULL; `SUBMITTED` ⇒ `submitted_at` and `evaluation_date` non-null); edits locked afterwards |
| created_at / updated_at | TIMESTAMPTZ | no | Index `supeval_supervisor_status_idx` on `(supervisor_id, status)`; ordering `-created_at, -id` |

### `evaluations_evaluationscore`
| Column | Type | Null | Constraints / Notes |
|---|---|---|---|
| id | BIGSERIAL | no | PK |
| evaluation_id | BIGINT | no | FK → `evaluations_supervisorevaluation` (PROTECT) |
| criterion_id | BIGINT | no | FK → `evaluations_evaluationcriterion` (PROTECT) |
| score | NUMERIC(5,2) | no | CHECK `evaluation_score_nonnegative` (`score >= 0`); service checks `0 ≤ score ≤ criterion.max_score` and criterion active at write; UNIQUE `uniq_evaluation_criterion_score` on `(evaluation_id, criterion_id)`; ordering by criterion `display_order, criterion_id, id` |

## 9. `reports`

### `reports_finalreport` (Milestone 6, migration `reports.0001_initial`)
| Column | Type | Null | Constraints / Notes |
|---|---|---|---|
| id | BIGSERIAL | no | PK |
| placement_id | BIGINT | no | UNIQUE FK → `placements_placement` (PROTECT); one current report per placement |
| document_id | BIGINT | no | FK → `documents_document` (PROTECT); current submission (`Document.document_type = FINAL_REPORT`) |
| submitted_at | TIMESTAMPTZ | no | Auto-set on upload/resubmission |
| is_late | BOOLEAN | no | Default FALSE; `local_date(submitted_at in Africa/Addis_Ababa) > placement.report_deadline` (deadline day is on time) |
| late_acknowledged_by_id | BIGINT | yes | FK → `accounts_user` (SET_NULL); set once by the student's department Coordinator |
| late_acknowledged_at | TIMESTAMPTZ | yes | Required before final grading when `is_late`; reset on replacement report |
| created_at / updated_at | TIMESTAMPTZ | no | Index `finalreport_late_ack_idx` on `(is_late, late_acknowledged_at)`; ordering `-submitted_at, -id` |

Earlier report PDFs remain in `documents_document` with `superseded_at`/`superseded_by_id` set; nothing is deleted. `documents_document.doc_placement_owner` requires a `placement_id` for `FINAL_REPORT`.

## 10. `defenses`

### `defenses_defense`
| Column | Type | Null | Constraints / Notes |
|---|---|---|---|
| id | BIGSERIAL | no | PK |
| placement_id | BIGINT | no | FK → `placements_placement` (PROTECT) |
| scheduled_at | TIMESTAMPTZ | no | Stored UTC; displayed `Africa/Addis_Ababa` |
| venue | VARCHAR(200) | no | Room or meeting location/link |
| status | VARCHAR(10) | no | `SCHEDULED`, `COMPLETED`, `CANCELLED`; partial unique `placement_id` WHERE `status='SCHEDULED'` |
| outcome | VARCHAR(10) | yes | `PASSED`, `FAILED`; required when status COMPLETED (A-07) |
| notes | TEXT | no | Default empty; committee/outcome notes |
| scheduled_by_id | BIGINT | yes | FK → `accounts_user` (SET_NULL) |
| created_at / updated_at | TIMESTAMPTZ | no | |

Ordering: `-scheduled_at, -id`. Index `defense_placement_date_idx` on `(placement_id, scheduled_at)`.

CHECK/unique constraints: `defense_status_valid` (`status IN ('SCHEDULED','COMPLETED','CANCELLED')`), `defense_outcome_valid` (`outcome IS NULL OR outcome IN ('PASSED','FAILED')`), `defense_state_valid` (`SCHEDULED` ⇒ outcome NULL; `COMPLETED` ⇒ outcome non-null `PASSED`/`FAILED`; `CANCELLED` ⇒ outcome NULL), partial unique `uniq_scheduled_defense_per_placement` on `(placement_id)` WHERE `status = 'SCHEDULED'`. Rows are never deleted.

## 11. `documents`

### `documents_document`
| Column | Type | Null | Constraints / Notes |
|---|---|---|---|
| id | BIGSERIAL | no | PK |
| document_type | VARCHAR(24) | no | `REQUEST_LETTER`, `ACCEPTANCE_LETTER`, `APPEAL_DOCUMENT`, `FINAL_REPORT`, `COMPLETION_CERTIFICATE`, `OTHER` |
| application_id | BIGINT | yes | FK → `applications_application` (PROTECT) |
| placement_id | BIGINT | yes | FK → `placements_placement` (PROTECT) |
| change_request_id | BIGINT | yes | FK → `placements_placementchangerequest` (PROTECT), indexed; set only for `APPEAL_DOCUMENT` |
| original_filename | VARCHAR(255) | no | Sanitized basename only, for display/`Content-Disposition` |
| file | VARCHAR(255) | no | Randomized path `documents/<YYYY>/<MM>/<uuid>.<ext>` under private media root (never exposed as static URL) |
| content_type | VARCHAR(100) | no | Validated MIME type |
| size_bytes | BIGINT | no | Validated against limit |
| sha256 | CHAR(64) | no | Integrity checksum of stored bytes |
| is_generated | BOOLEAN | no | TRUE for system-generated PDFs |
| is_late | BOOLEAN | no | TRUE when submitted after governing deadline |
| uploaded_by_id | BIGINT | yes | FK → `accounts_user` (SET_NULL) |
| superseded_at | TIMESTAMPTZ | yes | Set when a newer version replaces this file for the same role |
| superseded_by_id | BIGINT | yes | Self FK → `documents_document` (SET_NULL) |
| created_at | TIMESTAMPTZ | no | |

CHECK constraints: `doc_request_letter_owner` — `REQUEST_LETTER` requires `application_id`, `placement_id IS NULL` and `is_generated = TRUE`; `doc_acceptance_owner` — `ACCEPTANCE_LETTER` requires `application_id` and `placement_id IS NULL`; `doc_placement_owner` — `FINAL_REPORT` / `COMPLETION_CERTIFICATE` require `placement_id`; `doc_appeal_owner` (Milestone 7) — `APPEAL_DOCUMENT` requires `change_request_id` with `application_id IS NULL` and `placement_id IS NULL`; `document_type_valid` — `document_type IN ('REQUEST_LETTER','ACCEPTANCE_LETTER','APPEAL_DOCUMENT','FINAL_REPORT','COMPLETION_CERTIFICATE','OTHER')`.
Indexes: `document_type`, `created_at`, FK indexes on `application_id`, `placement_id`, `change_request_id`; the partial current-document lookup (superseded_at IS NULL) is filtered in selectors.
Supersession: when a newer `REQUEST_LETTER` is generated or a newer `ACCEPTANCE_LETTER` is uploaded for the same application, the previous current row is kept with `superseded_at` and `superseded_by_id` pointing at the replacement; files are never overwritten on disk.

### `documents_completioncertificate`
| Column | Type | Null | Constraints / Notes |
|---|---|---|---|
| id | BIGSERIAL | no | PK |
| placement_id | BIGINT | no | UNIQUE FK → `placements_placement` (PROTECT) |
| document_id | BIGINT | no | FK → `documents_document` (PROTECT); latest generated PDF |
| certificate_number | VARCHAR(50) | no | UNIQUE; format `AMU-IMS-CERT-<YYYY>-<sequential>` (implementation detail, not official numbering) (A-14) |
| issued_by_id | BIGINT | yes | FK → `accounts_user` (SET_NULL) |
| issued_at | TIMESTAMPTZ | no | Generated when grade finalized |
| created_at / updated_at | TIMESTAMPTZ | no | |

Ordering: `-issued_at, -id`. The `placement_id` UNIQUE constraint enforces one certificate per placement; `certificate_number` is globally UNIQUE. Rows are created only inside grade finalization and are immutable (admin is read-only; no update/delete API). Generated PDF bytes are stored as a `Document(COMPLETION_CERTIFICATE, placement, is_generated=True)` under the private media root with SHA-256.

## 12. `grading`

### `grading_finalgrade`
| Column | Type | Null | Constraints / Notes |
|---|---|---|---|
| placement_id | BIGINT | no | PK, FK → `placements_placement` (PROTECT) — 1:1 |
| status | VARCHAR(12) | no | `PROVISIONAL`, `PROPOSED`, `FINALIZED` |
| letter_grade | VARCHAR(5) | no | Non-empty; not mapped to numbers by the system (A-03); must be `F` when absence failure active |
| numeric_score | NUMERIC(5,2) | yes | CHECK `0 ≤ numeric_score ≤ 100` if present |
| provisional_reason | TEXT | no | Default empty; required for `PROVISIONAL` |
| remarks | TEXT | no | Default empty |
| entered_by_id | BIGINT | yes | FK → `accounts_user` (SET_NULL) |
| entered_at | TIMESTAMPTZ | no | |
| finalized_by_id | BIGINT | yes | FK → `accounts_user` (SET_NULL) |
| finalized_at | TIMESTAMPTZ | yes | |
| updated_at | TIMESTAMPTZ | no | |

Ordering: `-updated_at, -placement_id`. CHECK constraints: `final_grade_status_valid` (`status IN ('PROVISIONAL','PROPOSED','FINALIZED')`), `final_grade_letter_nonempty` (`letter_grade > ''`), `final_grade_numeric_score_range` (`numeric_score IS NULL OR (numeric_score >= 0 AND numeric_score <= 100)`), and `final_grade_state_valid` (`PROVISIONAL` ⇒ non-empty `provisional_reason`, no finalizer; `PROPOSED` ⇒ no finalizer; `FINALIZED` ⇒ `finalized_by` and `finalized_at` non-null). Finalized rows are immutable in Milestone 7.

## 13. `notifications`

### `notifications_notification`
| Column | Type | Null | Constraints / Notes |
|---|---|---|---|
| id | BIGSERIAL | no | PK |
| recipient_id | BIGINT | no | FK → `accounts_user` (PROTECT) |
| category | VARCHAR(40) | no | `APPLICATION`, `PLACEMENT`, `LOGBOOK`, `ATTENDANCE`, `EVALUATION`, `REPORT`, `DEFENSE`, `GRADE`, `CERTIFICATE`, `ACCOUNT`, `ELIGIBILITY` |
| title | VARCHAR(200) | no | |
| message | TEXT | no | |
| link | VARCHAR(255) | no | Default empty; frontend route hint |
| dedupe_key | VARCHAR(120) | yes | Partial unique `(recipient_id, dedupe_key)` WHERE NOT NULL |
| is_read | BOOLEAN | no | Default FALSE |
| read_at | TIMESTAMPTZ | yes | |
| created_at | TIMESTAMPTZ | no | Index `(recipient_id, is_read, created_at)` |

## 14. `audit`

### `audit_auditlog`
| Column | Type | Null | Constraints / Notes |
|---|---|---|---|
| id | BIGSERIAL | no | PK |
| actor_id | BIGINT | yes | FK → `accounts_user` (SET_NULL); NULL for system actions |
| actor_role | VARCHAR(20) | no | Role snapshot at action time |
| action | VARCHAR(80) | no | Dotted verb, e.g., `application.approved`, `auth.login` |
| entity_type | VARCHAR(80) | no | Model label, e.g., `applications.Application` |
| entity_id | VARCHAR(64) | no | Primary key as text (supports varied keys) |
| summary | TEXT | no | Human-readable description |
| metadata | JSONB | no | Default `{}`; before/after values, reasons, extra context |
| ip_address | INET | yes | Client IP when available |
| user_agent | VARCHAR(255) | no | Default empty |
| created_at | TIMESTAMPTZ | no | Indexed; immutable (no update/delete API) |

## 15. Entity ↔ requirement mapping notes

- `Coordinator`, `Advisor`, `Supervisor`, `Student` are logical entities implemented as profile tables (one-to-one with `User`), giving a single authentication table and five role types.
- `FinalReport` is a separate relation referencing `Document` (rather than only a path on `Application`/`Placement`) so deadlines, lateness, and acknowledgement are attributable and version history stays in `Document`.
- `SupervisorEvaluation` uses normalized `EvaluationScore` rows instead of `Score1…ScoreN` to satisfy 1NF/2NF and permit data-driven criteria.
- `AdvisorAssignment` replaces stored `advisor_id` columns on `Student`/`Placement`, preserving history required by rules 7–8.
