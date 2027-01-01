# Database Design — AMU Internship Management System

> Status: **Milestone 1 finalized logical design, implemented through Milestone 8** (implements the 3NF requirement; physical Django models are added incrementally per milestone; Milestone 8 added no schema changes). Any change requires updating this document and the data dictionary. Milestone 5 implemented `placements_advisorassignment`, `logbooks_logentry`, `logbooks_logentryfeedback`, `logbooks_attendance` and `evaluations_midtermevaluation`; Milestone 6 implemented `evaluations_evaluationcriterion`, `evaluations_supervisorevaluation`, `evaluations_evaluationscore` and `reports_finalreport`; Milestone 7 implemented `defenses_defense`, `grading_finalgrade`, `documents_completioncertificate`, `placements_placementchangerequest`, and the `documents_document.change_request` link with `doc_appeal_owner`; see `docs/milestone-5-report.md` through `docs/milestone-8-report.md`.

## 1. Design principles

1. **PostgreSQL + Django ORM only.** All dates/timestamps are stored in Gregorian format (UTC timestamps, `Africa/Addis_Ababa` display timezone).
2. **3NF.** Every non-key attribute depends on the whole primary key and nothing but the key. Derived values called out in the requirements (student department, placement company, placement student, current advisor) are exposed through relations/properties, not duplicated columns.
3. **History is preserved.** Business records and documents are never hard-deleted once created; Django `PROTECT` foreign keys prevent accidental cascading deletes. Account and master-data deactivation uses `is_active`. Status changes and reassignments append audit/history rows.
4. **Constraints at two levels.** Conditional `UniqueConstraint`s, `CheckConstraint`s and `PROTECT` FKs enforce invariants in PostgreSQL; services additionally enforce cross-table and role-dependent rules inside transactions (`select_for_update`).
5. **Custom user model first.** The first migration of the project will create `accounts.User` before any `migrate` runs (`AUTH_USER_MODEL = "accounts.User"`).

## 2. Conceptual ERD

```mermaid
erDiagram
    USER ||--o| STUDENT : "has profile"
    USER ||--o| COORDINATOR : "has profile"
    USER ||--o| ADVISOR : "has profile"
    USER ||--o| SUPERVISOR : "has profile"
    USER ||--o{ NOTIFICATION : receives
    USER ||--o{ AUDIT_LOG : performs

    DEPARTMENT ||--o{ ACADEMIC_PROGRAM : offers
    DEPARTMENT ||--o{ COORDINATOR : managed_by
    DEPARTMENT ||--o{ ADVISOR : employs
    ACADEMIC_PROGRAM ||--o{ STUDENT : enrolls

    COMPANY ||--o{ SUPERVISOR : employs
    COMPANY ||--o{ POSITION : posts

    STUDENT ||--o{ APPLICATION : submits
    POSITION ||--o{ APPLICATION : receives
    APPLICATION ||--o| PLACEMENT : becomes

    PLACEMENT ||--o{ ADVISOR_ASSIGNMENT : history
    ADVISOR ||--o{ ADVISOR_ASSIGNMENT : serves
    PLACEMENT ||--o{ LOG_ENTRY : records
    LOG_ENTRY ||--o{ LOG_ENTRY_FEEDBACK : reviewed_by
    ADVISOR ||--o{ LOG_ENTRY_FEEDBACK : writes
    PLACEMENT ||--o{ ATTENDANCE : tracks
    PLACEMENT ||--o{ MIDTERM_EVALUATION : checked_in
    ADVISOR ||--o{ MIDTERM_EVALUATION : writes
    PLACEMENT ||--o| SUPERVISOR_EVALUATION : evaluated
    SUPERVISOR ||--o{ SUPERVISOR_EVALUATION : submits
    SUPERVISOR_EVALUATION ||--o{ EVALUATION_SCORE : contains
    EVALUATION_CRITERION ||--o{ EVALUATION_SCORE : scored_by
    PLACEMENT ||--o| FINAL_REPORT : produces
    PLACEMENT ||--o{ DEFENSE : scheduled
    PLACEMENT ||--o| FINAL_GRADE : graded
    PLACEMENT ||--o| COMPLETION_CERTIFICATE : certifies
    PLACEMENT ||--o{ PLACEMENT_CHANGE_REQUEST : appeals
    POSITION ||--o{ PLACEMENT_CHANGE_REQUEST : targets

    APPLICATION ||--o{ DOCUMENT : evidence
    PLACEMENT ||--o{ DOCUMENT : evidence
    PLACEMENT_CHANGE_REQUEST ||--o{ DOCUMENT : evidence
```

## 3. Logical ERD (keys and cardinalities)

