"""Logbook, feedback, attendance and absence-monitoring workflow services (FR-11..FR-13, FR-15)."""

from decimal import Decimal

from django.conf import settings
from django.db import transaction
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied
from rest_framework.exceptions import ValidationError as DRFValidationError

from apps.accounts.models import User
from apps.accounts.selectors import get_profile
from apps.audit.models import AuditLog
from apps.audit.services import record_audit
from apps.notifications.models import Notification
from apps.notifications.services import notify
from apps.placements.models import AdvisorAssignment, Placement

from .models import Attendance, LogEntry, LogEntryFeedback

OFFICIAL = Placement.Status.OFFICIAL
PRESENT = Attendance.Status.PRESENT
ABSENT_EXCUSED = Attendance.Status.ABSENT_EXCUSED
ABSENT_UNEXCUSED = Attendance.Status.ABSENT_UNEXCUSED


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------


def _require_student(actor):
    if getattr(actor, "role", None) != User.Role.STUDENT:
        raise PermissionDenied("Only students can perform this action.")
    profile = get_profile(actor, "student_profile")
    if profile is None:
        raise PermissionDenied("Your student profile is not configured.")
    return profile


def _lock_placement(placement_id):
    return (
        Placement.objects.select_for_update(of=("self",))
        .select_related(
            "application__student__user",
            "application__student__program__department",
            "application__position__company",
        )
        .get(pk=placement_id)
    )


def _active_advisor_assignment(placement):
    return (
        AdvisorAssignment.objects.select_related("advisor__user")
        .filter(placement=placement, is_active=True)
        .first()
    )


def _active_department_coordinators(department_id):
    return list(
        User.objects.filter(
            role=User.Role.COORDINATOR,
            is_active=True,
            coordinator_profile__department_id=department_id,
        )
    )


def _ensure_placement_writable(placement, today):
    if placement.status != OFFICIAL:
        raise DRFValidationError(
            {
                "placement": [
                    "This action is only allowed for official placements "
                    f"(current status: {placement.status})."
                ]
            }
        )
    if today > placement.end_date:
        raise DRFValidationError(
            {
                "placement": [
                    "The internship end date has passed; records can no longer be "
                    "created or edited."
                ]
            }
        )


def _validate_record_date(placement, record_date, today, field_name):
    if record_date < placement.start_date or record_date > placement.end_date:
        raise DRFValidationError(
            {
                field_name: [
                    f"Date must fall between {placement.start_date} and "
                    f"{placement.end_date}."
                ]
            }
        )
    if record_date > today:
        raise DRFValidationError({field_name: ["Date cannot be in the future."]})


# ---------------------------------------------------------------------------
# Logbook entries (FR-11, FR-13)
# ---------------------------------------------------------------------------


def _validate_log_values(*, entry_type, hours_worked, activities, issues):
    if entry_type not in LogEntry.EntryType.values:
        raise DRFValidationError(
            {"entry_type": ["Select DAILY or WEEKLY."]}
        )
    hours = Decimal(hours_worked)
    if hours <= 0:
        raise DRFValidationError(
            {"hours_worked": ["Hours worked must be greater than 0."]}
        )
    max_hours = Decimal("24") if entry_type == LogEntry.EntryType.DAILY else Decimal("168")
    if hours > max_hours:
        raise DRFValidationError(
            {
                "hours_worked": [
                    f"Hours worked cannot exceed {max_hours} for a "
                    f"{entry_type.lower()} entry."
                ]
            }
        )
    cleaned_activities = (activities or "").strip()
    if not cleaned_activities:
        raise DRFValidationError({"activities": ["Activities are required."]})
    cleaned_issues = (issues or "").strip()
    return hours, cleaned_activities, cleaned_issues


