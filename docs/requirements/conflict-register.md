# Requirements Conflict Register and Assumptions

This register records every place where the source documents or the master brief differ or leave a gap, the technical implication, and the resolution that will be implemented. Items marked **VALIDATE** require confirmation from AMU stakeholders (UIL office / department coordinator) before being presented as official policy.

## A. Conflicts between source documents

| ID | Conflict | Sources | Impact if unresolved | Resolution implemented | Status |
|---|---|---|---|---|---|
| C-01 | Proposal limitation says "No file uploads; the final report is submitted as a link." But FR-10 requires uploading the company acceptance letter, FR-17 requires uploading the final report PDF, NFR-08 governs uploaded documents, and the brief requires secure file uploads. | Proposal §5 vs Requirements FR-10, FR-17, NFR-08; brief §9 | Cannot satisfy FR-10/FR-17 without private file storage, upload validation, and protected downloads. | **File uploads are implemented**, superseding the proposal limitation. Acceptance letter and final report are uploaded files stored privately and served through permission-checked download endpoints. | Resolved by authority of the 20 FRs + brief; note to update proposal text. |
| C-02 | Proposal scope says "weekly logbook"; FR-11 says "daily/weekly logbook entries". | Proposal §5 vs FR-11 | Model and UI must not assume only one cadence. | `LogEntry.entry_type` supports `DAILY` and `WEEKLY`. | Resolved. |
| C-03 | Proposal lists supervisor task "Reviews logs and evaluates interns"; the RBAC matrix gives the supervisor only "Optional Summary" for logbooks/attendance and "Submit Host Eval", while the brief says "Review permitted student progress information". | Proposal §4 vs RBAC matrix vs brief §4 | Unclear how much student data a company supervisor may read. | Supervisors can read a **read-only log summary** (log entries) for interns placed at their company, plus basic placement info. They cannot read attendance details, final reports, grades, applications, or other companies' interns. | **VALIDATE** scope of "log summary". |
| C-04 | UIL sign-off on placements is described as "if policy requires" / "where required by policy"; the RBAC matrix lists UIL as "View / Endorse". | Requirements role §UIL, RBAC matrix; brief §4 | Mandatory vs optional endorsement changes the state machine. | Coordinator verification makes a placement official per the documented workflow. UIL can record an endorsement on any placement. A setting `REQUIRE_UIL_PLACEMENT_ENDORSEMENT` (default `false`) can make endorsement mandatory before `OFFICIAL` if AMU policy requires it. | **VALIDATE** whether UIL endorsement is mandatory. |
| C-05 | FR-07 allows multiple pending applications to different positions (uniqueness is per position, and only placed students are blocked), while the role description says "apply to one position at a time" and rule 2 forbids more than one active placement. | FR-07, roles §Student, edge cases §Duplicate Applications; brief §6 rules 1–2 | Applying a single-application rule would remove a documented behavior; allowing unlimited approvals would create two reserved slots. | Implemented rule: **at most one active (PENDING/APPROVED) application per (student, position)** via conditional unique constraint; multiple PENDING applications to different positions are allowed; only **one APPROVED or PLACED application per student** is allowed via conditional unique constraint, and new applications are blocked while one exists. When a placement becomes official, the student's remaining pending applications are auto-cancelled with a recorded reason. | Resolved; **VALIDATE** auto-cancel wording. |
| C-06 | FR-03 says UIL-Admin creates/deactivates all accounts; the Coordinator role text says coordinators can "add new department faculty or student users", and the RBAC matrix says "Dept Faculty & Students". | FR-03 vs Coordinator role text / RBAC matrix | A coordinator must not be able to escalate privileges. | Coordinators may create/edit only `STUDENT` and `ADVISOR` accounts whose profile belongs to the coordinator's own department. UIL-Admin manages all accounts, including coordinators, supervisors, and other UIL admins. | Resolved. |
| C-07 | FR-19 says the Advisor (or defense committee) enters the final grade; brief says the Coordinator finalizes grades and the Advisor "participates in final grading". | FR-19 vs brief §4 | Single-step grading would not match both documents. | Two-step process: assigned Advisor **proposes** the final grade (`PROPOSED`); department Coordinator **finalizes** it (`FINALIZED`). Provisional grades may be entered by the Coordinator or Advisor when the supervisor evaluation is missing. | **VALIDATE** against the department's actual grade approval procedure. |
| C-08 | Docx edge case says late final report "may automatically mark the placement as incomplete, requiring manual intervention"; brief rule 11 only requires late submissions to be recorded. | Edge cases §Late Submission vs brief §6 rule 11 | Automatically failing students on a "may" clause is risky and contested. | Late submissions are recorded on both the `Document` and `FinalReport` with `is_late=True`, notify the Coordinator, and require explicit Coordinator acknowledgement before the grade can be finalized. The placement is **not** auto-failed. | **VALIDATE** actual late-submission policy. |
| C-09 | Proposal testing table mentions a manual test table; brief requires automated pytest/Vitest suites. | Proposal §6 vs brief §13 | — | Both are delivered: automated backend/frontend tests and a documented manual/system test case table. | Resolved. |
| C-10 | Proposal front-end stack says Bootstrap 5; brief allows "CSS or a suitable lightweight styling solution". | Proposal §6 vs brief §2 | — | Bootstrap 5 CSS plus custom design tokens in `styles/`. No Bootstrap JS dependency (React controls behavior). | Resolved. |
| C-11 | Source documents list Coordinator and Advisor as separate entities with Department; Student also lists Department and Program. Placement lists Company, Student and Advisor directly. | Requirements §4; brief §8 (3NF requirement) | Naively copying every listed FK duplicates data and breaks 3NF and advisor history. | `Student` links to `AcademicProgram`; department is derived via `program.department`. `Placement` exposes student/company through `application → student` and `application → position → company` (read-only API fields, never duplicated columns). Advisor assignment lives in `AdvisorAssignment` history rows keyed to the placement. | Resolved (documented in ERD). |