```mermaid
erDiagram
    ACCOUNTS_USER {
        bigint id PK
        varchar username UK
        varchar email UK
        varchar full_name
        varchar role "STUDENT|COORDINATOR|UIL_ADMIN|ADVISOR|SUPERVISOR"
        bool is_active
        bool must_change_password
        varchar password "Argon2 hash"
        timestamptz date_joined
        timestamptz last_login
    }
    DEPARTMENTS_DEPARTMENT {
        bigint id PK
        varchar name UK
        varchar code UK
        bool is_active
    }
    DEPARTMENTS_ACADEMICPROGRAM {
        bigint id PK
        bigint department_id FK
        varchar name
        varchar code UK
        bool is_active
    }
    ACCOUNTS_STUDENT {
        bigint id PK
        bigint user_id FK,UK
        bigint program_id FK
        varchar student_number UK
        varchar academic_year
        varchar eligibility_status "PENDING|ELIGIBLE|INELIGIBLE"
        text eligibility_note
        bigint eligibility_verified_by_id FK
        timestamptz eligibility_verified_at
    }
    ACCOUNTS_COORDINATOR {
        bigint id PK
        bigint user_id FK,UK
        bigint department_id FK
    }
    ACCOUNTS_ADVISOR {
        bigint id PK
        bigint user_id FK,UK
        bigint department_id FK
    }
    COMPANIES_COMPANY {
        bigint id PK
        varchar name UK
        varchar industry
        varchar location
        varchar contact_person
        varchar contact_email
        varchar contact_phone
        varchar organization_type
        bool is_active
    }
    ACCOUNTS_SUPERVISOR {
        bigint id PK
        bigint user_id FK,UK
        bigint company_id FK
        varchar job_title
    }
    OPPORTUNITIES_POSITION {
        bigint id PK
        bigint company_id FK
        varchar title
        text description
        text requirements
        smallint duration_weeks
        smallint year
        smallint semester
        smallint slots
        varchar status "ACTIVE|RETIRED"
        date application_deadline
    }
    APPLICATIONS_APPLICATION {
        bigint id PK
        bigint student_id FK
        bigint position_id FK
        varchar status "PENDING|APPROVED|REJECTED|PLACED|CANCELLED"
        timestamptz applied_at
        bigint reviewed_by_id FK
        timestamptz reviewed_at
        text decision_note
    }
    PLACEMENTS_PLACEMENT {
        bigint id PK
        bigint application_id FK,UK
        date start_date
        date end_date
        varchar status "PENDING_ENDORSEMENT|OFFICIAL|COMPLETED|CANCELLED"
        date report_deadline
        bool absence_failure_triggered
        bigint verified_by_id FK
        timestamptz verified_at
        bigint uil_endorsed_by_id FK
        timestamptz uil_endorsed_at
        timestamptz cancelled_at
        text cancellation_reason
        timestamptz completed_at
    }
    PLACEMENTS_ADVISORASSIGNMENT {
        bigint id PK
        bigint placement_id FK
        bigint advisor_id FK
        bigint assigned_by_id FK
        timestamptz assigned_at
        timestamptz ended_at
        bool is_active
        text change_reason
    }
    LOGBOOKS_LOGENTRY {
        bigint id PK
        bigint placement_id FK
        varchar entry_type "DAILY|WEEKLY"
        date entry_date
        numeric hours_worked
        text activities
        text issues
        timestamptz created_at
        timestamptz updated_at
    }
    LOGBOOKS_LOGENTRYFEEDBACK {
        bigint id PK
        bigint log_entry_id FK
        bigint author_id FK
        text comment
        timestamptz created_at
    }
    LOGBOOKS_ATTENDANCE {
        bigint id PK
        bigint placement_id FK
        date attendance_date
        varchar status "PRESENT|ABSENT_EXCUSED|ABSENT_UNEXCUSED"
        numeric hours_worked
        text remarks
        bigint recorded_by_id FK
        bigint classified_by_id FK
        timestamptz classified_at
    }
    EVALUATIONS_MIDTERMEVALUATION {
        bigint id PK
        bigint placement_id FK
        bigint advisor_id FK
        date evaluation_date
        text comments
    }
    EVALUATIONS_EVALUATIONCRITERION {
        bigint id PK
        varchar code UK
        varchar name
        text description
        numeric max_score
        smallint display_order
        bool is_active
    }
    EVALUATIONS_SUPERVISOREVALUATION {
        bigint id PK
        bigint placement_id FK,UK
        bigint supervisor_id FK
        varchar status "DRAFT|SUBMITTED"
        date evaluation_date
        text comments
        timestamptz submitted_at
    }
    EVALUATIONS_EVALUATIONSCORE {
        bigint id PK
        bigint evaluation_id FK
        bigint criterion_id FK
        numeric score
    }
    REPORTS_FINALREPORT {
        bigint id PK
        bigint placement_id FK,UK
        bigint document_id FK
        timestamptz submitted_at
        bool is_late
        bigint late_acknowledged_by_id FK
        timestamptz late_acknowledged_at
    }
    DEFENSES_DEFENSE {
        bigint id PK
        bigint placement_id FK
        timestamptz scheduled_at
        varchar venue
        varchar status "SCHEDULED|COMPLETED|CANCELLED"
        varchar outcome "PASSED|FAILED"
        text notes
        bigint scheduled_by_id FK
    }
    GRADING_FINALGRADE {
        bigint placement_id PK,FK
        varchar status "PROVISIONAL|PROPOSED|FINALIZED"
        varchar letter_grade
        numeric numeric_score
        text provisional_reason
        text remarks
        bigint entered_by_id FK
        timestamptz entered_at
        bigint finalized_by_id FK
        timestamptz finalized_at
    }
    DOCUMENTS_DOCUMENT {
        bigint id PK
        varchar document_type
        bigint application_id FK
        bigint placement_id FK
        bigint change_request_id FK "added in Milestone 7"
        varchar original_filename
        varchar file
        varchar content_type
        bigint size_bytes
        varchar sha256
        bool is_generated
        bool is_late
        bigint uploaded_by_id FK
        timestamptz superseded_at
        bigint superseded_by_id FK
        timestamptz created_at
    }
    DOCUMENTS_COMPLETIONCERTIFICATE {
        bigint id PK
        bigint placement_id FK,UK
        bigint document_id FK
        varchar certificate_number UK
        bigint issued_by_id FK
        timestamptz issued_at
    }
    PLACEMENTS_PLACEMENTCHANGEREQUEST {
        bigint id PK
        bigint placement_id FK
        bigint requested_position_id FK
        text reason
        varchar status "PENDING|AWAITING_UIL|APPROVED|REJECTED|WITHDRAWN"
        varchar coordinator_decision "PENDING|APPROVED|REJECTED"
        bigint coordinator_decided_by_id FK
        timestamptz coordinator_decided_at
        text coordinator_note
        varchar uil_decision "PENDING|APPROVED|REJECTED"
        bigint uil_decided_by_id FK
        timestamptz uil_decided_at
        text uil_note
    }
    NOTIFICATIONS_NOTIFICATION {
        bigint id PK
        bigint recipient_id FK
        varchar category
        varchar title
        text message
        varchar link
        varchar dedupe_key
        bool is_read
        timestamptz read_at
        timestamptz created_at
    }
    AUDIT_AUDITLOG {
        bigint id PK
        bigint actor_id FK
        varchar action
        varchar entity_type
        varchar entity_id
        text summary
        jsonb metadata
        inet ip_address
        timestamptz created_at
    }
```