def create_log_entry(
    actor,
    *,
    placement_id,
    entry_type,
    entry_date,
    hours_worked,
    activities,
    issues="",
    request=None,
) -> LogEntry:
    """Create a logbook entry for the student's own OFFICIAL placement (A-34)."""
    _require_student(actor)
    with transaction.atomic():
        placement = get_object_or_404(
            Placement.objects.select_for_update(of=("self",)).select_related(
                "application__student__user",
                "application__student__program__department",
                "application__position__company",
            ),
            pk=placement_id,
            application__student__user_id=actor.pk,
        )
        today = timezone.localdate()
        _ensure_placement_writable(placement, today)
        _validate_record_date(placement, entry_date, today, "entry_date")
        hours, cleaned_activities, cleaned_issues = _validate_log_values(
            entry_type=entry_type,
            hours_worked=hours_worked,
            activities=activities,
            issues=issues,
        )
        entry = LogEntry.objects.create(
            placement=placement,
            entry_type=entry_type,
            entry_date=entry_date,
            hours_worked=hours,
            activities=cleaned_activities,
            issues=cleaned_issues,
        )
        student = placement.application.student
        record_audit(
            actor=actor,
            action="logbook.created",
            entity_type="logbooks.LogEntry",
            entity_id=entry.pk,
            summary=(
                f"Student {student.student_number} recorded a {entry_type.lower()} "
                f"logbook entry for {entry_date}."
            ),
            metadata={
                "entry_id": entry.pk,
                "placement_id": placement.pk,
                "student_id": student.pk,
                "student_number": student.student_number,
                "entry_type": entry_type,
                "entry_date": entry_date.isoformat(),
                "hours_worked": str(hours),
            },
            request=request,
        )
        assignment = _active_advisor_assignment(placement)
        if assignment is not None and assignment.advisor.user.is_active:
            position = placement.application.position
            company = position.company
            notify(
                recipient=assignment.advisor.user,
                category=Notification.Category.LOGBOOK,
                title="New logbook entry submitted",
                message=(
                    f"{student.user.full_name} ({student.student_number}) submitted a "
                    f"{entry_type.lower()} logbook entry for {entry_date} "
                    f"({hours} h) for {position.title} at {company.name}."
                ),
            )
    return entry


def update_log_entry(actor, entry_id, *, changes, request=None) -> LogEntry:
    """Edit an existing logbook entry owned by the student while placement is active (A-34)."""
    _require_student(actor)
    if not changes:
        raise DRFValidationError({"detail": ["No fields were provided to update."]})
    with transaction.atomic():
        preview = get_object_or_404(
            LogEntry.objects.select_related("placement"),
            pk=entry_id,
            placement__application__student__user_id=actor.pk,
        )
        placement = _lock_placement(preview.placement_id)
        entry = LogEntry.objects.select_for_update(of=("self",)).get(pk=preview.pk)
        today = timezone.localdate()
        _ensure_placement_writable(placement, today)

        allowed = {"entry_type", "entry_date", "hours_worked", "activities", "issues"}
        new_entry_type = changes.get("entry_type", entry.entry_type)
        new_entry_date = changes.get("entry_date", entry.entry_date)
        new_hours = changes.get("hours_worked", entry.hours_worked)
        new_activities = changes.get("activities", entry.activities)
        new_issues = changes.get("issues", entry.issues)
        _validate_record_date(placement, new_entry_date, today, "entry_date")
        hours, cleaned_activities, cleaned_issues = _validate_log_values(
            entry_type=new_entry_type,
            hours_worked=new_hours,
            activities=new_activities,
            issues=new_issues,
        )

        new_values = {
            "entry_type": new_entry_type,
            "entry_date": new_entry_date,
            "hours_worked": hours,
            "activities": cleaned_activities,
            "issues": cleaned_issues,
        }
        changed_fields = []
        for field in allowed & set(changes.keys()):
            new_value = new_values[field]
            if getattr(entry, field) != new_value:
                setattr(entry, field, new_value)
                changed_fields.append(field)
        if not changed_fields:
            return entry
        entry.save(update_fields=[*changed_fields, "updated_at"])

        student = placement.application.student
        record_audit(
            actor=actor,
            action="logbook.updated",
            entity_type="logbooks.LogEntry",
            entity_id=entry.pk,
            summary=(
                f"Student {student.student_number} updated logbook entry #{entry.pk} "
                f"({', '.join(sorted(changed_fields))})."
            ),
            metadata={
                "entry_id": entry.pk,
                "placement_id": placement.pk,
                "student_id": student.pk,
                "student_number": student.student_number,
                "changed_fields": sorted(changed_fields),
                "entry_type": entry.entry_type,
                "entry_date": entry.entry_date.isoformat(),
                "hours_worked": str(entry.hours_worked),
            },
            request=request,
        )
    return entry


