"""Coordinator eligibility verification workflow (A-01, A-23)."""

from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied
from rest_framework.exceptions import ValidationError as DRFValidationError

from apps.accounts.models import Student, User
from apps.accounts.selectors import get_profile
from apps.audit.services import record_audit
from apps.notifications.models import Notification
from apps.notifications.services import notify


def verify_student_eligibility(actor, student_id, *, status, note="", request=None) -> Student:
    """Set a student's eligibility to ELIGIBLE/INELIGIBLE, audit it, and notify the student.

    Authorization and scope are re-checked here so the transition cannot be triggered by an
    unauthorized caller even if a route were misconfigured. The student row is locked for the
    duration of the transaction.
    """
    if getattr(actor, "role", None) != User.Role.COORDINATOR:
        raise PermissionDenied("Only the department coordinator can verify student eligibility.")
    coordinator = get_profile(actor, "coordinator_profile")
    if coordinator is None:
        raise PermissionDenied("Your coordinator profile is not configured.")

    allowed = (
        Student.EligibilityStatus.ELIGIBLE,
        Student.EligibilityStatus.INELIGIBLE,
    )
    if status not in allowed:
        raise DRFValidationError({"status": ["Select ELIGIBLE or INELIGIBLE."]})
    note = (note or "").strip()
    if status == Student.EligibilityStatus.INELIGIBLE and not note:
        raise DRFValidationError(
            {"note": ["A reason note is required when marking a student ineligible."]}
        )

    with transaction.atomic():
        student = get_object_or_404(
            Student.objects.select_for_update(of=("self",)).select_related(
                "user", "program__department", "eligibility_verified_by"
            ),
            pk=student_id,
            program__department_id=coordinator.department_id,
        )
        if not student.user.is_active:
            raise DRFValidationError(
                {"detail": ["Cannot verify eligibility for an inactive student account."]}
            )

        previous_status = student.eligibility_status
        if previous_status == status:
            raise DRFValidationError(
                {"status": [f"Student eligibility is already {status}."]}
            )
        previous_note = student.eligibility_note
        reclassified = previous_status != Student.EligibilityStatus.PENDING

        student.eligibility_status = status
        student.eligibility_note = note
        student.eligibility_verified_by = actor
        student.eligibility_verified_at = timezone.now()
        student.save(
            update_fields=[
                "eligibility_status",
                "eligibility_note",
                "eligibility_verified_by",
                "eligibility_verified_at",
                "updated_at",
            ]
        )

        if reclassified:
            summary = (
                f"Reclassified student {student.student_number} eligibility "
                f"from {previous_status} to {status}."
            )
        else:
            summary = f"Verified student {student.student_number} as {status}."

        record_audit(
            actor=actor,
            action="student.eligibility_verified",
            entity_type="accounts.Student",
            entity_id=student.pk,
            summary=summary,
            metadata={
                "student_number": student.student_number,
                "from": previous_status,
                "to": status,
                "previous_note": previous_note,
                "note": note,
                "reclassified": reclassified,
            },
            request=request,
        )

        if status == Student.EligibilityStatus.ELIGIBLE:
            title = "Internship eligibility verified"
            message = "Your internship eligibility has been verified as ELIGIBLE."
            if note:
                message = f"{message} Note: {note}"
        else:
            title = "Internship eligibility updated"
            message = (
                "Your internship eligibility has been marked INELIGIBLE. "
                f"Reason: {note}"
            )
        notify(
            recipient=student.user,
            category=Notification.Category.ELIGIBILITY,
            title=title,
            message=message,
        )
    return student