All tables also carry `created_at` / `updated_at` where meaningful (omitted above for readability; see data dictionary).

## 4. Unique constraints and conditional constraints

| Table | Constraint | Type | Purpose |
|---|---|---|---|
| `accounts_user` | `username` | UNIQUE | FR-01 login identifier |
| `accounts_user` | `email` | UNIQUE | Contact / unique identity |
| `accounts_student` | `user_id`, `student_number` | UNIQUE | One profile per user; unique student ID |
| `accounts_coordinator/advisor/supervisor` | `user_id` | UNIQUE | One profile per user |
| `departments_department` | `name`, `code` | UNIQUE | Master data integrity |
| `departments_academicprogram` | `code`; `(department_id, name)` | UNIQUE | Master data integrity |
| `companies_company` | `Lower(name)` | UNIQUE (functional index) | Prevent duplicate host organizations |
| `accounts_student` | `eligibility_status IN ('PENDING','ELIGIBLE','INELIGIBLE')` | CHECK | Defense in depth alongside service rules |
| `opportunities_position` | `slots >= 1`, `duration_weeks > 0`, `year >= 1`, `semester IN (1,2)`, `status IN ('ACTIVE','RETIRED')` | CHECK | Valid posting data and lifecycle |
| `applications_application` | `(student_id, position_id)` WHERE `status IN ('PENDING','APPROVED')` | PARTIAL UNIQUE | Rule 1: no duplicate active application per position (FR-07) |
| `applications_application` | `(student_id)` WHERE `status IN ('APPROVED','PLACED')` | PARTIAL UNIQUE | Rule 2: at most one reserved/official placement pipeline per student |
| `placements_placement` | `application_id`; `end_date > start_date` | UNIQUE, CHECK | One placement per application; valid period |
| `placements_placement` | `status IN ('PENDING_ENDORSEMENT','OFFICIAL','COMPLETED','CANCELLED')` | CHECK | Lifecycle defense in depth (A-30) |
| `placements_placement` | report deadline if present must be `>= start_date` | CHECK | Data sanity |
| `applications_application` | `status IN ('PENDING','APPROVED','REJECTED','PLACED','CANCELLED')` | CHECK | Lifecycle defense in depth |
| `placements_advisorassignment` | `(placement_id)` WHERE `is_active = true` | PARTIAL UNIQUE | One active advisor per placement; history rows unlimited |
| `placements_advisorassignment` | `(is_active AND ended_at IS NULL) OR (NOT is_active AND ended_at IS NOT NULL)` | CHECK | Assignment state consistency (`advisor_assignment_state_valid`) |
| `logbooks_logentry` | `entry_type IN ('DAILY','WEEKLY')`, `hours_worked > 0` | CHECK | Valid entry type and positive hours (`logentry_type_valid`, `logentry_hours_positive`); daily/weekly caps enforced in service |
| `logbooks_attendance` | `(placement_id, attendance_date)` | UNIQUE | One attendance record per day |
| `logbooks_attendance` | `status IN (...)`; `hours_worked IS NULL OR (hours_worked > 0 AND hours_worked <= 24)`; PRESENT requires hours; absence forbids hours | CHECK | Attendance status/hours integrity (`attendance_status_valid`, `attendance_hours_valid`, `attendance_hours_presence`, `attendance_hours_absence`) |
| `evaluations_midtermevaluation` | `NOT (comments = '')` | CHECK | Non-empty check-in comments (`midterm_comments_nonempty`) |
| `evaluations_evaluationcriterion` | `max_score > 0`; `display_order >= 0` | CHECK | Positive weight and non-negative ordering (`criterion_max_score_positive`, `criterion_display_order_nonnegative`); case-insensitive `code` uniqueness enforced in service |
| `evaluations_supervisorevaluation` | `placement_id` | UNIQUE | One evaluation form per placement |
| `evaluations_supervisorevaluation` | `status IN ('DRAFT','SUBMITTED')`; DRAFT ⇒ `submitted_at IS NULL`, SUBMITTED ⇒ `submitted_at`/`evaluation_date` non-null | CHECK | Status and draft/submitted state consistency (`supervisor_evaluation_status_valid`, `supervisor_evaluation_state_valid`) |
| `evaluations_evaluationscore` | `(evaluation_id, criterion_id)` | UNIQUE | One score per criterion |
| `evaluations_evaluationscore` | `score >= 0` | CHECK | Non-negative score (`evaluation_score_nonnegative`); upper bound `<= criterion.max_score` enforced in service against current criteria |
| `reports_finalreport` | `placement_id` | UNIQUE | One current final report record per placement |
| `grading_finalgrade` | `placement_id` (PK) | UNIQUE | 1:1 with placement |
| `grading_finalgrade` | `final_grade_status_valid`, `final_grade_letter_nonempty`, `final_grade_numeric_score_range`, `final_grade_state_valid` | CHECK | Status enum; non-empty letter; `0 <= numeric_score <= 100` when present; provisional requires non-empty reason and no finalizer, proposed has no finalizer, finalized requires finalizer/timestamp |
| `documents_completioncertificate` | `placement_id`; `certificate_number` | UNIQUE | One certificate per placement; globally unique number |
| `documents_document` | `doc_request_letter_owner`, `doc_acceptance_owner`, `doc_placement_owner`, `doc_appeal_owner`, `document_type_valid` | CHECK | Request letter: generated + `application_id` only; acceptance letter: `application_id` only; final report/certificate: `placement_id` required; appeal document: `change_request_id` only; valid type enum |
| `defenses_defense` | `(placement_id)` WHERE `status = 'SCHEDULED'` | PARTIAL UNIQUE | At most one pending defense per placement (`uniq_scheduled_defense_per_placement`) |
| `defenses_defense` | `defense_status_valid`, `defense_outcome_valid`, `defense_state_valid` | CHECK | Status/outcome enums; outcome NULL for `SCHEDULED`/`CANCELLED` and `PASSED`/`FAILED` for `COMPLETED` |
| `placements_placementchangerequest` | `(placement_id)` WHERE `status IN ('PENDING','AWAITING_UIL')` | PARTIAL UNIQUE | One open change appeal per placement (`uniq_open_change_request_per_placement`) |
| `placements_placementchangerequest` | `change_request_status_valid`, `change_request_coord_decision_valid`, `change_request_uil_decision_valid`, `change_request_state_valid` | CHECK | Status/decision enums; status tied to decision actors/timestamps and approval progression |
| `notifications_notification` | `(recipient_id, dedupe_key)` WHERE `dedupe_key IS NOT NULL` | PARTIAL UNIQUE | Prevent duplicate automated alerts |
| Enum columns | `status IN (...)` | CHECK | Defense in depth alongside Django `choices` |