def add_logbook_feedback(actor, entry_id, *, comment, request=None) -> LogEntryFeedback:
    """Add append-only feedback to a log entry (currently assigned advisor only)."""
    if getattr(actor, "role", None) != User.Role.ADVISOR:
        raise PermissionDenied("Only the assigned academic advisor can comment on log entries.")
    advisor = get_profile(actor, "advisor_profile")
    if advisor is None:
        raise PermissionDenied("Your advisor profile is not configured.")
    cleaned = (comment or "").strip()
    if not cleaned:
        raise DRFValidationError({"comment": ["A comment is required."]})
    with transaction.atomic():
        entry = get_object_or_404(
            LogEntry.objects.select_for_update(of=("self",)).select_related(
                "placement__application__student__user",
                "placement__application__student__program__department",
                "placement__application__position__company",
            ),
            pk=entry_id,
        )
        placement = entry.placement
        if not AdvisorAssignment.objects.filter(
            placement_id=placement.pk, advisor_id=advisor.pk
        ).exists():
            raise Http404("No LogEntry matches the given query.")
        active = AdvisorAssignment.objects.filter(
            placement_id=placement.pk,
            advisor_id=advisor.pk,
            is_active=True,
        ).exists()
        if not active:
            raise PermissionDenied(
                "Only the currently assigned advisor can comment on this log entry."
            )
        if placement.status != OFFICIAL:
            raise DRFValidationError(
                {
                    "placement": [
                        "Feedback can only be added while the placement is official "
                        f"(current status: {placement.status})."
                    ]
                }
            )
        feedback = LogEntryFeedback.objects.create(
            log_entry=entry,
            author=advisor,
            comment=cleaned,
        )
        student = placement.application.student
        record_audit(
            actor=actor,
            action="logbook.feedback_added",
            entity_type="logbooks.LogEntryFeedback",
            entity_id=feedback.pk,
            summary=(
                f"Advisor {advisor.user.full_name} commented on logbook entry "
                f"#{entry.pk} for {student.student_number}."
            ),
            metadata={
                "feedback_id": feedback.pk,
                "log_entry_id": entry.pk,
                "placement_id": placement.pk,
                "student_id": student.pk,
                "advisor_id": advisor.pk,
                "advisor_user_id": advisor.user_id,
            },
            request=request,
        )
        notify(
            recipient=student.user,
            category=Notification.Category.LOGBOOK,
            title="Advisor commented on your logbook entry",
            message=(
                f"{advisor.user.full_name} commented on your "
                f"{entry.entry_type.lower()} entry for {entry.entry_date}: {cleaned}"
            ),
        )
    return feedback


# ---------------------------------------------------------------------------
# Attendance and absence monitoring (FR-12, FR-15)
# ---------------------------------------------------------------------------


def _validate_attendance_values(*, status, hours_worked):
    if status not in Attendance.Status.values:
        raise DRFValidationError(
            {"status": ["Select PRESENT, ABSENT_EXCUSED, or ABSENT_UNEXCUSED."]}
        )
    if status == PRESENT:
        if hours_worked is None:
            raise DRFValidationError(
                {"hours_worked": ["Hours worked is required when attendance is PRESENT."]}
            )
        hours = Decimal(hours_worked)
        if hours <= 0 or hours > Decimal("24"):
            raise DRFValidationError(
                {
                    "hours_worked": [
                        "Hours worked must be greater than 0 and at most 24."
                    ]
                }
            )
        return hours
    if hours_worked is not None:
        raise DRFValidationError(
            {"hours_worked": ["Hours worked must be empty for an absence."]}
        )
    return None