## B. Gaps and assumptions requiring stakeholder validation

| ID | Unspecified item | Safe implementation | Validation needed |
|---|---|---|---|
| A-01 | Eligibility criteria / prerequisite credits ("minimum requirement of the curriculum") | Coordinator records eligibility per student as `PENDING`, `ELIGIBLE`, or `INELIGIBLE` with a note and timestamp. No credit threshold is hardcoded. Approval requires `ELIGIBLE`. Applying while `INELIGIBLE` is blocked. | What evidence and threshold does the department use? Should eligibility be per academic year with history? |
| A-02 | Supervisor evaluation criteria and weights | Criteria are data rows (`EvaluationCriterion`: name, description, max score, display order), managed as master data, not hardcoded. Demo seed criteria are explicitly labelled sample placeholders pending validation. | Official AMU/FCSE supervisor evaluation form and scoring scale. |
| A-03 | Grade scale (letter/numeric mapping) and grading weights | `FinalGrade` stores a letter grade (short text) and optional numeric score 0–100 plus the actor and timestamp; no letter-to-number mapping is hardcoded. Absence failure (edge case) forces a failing letter `F` when the flag is active. | Official AMU grade scale and whether/how logbook, report, defense, and evaluation combine. |
| A-04 | "Ten or more unexcused absence days → automatically marked Failed" | Threshold is `UNEXCUSED_ABSENCE_LIMIT` (default `10`). Every attendance write recomputes the placement flag; crossing the threshold notifies advisor + coordinator and audits the change. Active flag forces final letter `F`. Reclassifying an absence to excused recomputes and can clear the flag (audited). | Confirm whether any excuse approval can reverse the failure and who may approve excuses (implemented for assigned advisor / department coordinator). |
| A-05 | Supervisor evaluation deadline / missing evaluation trigger | Coordinator is notified for placements whose `end_date` has passed with no submitted evaluation. Optional grace period `SUPERVISOR_EVALUATION_GRACE_DAYS` defaults to `0` (notifications start immediately after end date). A management command checks and sends deduplicated notifications. | Actual deadline / grace period and whether the supervisor should also be reminded. |
| A-06 | Final report deadline | Coordinator sets `report_deadline` on each placement (FR-17 "designated deadline"). Student submission is timestamped; `is_late` is derived from the deadline in `Africa/Addis_Ababa`. | Whether the department uses one common deadline per semester or per-student deadlines. |
| A-07 | Defense outcome vocabulary and effect on grading | `Defense.outcome` choices: `PASSED`, `FAILED`; outcome is required before finalization. Multiple defense attempts are allowed as history rows, with at most one `SCHEDULED` defense per placement. Defense `FAILED` blocks finalization until a later defense is `PASSED` or the coordinator reschedules. | Official defense outcomes (e.g., revisions) and grading consequences. |
| A-08 | Duty split for supervisor evaluation missing → provisional grade | Provisional grade allowed only when supervisor evaluation is not yet submitted; requires a reason; it is clearly labeled and does **not** generate a certificate or complete the placement. Once evaluation arrives, advisor proposes a final grade and coordinator finalizes. | Who may authorize provisional grades and whether they appear on transcripts. |
| A-09 | "First login must set a new password" | Admin-created accounts receive a system-generated temporary password shown once in the API response; `must_change_password=True` blocks all other API calls until changed. No email/SMS delivery exists (proposal limitation). | How temporary credentials will be distributed to users. |
| A-10 | One coordinator per department vs multiple | Multiple coordinators per department are allowed (unique one profile per user); all are department-scoped. | Whether the department has exactly one coordinator at a time. |
| A-11 | One role per user | Implemented as a single `User.role`. A faculty member who is both coordinator and advisor needs two accounts. | Whether dual roles occur; if so, migrate to role assignments later. |
| A-12 | Student ID format and academic year | `Student.student_number` is a unique natural identifier entered by the coordinator; `academic_year` is free text (e.g., "2019 E.C."). No format is enforced beyond non-empty/max length. | Official AMU student number format and academic-year convention. |
| A-13 | Company change ("appeal") workflow | `PlacementChangeRequest` requires a written appeal document signed by both supervisors (uploaded file, verified by coordinator), then Coordinator approval, then UIL approval. On final approval the old placement/application are `CANCELLED` (history preserved), a new `PLACED` application and `OFFICIAL` placement are created for the target position, the old advisor assignment is closed, and a new assignment is made to the same advisor if still eligible. | Exact approval authority, effective date handling, and whether advisor carries over. |
| A-14 | Official letterhead, certificate template, letter wording, signature blocks | Generated PDFs use a neutral text header and explicitly labelled placeholder fields; no official wording, reference-number scheme, seal, or signature image is fabricated. | Official AMU templates and reference-numbering rules. |
| A-15 | Academic year / semester on positions | `Position.year` is an integer labelled as Ethiopian Calendar academic year (e.g., 2019); `semester` is `1` or `2`. | Confirm labels and whether positions can span semesters. |
| A-16 | Position slots | `Position.slots` defaults to 1 and is set by UIL Admin; reserved slots = count of `APPROVED`/`PLACED` applications. | Confirm whether a position can host multiple interns. |
| A-17 | Login rate limit values | 5 failed/attempted logins per minute per IP and per username (configurable via environment). | Institutional security policy, if any. |
| A-18 | Proposal says "Coordinator dashboard with CSV export"; no exact CSV columns are specified. | CSV exports mirror the on-screen department placement/application table columns and include a generated timestamp. | Official reporting format required by the department. |
| A-19 | Notifications | In-app only (proposal excludes email/SMS). Missing-evaluation and absence notifications use dedupe keys to prevent spam. | Whether email/SMS is required later. |
| A-20 | Coordinator may create "department faculty" | Implemented as creating `ADVISOR` accounts (and `STUDENT` accounts) in the coordinator's own department. | Confirm whether coordinators may create peer coordinator accounts. |