Reserved slots for a position are **not stored**; they are computed as `COUNT(applications WHERE position_id = X AND status IN ('APPROVED','PLACED'))` while holding a row lock on the position during approval (avoids a denormalized counter drifting).

## 5. Indexes

| Table | Index | Reason |
|---|---|---|
| `accounts_user` | `(role)`, `(is_active)` | Role-scoped admin lists and login checks |
| `accounts_student` | `(program_id)`, `(eligibility_status)` | Department roster, eligibility filters |
| `accounts_coordinator/advisor` | `(department_id)` | Department scoping of rosters/assignment |
| `accounts_supervisor` | `(company_id)` | Company intern lists |
| `companies_company` | `(is_active, industry)`, `(is_active, location)` | FR-06 filters |
| `opportunities_position` | `(status, year, semester)`, `(company_id)`, `(status, title)` | Student opportunity search (FR-06) |
| `applications_application` | `(student_id, status)`, `(position_id, status)`, `(status, applied_at)` | Dashboards, slot counts, review queues |
| `placements_placement` | `(status, end_date)`, `(status, report_deadline)` | Monitoring, missing-evaluation checks |
| `placements_advisorassignment` | `(advisor_id, is_active)`, `(placement_id, assigned_at)` | Advisor caseload and history |
| `logbooks_logentry` | `(placement_id, entry_date)` | Chronological log listing |
| `logbooks_attendance` | `(placement_id, status)` | Unexcused-absence count |
| `evaluations_midtermevaluation` | `(placement_id, evaluation_date)` | Chronological check-in listing |
| `evaluations_supervisorevaluation` | `(supervisor_id, status)` | Supervisor dashboard (`supeval_supervisor_status_idx`) |
| `reports_finalreport` | `(is_late, late_acknowledged_at)` | Late-report acknowledgement queue (`finalreport_late_ack_idx`) |
| `defenses_defense` | `(placement_id, scheduled_at)` (`defense_placement_date_idx`) | Defense history; future-schedule lookups |
| `documents_document` | `(document_type)`, `(application_id)`, `(placement_id)`, `(change_request_id)`, `(created_at)` | Document listing by owner entity |
| `notifications_notification` | `(recipient_id, is_read, created_at)` | Unread badge and inbox |
| `audit_auditlog` | `(entity_type, entity_id)`, `(actor_id, created_at)`, `(created_at)` | Entity history, actor activity, export window |