def _recompute_absence_flag(placement, *, actor, now, request=None):
    count = Attendance.objects.filter(
        placement=placement, status=ABSENT_UNEXCUSED
    ).count()
    threshold = int(settings.UNEXCUSED_ABSENCE_LIMIT)
    new_flag = count >= threshold
    old_flag = placement.absence_failure_triggered
    if new_flag == old_flag:
        return

    student = placement.application.student
    position = placement.application.position
    base_metadata = {
        "placement_id": placement.pk,
        "student_id": student.pk,
        "student_number": student.student_number,
        "unexcused_absent_days": count,
        "threshold": threshold,
    }
    if new_flag:
        placement.absence_failure_triggered = True
        placement.save(update_fields=["absence_failure_triggered", "updated_at"])
        prior_triggers = AuditLog.objects.filter(
            action="placement.absence_threshold_triggered",
            entity_type="placements.Placement",
            entity_id=str(placement.pk),
        ).count()
        generation = prior_triggers + 1
        record_audit(
            actor=actor,
            action="placement.absence_threshold_triggered",
            entity_type="placements.Placement",
            entity_id=placement.pk,
            summary=(
                f"Placement #{placement.pk} reached {count} unexcused absence days "
                f"(limit {threshold}); absence failure flag triggered."
            ),
            metadata={**base_metadata, "generation": generation},
            request=request,
        )
        dedupe_key = f"absence-threshold-p{placement.pk}-g{generation}"
        recipients = []
        assignment = _active_advisor_assignment(placement)
        if assignment is not None and assignment.advisor.user.is_active:
            recipients.append(assignment.advisor.user)
        recipients.extend(
            _active_department_coordinators(student.program.department_id)
        )
        message = (
            f"{student.user.full_name} ({student.student_number}) has {count} unexcused "
            f"absence days for {position.title} at {position.company.name}, reaching the "
            f"policy limit of {threshold}. The placement is flagged for follow-up."
        )
        for recipient in recipients:
            notify(
                recipient=recipient,
                category=Notification.Category.ATTENDANCE,
                title="Absence limit exceeded",
                message=message,
                dedupe_key=dedupe_key,
            )
    else:
        placement.absence_failure_triggered = False
        placement.save(update_fields=["absence_failure_triggered", "updated_at"])
        record_audit(
            actor=actor,
            action="placement.absence_threshold_cleared",
            entity_type="placements.Placement",
            entity_id=placement.pk,
            summary=(
                f"Placement #{placement.pk} unexcused absences dropped to {count} "
                f"(limit {threshold}); absence failure flag cleared."
            ),
            metadata=base_metadata,
            request=request,
        )


def record_attendance(
    actor,
    *,
    placement_id,
    attendance_date,
    status,
    hours_worked=None,
    remarks="",
    request=None,
) -> Attendance:
    """Record daily attendance for the student's own OFFICIAL placement (A-35)."""
    _require_student(actor)
    with transaction.atomic():
        placement = get_object_or_404(
            Placement.objects.select_for_update(of=("self",)).select_related(
                "application__student__user",
                "application__student__program__department",
                "application__position__company",
            ),
            pk=placement_id,
            application__student__user_id=actor.pk,
        )
        today = timezone.localdate()
        _ensure_placement_writable(placement, today)
        _validate_record_date(placement, attendance_date, today, "attendance_date")
        if status not in (PRESENT, ABSENT_UNEXCUSED):
            raise DRFValidationError(
                {
                    "status": [
                        "Students can only record PRESENT or ABSENT_UNEXCUSED attendance."
                    ]
                }
            )
        hours = _validate_attendance_values(status=status, hours_worked=hours_worked)
        if Attendance.objects.filter(
            placement=placement, attendance_date=attendance_date
        ).exists():
            raise DRFValidationError(
                {"attendance_date": ["Attendance for this date has already been recorded."]}
            )
        attendance = Attendance.objects.create(
            placement=placement,
            attendance_date=attendance_date,
            status=status,
            hours_worked=hours,
            remarks=(remarks or "").strip(),
            recorded_by=actor,
        )
        student = placement.application.student
        record_audit(
            actor=actor,
            action="attendance.recorded",
            entity_type="logbooks.Attendance",
            entity_id=attendance.pk,
            summary=(
                f"Student {student.student_number} recorded {status} attendance for "
                f"{attendance_date}."
            ),
            metadata={
                "attendance_id": attendance.pk,
                "placement_id": placement.pk,
                "student_id": student.pk,
                "student_number": student.student_number,
                "attendance_date": attendance_date.isoformat(),
                "status": status,
                "hours_worked": str(hours) if hours is not None else None,
                "remarks": attendance.remarks,
            },
            request=request,
        )
        _recompute_absence_flag(
            placement, actor=actor, now=timezone.now(), request=request
        )
    return attendance