## C. Requirement traceability (FR / NFR → module → milestone)

| Requirement | Module(s) | Milestone |
|---|---|---|
| FR-01 login + first-login password change | accounts, common | 2 |
| FR-02 RBAC five roles | accounts, all apps | 2 (extended each milestone) |
| FR-03 account management / deactivation | accounts | 2 |
| FR-04 host organizations | companies | 3 |
| FR-05 internship positions | opportunities | 3 |
| FR-06 search/filter active positions | opportunities | 3, 8 |
| FR-07 applications + duplicate rules | applications | 4 |
| FR-08 coordinator review / approval reserves slot | applications, opportunities | 4 |
| FR-09 request letter PDF | documents | 4 |
| FR-10 acceptance letter upload / verification / Placed | applications, documents, placements | 4 |
| FR-11 logbook entries | logbooks | 5 |
| FR-12 attendance | logbooks | 5 |
| FR-13 advisor notifications + comments | logbooks, notifications | 5 |
| FR-14 mid-term evaluation | evaluations | 5 |
| FR-15 absence limit notifications | logbooks, notifications | 5 |
| FR-16 supervisor evaluation form | evaluations | 6 |
| FR-17 final report upload | reports, documents | 6 |
| FR-18 defense scheduling + outcome | defenses | 7 |
| FR-19 final grade | grading | 7 |
| FR-20 completion certificate PDF | grading, documents | 7 |
| NFR-01 performance | architecture, selectors, pagination | 8–9 |
| NFR-02 Argon2 + RBAC | config, all apps | 1–2 onward |
| NFR-03 input validation / XSS / ORM | serializers, validators, frontend | all |
| NFR-04 mobile usability / low bandwidth | frontend design system | 1, 8 |
| NFR-05 availability | Render/deployment, health check | 10 |
| NFR-06 audit log + export | audit | 2, all writes; export M8 |
| NFR-07 usability | frontend | 8 |
| NFR-08 HTTPS, protected uploads, backups | config, documents, README | 1, 6, 10 |