## 6. 3NF verification (summary)

| Relation | Candidate key(s) | Non-key attributes depend on | 3NF issue addressed |
|---|---|---|---|
| `User` | `id`; `username`; `email` | the whole key only | — |
| `Student` | `id`; `student_number`; `user_id` | no `department_id`: derived through `program_id → AcademicProgram.department_id` | Removed transitive dependency (docx listed Department + Program) |
| `AcademicProgram` | `id`; `code`; `(department_id, name)` | all attributes describe the program | — |
| `Coordinator` / `Advisor` | `id`; `user_id` | `department_id` is a direct fact of the faculty profile | — |
| `Supervisor` | `id`; `user_id` | `company_id` is a direct fact of the company supervisor | — |
| `Position` | `id` | all attributes describe the position | Reserved count not stored (aggregate) |
| `Application` | `id`; `(student_id, position_id)` for active rows | status/decision fields describe this application | — |
| `Placement` | `id`; `application_id` | student/company/title are **not stored**: derived via `application → student` and `application → position → company` | Removed transitive dependencies in docx Placement |
| `AdvisorAssignment` | `id` | advisor, placement, assignment interval, actor | Advisor history separated from Placement (docx listed AdvisorID on Student/Placement) |
| `LogEntry` / `Attendance` | `id` | describe one placement event | — |
| `SupervisorEvaluation` / `EvaluationScore` | `id` / `(evaluation_id, criterion_id)` | repeating scores normalized into child rows | Replaces `Score1…ScoreN` repeating group (1NF) |
| `FinalReport` | `id`; `placement_id` | document and submission metadata | File metadata kept once in `Document` |
| `Defense` | `id` | describes one scheduled/completed/cancelled attempt for a placement | Attempt history preserved as separate rows |
| `FinalGrade` | `placement_id` | one grade record per placement | — |
| `PlacementChangeRequest` | `id` | describes one appeal for a placement and target position | — |
| `CompletionCertificate` | `id`; `placement_id`; `certificate_number` | one certificate per placement, unique number | References generated `Document` instead of duplicating PDF metadata |
| `Document` | `id` | upload metadata + optional owner FK | File path stored once, referenced by `FinalReport` / `CompletionCertificate`; optional `change_request` owner for appeal documents |
| `Notification` | `id` | describes one message to one recipient | — |
| `AuditLog` | `id` | immutable event fact | — |