def update_attendance(actor, attendance_id, *, changes, request=None) -> Attendance:
    """Edit a student-recorded attendance row while the placement is active (A-35)."""
    _require_student(actor)
    if not changes:
        raise DRFValidationError({"detail": ["No fields were provided to update."]})
    with transaction.atomic():
        preview = get_object_or_404(
            Attendance.objects.select_related("placement"),
            pk=attendance_id,
            placement__application__student__user_id=actor.pk,
        )
        placement = _lock_placement(preview.placement_id)
        attendance = Attendance.objects.select_for_update(of=("self",)).get(
            pk=preview.pk
        )
        today = timezone.localdate()
        _ensure_placement_writable(placement, today)
        if attendance.status == ABSENT_EXCUSED or attendance.classified_by_id is not None:
            raise DRFValidationError(
                {
                    "status": [
                        "Excused or staff-classified attendance can no longer be edited "
                        "by the student."
                    ]
                }
            )

        allowed = {"attendance_date", "status", "hours_worked", "remarks"}
        new_date = changes.get("attendance_date", attendance.attendance_date)
        new_status = changes.get("status", attendance.status)
        new_hours = changes.get("hours_worked", attendance.hours_worked)
        new_remarks = changes.get("remarks", attendance.remarks)
        _validate_record_date(placement, new_date, today, "attendance_date")
        if new_status not in (PRESENT, ABSENT_UNEXCUSED):
            raise DRFValidationError(
                {
                    "status": [
                        "Students can only record PRESENT or ABSENT_UNEXCUSED attendance."
                    ]
                }
            )
        hours = _validate_attendance_values(status=new_status, hours_worked=new_hours)
        cleaned_remarks = (new_remarks or "").strip()
        if new_date != attendance.attendance_date and Attendance.objects.filter(
            placement=placement, attendance_date=new_date
        ).exclude(pk=attendance.pk).exists():
            raise DRFValidationError(
                {"attendance_date": ["Attendance for this date has already been recorded."]}
            )

        new_values = {
            "attendance_date": new_date,
            "status": new_status,
            "hours_worked": hours,
            "remarks": cleaned_remarks,
        }
        changed_fields = []
        for field in allowed & set(changes.keys()):
            new_value = new_values[field]
            if getattr(attendance, field) != new_value:
                setattr(attendance, field, new_value)
                changed_fields.append(field)
        if not changed_fields:
            return attendance
        attendance.save(update_fields=[*changed_fields, "updated_at"])

        student = placement.application.student
        record_audit(
            actor=actor,
            action="attendance.updated",
            entity_type="logbooks.Attendance",
            entity_id=attendance.pk,
            summary=(
                f"Student {student.student_number} updated attendance #{attendance.pk} "
                f"for {attendance.attendance_date} ({', '.join(sorted(changed_fields))})."
            ),
            metadata={
                "attendance_id": attendance.pk,
                "placement_id": placement.pk,
                "student_id": student.pk,
                "student_number": student.student_number,
                "attendance_date": attendance.attendance_date.isoformat(),
                "status": attendance.status,
                "hours_worked": (
                    str(attendance.hours_worked)
                    if attendance.hours_worked is not None
                    else None
                ),
                "changed_fields": sorted(changed_fields),
            },
            request=request,
        )
        _recompute_absence_flag(
            placement, actor=actor, now=timezone.now(), request=request
        )
    return attendance