No repeating groups remain; every relation is in 3NF.

## 7. Transactional business operations

Each operation below runs in `transaction.atomic()` and acquires row locks where noted; audit and notification rows are written in the same transaction (notifications that must not be lost are created before commit).

| Operation | Locks / checks | Writes |
|---|---|---|
| Create / update / retire / activate position | Lock position row on update/transition; actor UIL Admin; company active for create and activation; slots >= reserved | `Position`, audit |
| Verify / reclassify eligibility | Lock student row (`select_for_update`); actor coordinator of student's department; active student; target status differs | `Student` eligibility/verifier fields, audit, notification |
| Submit application | Lock position + student row (`select_for_update(of=("self",))`); position `ACTIVE` and company active else 404; deadline not passed in `Africa/Addis_Ababa` (`today <= application_deadline`, A-21/A-26); reserved < slots; no APPROVED/PLACED app; no active app for position; student not `INELIGIBLE` (A-25) | `Application(PENDING)`, notification to student + active department coordinators, audit |
| Approve application | Lock application → position → student row; actor is coordinator of student's department (other dept 404); active account; student `ELIGIBLE`; position ACTIVE + company active; no other APPROVED/PLACED app; reserved < slots | `Application → APPROVED`, decision fields, request letter `Document(REQUEST_LETTER, is_generated=True)` superseding prior, audit `document.generated` + `application.approved`, notification |
| Reject application | Lock application; coordinator dept check; must be `PENDING`; reason required | `Application → REJECTED`, audit, notification |
| Withdraw pending application | Lock application; owning student; `PENDING` only | `Application → CANCELLED` (note "Withdrawn by student."), audit |
| Release approved application (`POST /api/applications/<id>/cancel/`) | Lock application; coordinator dept check; `APPROVED`; no placement record exists (cancel the placement instead); reason required | `Application → CANCELLED`, decision fields, reserved slot released, audit `application.cancelled`, notification |
| Regenerate request letter (`POST /api/applications/<id>/request-letter/`) | Coordinator dept check; application `APPROVED` or `PLACED` | New `Document(REQUEST_LETTER, is_generated=True)`, previous current letter superseded, audit `document.generated` |
| Upload acceptance letter | Lock application; owning student; status `APPROVED` and no placement record; file validation (extension/MIME/magic/size) | `Document(ACCEPTANCE_LETTER)` under private randomized path with SHA-256; previous current letter superseded; audit `document.uploaded`, notification to active department coordinators |
| Verify acceptance / create placement | Lock application → position → student row; coordinator dept check; no existing placement; current acceptance letter exists; dates `end_date > start_date` (A-29) | If UIL endorsement not required (default C-04): `Placement(OFFICIAL)` + `Application → PLACED` + other PENDING applications auto-cancelled (audited each) + notification. If `REQUIRE_UIL_PLACEMENT_ENDORSEMENT=true`: `Placement(PENDING_ENDORSEMENT)`, application stays `APPROVED`, notification to student + active UIL admins. Audit `placement.created` |
| Endorse placement (`POST /api/placements/<id>/endorse/`) | UIL Admin; lock placement → application; `PENDING_ENDORSEMENT` → `OFFICIAL` + `Application → PLACED` + auto-cancel other PENDING apps; `OFFICIAL` without endorsement records endorsement fields only (A-30) | Endorsement fields, status/application updates, audit `placement.endorsed`, notification |
| Assign / reassign advisor | Lock placement + active `AdvisorAssignment` rows; coordinator dept check; placement `OFFICIAL`; active `ADVISOR` in student's department; reassignment requires reason and a different advisor; same advisor rejected | Close old assignment (`ended_at`, `is_active=False`), insert new active row, audit `placement.advisor_assigned`, notifications to new advisor, previous advisor and student |
| Cancel placement | Lock placement → application; coordinator dept check; status `OFFICIAL` or `PENDING_ENDORSEMENT`; reason required (A-31); lock active `AdvisorAssignment` rows | Close active advisor assignments, `Placement → CANCELLED` (+`cancelled_at`, `cancellation_reason`; ended assignment ids in audit metadata), `Application → CANCELLED` (slot released), audit `placement.cancelled`, notification |
| Submit company change request | Lock placement; owning student; placement `OFFICIAL`; no open request for placement; target position exists, `ACTIVE`, active company, different company, free slot, and no active application by the student for it; shared upload validator (PDF/JPG/PNG) | `PlacementChangeRequest(PENDING)`, private `Document(APPEAL_DOCUMENT, change_request)` with SHA-256, audit `placement.change_requested`, notifications to active department coordinators |
| Coordinator change-request decision | Lock request; own-department Coordinator; status `PENDING`; rejection requires note (max 2000) | Approval → `AWAITING_UIL`; rejection → `REJECTED`; original placement/application unchanged; audit, student notification (and UIL notifications on approval) |
| UIL change-request rejection | Lock placement then request; active UIL Admin; status `AWAITING_UIL`; rejection requires note (max 2000) | Request `REJECTED` with UIL decision fields; original placement remains in force; audit, student and active department coordinator notifications |
| UIL change-request approval (company change) | Lock placement → request → old application → target position; active UIL Admin; request `AWAITING_UIL`; old placement `OFFICIAL` and old application `PLACED`; target position revalidated (`ACTIVE`, active company, different company, free slot, no active student application) | Close active `AdvisorAssignment` rows on old placement; cancel old placement/application with recorded reasons; create new `PLACED` application and `OFFICIAL` placement for target position with same `start_date`/`end_date`/`report_deadline`, `verified_by`/`verified_at=actor`, absence flag false; carry over the same advisor only when user active and same department; audit `placement.change_request_uil_approved`, `placement.cancelled`, `placement.created`, optional `placement.advisor_assigned`; notifications to student, department coordinators and carried-over advisor. Old records stay attached to the cancelled placement |
| Withdraw company change request | Lock request; owning student; status `PENDING` or `AWAITING_UIL` | Status `WITHDRAWN`; audit `placement.change_request_withdrawn`; notifications to active department coordinators and (when awaiting UIL) active UIL admins |
| Record / edit log entry | Lock placement row (and entry row on edit); owning student; placement `OFFICIAL`; today ≤ placement end; entry date inside placement and ≤ today; hours > 0, ≤ 24 daily / ≤ 168 weekly; non-empty activities (A-34) | `LogEntry` insert/update (no delete), audit `logbook.created` / `logbook.updated` (changed fields), notification to active advisor on create |
| Add logbook feedback | Lock log entry row; actor with active advisor assignment on the entry's placement; non-advisors `403`, unassigned `404`, historical-only `403`; placement `OFFICIAL`; non-empty comment | Append-only `LogEntryFeedback`, audit `logbook.feedback_added`, notification to student |
| Record / edit attendance | Lock placement row (and attendance row on edit); owning student; date rules as above; student may set `PRESENT` or `ABSENT_UNEXCUSED`; one row per placement/date; edit only when not `ABSENT_EXCUSED` and `classified_by` is null | `Attendance`, recompute absence flag, audit `attendance.recorded` / `attendance.updated` |
| Classify absence (excused ↔ unexcused) | Lock placement + attendance rows; actor active assigned advisor or dept coordinator; placement `OFFICIAL`; record is an absence; target differs from current | `Attendance.status`, classifier fields, optional remarks replacement, recompute absence flag, audit `attendance.classified`, student notification, threshold notifications on crossing |
| Add mid-term check-in | Lock placement row; actor with active advisor assignment; placement `OFFICIAL`; evaluation date inside placement and ≤ today; non-empty comments (A-36) | `MidTermEvaluation` insert (no update/delete), audit `evaluation.midterm_created`, notification to student |
| Manage evaluation criteria | UIL Admin only for writes; `code` unique case-insensitively, `max_score > 0` two decimals, `display_order >= 0`, `max_score` not below an existing score | `EvaluationCriterion` insert/update (no delete), audit `evaluation.criterion_created` / `evaluation.criterion_updated` |
| Create / update supervisor evaluation draft | Lock evaluation + placement; actor active supervisor of placement's company; placement `OFFICIAL`/`COMPLETED`; one evaluation per placement; optional date within placement and ≤ today; scores reference active criteria once within `[0, max_score]` | `SupervisorEvaluation(DRAFT)` + `EvaluationScore` rows, audit `evaluation.supervisor_draft_created` / `evaluation.supervisor_draft_updated`; no notification; locked once submitted |
| Submit supervisor evaluation | Lock evaluation + placement; owning supervisor; `DRAFT`; `evaluation_date` required/valid; every active criterion scored and no inactive criterion scored; ranges revalidated | `SupervisorEvaluation → SUBMITTED` + `submitted_at` set once, audit `evaluation.supervisor_submitted`, notifications `EVALUATION` to active assigned advisor and active department coordinators |
| Set report deadline | Lock placement; own-department Coordinator; placement `OFFICIAL`; deadline ≥ `start_date`; rejected once `FinalReport` exists; same date no-op | `Placement.report_deadline`, audit `placement.report_deadline_set`, notification `REPORT` to owning student |
| Upload final report | Lock placement then existing report; owning student; placement `OFFICIAL`; deadline set; PDF only (extension/MIME/magic/non-empty/size) | `Document(FINAL_REPORT, is_late)` private storage, previous report documents superseded, `FinalReport` create/update resetting late acknowledgement, audit `report.submitted`, notifications `REPORT` to active advisor + active department coordinators (late title `Late final report submitted`) |
| Acknowledge late report | Lock placement then report; own-department Coordinator; report `is_late=True` and not acknowledged; optional note ≤ 2000 chars | `late_acknowledged_by`/`late_acknowledged_at` set once, audit `report.late_acknowledged`, notification `REPORT` to student; no un-acknowledge (replacement report resets) |
| Missing supervisor evaluation check | `check_missing_supervisor_evaluations`: `OFFICIAL`/`COMPLETED` placements with `end_date + grace < today` (`Africa/Addis_Ababa`) and no `SUBMITTED` evaluation; no state change | Deduplicated `EVALUATION` notifications to active department coordinators, audit `evaluation.missing_alert_sent` (`actor_role="SYSTEM"`) when at least one new notification is created |
| Schedule / complete / cancel defense | Schedule: own-department Coordinator; lock placement; placement `OFFICIAL`; no existing `SCHEDULED` defense (DB partial unique backs); `scheduled_at` required, non-empty `venue` <= 200, optional `notes` <= 5000. Complete: lock placement then defense; own-department Coordinator; defense `SCHEDULED`, placement `OFFICIAL`; `outcome` `PASSED`/`FAILED`, optional `notes` replaces stored notes. Cancel: lock placement then defense; own-department Coordinator; defense `SCHEDULED`; optional `reason` <= 2000 (audit only; stored notes preserved) | `Defense` insert / `COMPLETED` with outcome / `CANCELLED` with outcome NULL; audit `defense.scheduled` / `defense.completed` / `defense.cancelled`; notifications `DEFENSE` to owning student and active assigned advisor; completed/cancelled rows immutable |
| Enter/replace provisional grade | Lock placement; own-department Coordinator or active assigned Advisor; placement `OFFICIAL`; no `FINALIZED` grade; no `SUBMITTED` supervisor evaluation; `provisional_reason` non-empty <= 2000; letter/numeric/remarks rules; absence-failure forces `F` | Upsert `FinalGrade(PROVISIONAL)` clearing finalizer fields; audit `grade.provisional_entered`; notifications `GRADE` to student and (coordinator actor: active advisor; advisor actor: active department coordinators); never completes placement or issues certificate |
| Propose final grade | Lock placement; Advisor with active assignment (historical-only `403`, none/unknown `404`); placement `OFFICIAL`; no `FINALIZED` grade; `SUBMITTED` supervisor evaluation and `FinalReport` exist; letter/numeric/remarks rules; absence-failure forces `F` | Upsert `FinalGrade(PROPOSED)` replacing provisional values and clearing provisional reason/finalizer fields; audit `grade.proposed`; notify active department coordinators |
| Finalize grade and issue certificate | Lock placement then grade; own-department Coordinator; placement `OFFICIAL`; grade exists and `PROPOSED`; re-check `SUBMITTED` supervisor evaluation, existing `FinalReport` (and late acknowledgement when `is_late`), latest `COMPLETED` defense by `-scheduled_at, -id` with outcome `PASSED`, absence rule requiring `F`, and placement still `OFFICIAL` | `FinalGrade → FINALIZED` (finalizer/timestamp set), `Placement → COMPLETED` (`completed_at`), `CompletionCertificate` + generated PDF `Document(COMPLETION_CERTIFICATE, is_generated=True)` in the same transaction; audit `document.generated`, `certificate.issued`, `grade.finalized`, `placement.completed`; notify student (`GRADE` + `CERTIFICATE`) and active assigned advisor (`GRADE`) |
| Revise finalized grade | Not implemented in Milestone 7; finalized grades and certificates are immutable and no revision endpoint exists (A-43, A-44) | — |
| Audit export | UIL Admin only; filtered query | CSV stream; export action itself audited |

## 8. Deletion and retention policy

- No API endpoint hard-deletes `User`, `Student`, `Placement`, `Application`, `LogEntry`, `Attendance`, `SupervisorEvaluation`, `FinalReport`, `Defense`, `FinalGrade`, `Document`, `AdvisorAssignment`, `CompletionCertificate`, `AuditLog`, or `PlacementChangeRequest`.
- Accounts: `is_active=False`; master data (companies, positions, departments, programs, criteria): retire/deactivate flags.
- Accepted documents superseded by a newer upload remain in `Document` marked `superseded_at` / `superseded_by` (see data dictionary); nothing is overwritten on disk.