def classify_attendance(actor, attendance_id, *, status, remarks=None, request=None) -> Attendance:
    """Classify an absence record as excused or unexcused (A-35)."""
    role = getattr(actor, "role", None)
    if role not in (User.Role.ADVISOR, User.Role.COORDINATOR):
        raise PermissionDenied(
            "Only the assigned advisor or department coordinator can classify absences."
        )
    if status not in (ABSENT_EXCUSED, ABSENT_UNEXCUSED):
        raise DRFValidationError(
            {
                "status": [
                    "Absence classification must be ABSENT_EXCUSED or ABSENT_UNEXCUSED."
                ]
            }
        )

    with transaction.atomic():
        preview = get_object_or_404(
            Attendance.objects.select_related(
                "placement__application__student__program__department"
            ),
            pk=attendance_id,
        )
        student_profile = preview.placement.application.student
        if role == User.Role.COORDINATOR:
            coordinator = get_profile(actor, "coordinator_profile")
            if coordinator is None:
                raise PermissionDenied("Your coordinator profile is not configured.")
            if student_profile.program.department_id != coordinator.department_id:
                raise Http404("No Attendance matches the given query.")
        else:
            advisor = get_profile(actor, "advisor_profile")
            if advisor is None:
                raise PermissionDenied("Your advisor profile is not configured.")
            if not AdvisorAssignment.objects.filter(
                placement_id=preview.placement_id, advisor_id=advisor.pk
            ).exists():
                raise Http404("No Attendance matches the given query.")
            if not AdvisorAssignment.objects.filter(
                placement_id=preview.placement_id,
                advisor_id=advisor.pk,
                is_active=True,
            ).exists():
                raise PermissionDenied(
                    "Only the currently assigned advisor can classify absences."
                )

        placement = _lock_placement(preview.placement_id)
        attendance = Attendance.objects.select_for_update(of=("self",)).get(
            pk=preview.pk
        )
        if placement.status != OFFICIAL:
            raise DRFValidationError(
                {
                    "placement": [
                        "Absences can only be classified while the placement is official "
                        f"(current status: {placement.status})."
                    ]
                }
            )
        if attendance.status == PRESENT:
            raise DRFValidationError(
                {"status": ["Only absence records can be classified."]}
            )
        if attendance.status == status:
            raise DRFValidationError(
                {
                    "status": [
                        f"This absence is already classified as {attendance.status}."
                    ]
                }
            )

        now = timezone.now()
        previous_status = attendance.status
        attendance.status = status
        attendance.classified_by = actor
        attendance.classified_at = now
        update_fields = ["status", "classified_by", "classified_at", "updated_at"]
        if remarks is not None:
            attendance.remarks = remarks.strip()
            update_fields.append("remarks")
        attendance.save(update_fields=update_fields)

        student = placement.application.student
        record_audit(
            actor=actor,
            action="attendance.classified",
            entity_type="logbooks.Attendance",
            entity_id=attendance.pk,
            summary=(
                f"Attendance #{attendance.pk} for {student.student_number} on "
                f"{attendance.attendance_date} classified from {previous_status} to "
                f"{status}."
            ),
            metadata={
                "attendance_id": attendance.pk,
                "placement_id": placement.pk,
                "student_id": student.pk,
                "student_number": student.student_number,
                "attendance_date": attendance.attendance_date.isoformat(),
                "from_status": previous_status,
                "to_status": status,
                "remarks": attendance.remarks,
            },
            request=request,
        )
        label = "excused" if status == ABSENT_EXCUSED else "unexcused"
        message = (
            f"Your absence on {attendance.attendance_date} was classified as {label}."
        )
        if attendance.remarks:
            message = f"{message} Note: {attendance.remarks}"
        notify(
            recipient=student.user,
            category=Notification.Category.ATTENDANCE,
            title="Absence classified",
            message=message,
        )
        _recompute_absence_flag(placement, actor=actor, now=now, request=request)
    return attendance
