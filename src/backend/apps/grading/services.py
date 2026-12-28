"""Final grade workflow services: provisional, proposal, finalization, completion
(FR-19, FR-20, C-07, C-08, A-03, A-08, A-43, A-44)."""

from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied
from rest_framework.exceptions import ValidationError as DRFValidationError

from apps.accounts.models import User
from apps.accounts.selectors import get_profile
from apps.audit.services import record_audit
from apps.defenses.models import Defense
from apps.documents.models import Document
from apps.documents.services import issue_completion_certificate
from apps.evaluations.models import SupervisorEvaluation
from apps.notifications.models import Notification
from apps.notifications.services import notify
from apps.placements.models import AdvisorAssignment, Placement
from apps.reports.models import FinalReport

from .models import FinalGrade

# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------


def _require_coordinator(actor):
    if getattr(actor, "role", None) != User.Role.COORDINATOR:
        raise PermissionDenied("Only the department coordinator can perform this action.")
    coordinator = get_profile(actor, "coordinator_profile")
    if coordinator is None:
        raise PermissionDenied("Your coordinator profile is not configured.")
    return coordinator


def _require_advisor(actor):
    if getattr(actor, "role", None) != User.Role.ADVISOR:
        raise PermissionDenied("Only the academic advisor can perform this action.")
    advisor = get_profile(actor, "advisor_profile")
    if advisor is None:
        raise PermissionDenied("Your advisor profile is not configured.")
    return advisor


def _active_department_coordinators(department_id):
    return list(
        User.objects.filter(
            role=User.Role.COORDINATOR,
            is_active=True,
            coordinator_profile__department_id=department_id,
        ).order_by("id")
    )


def _active_advisor_user(placement):
    assignment = (
        AdvisorAssignment.objects.filter(placement=placement, is_active=True)
        .select_related("advisor__user")
        .first()
    )
    if assignment is None or not assignment.advisor.user.is_active:
        return None
    return assignment.advisor.user


def _lock_placement_for_coordinator(coordinator, placement_id):
    return get_object_or_404(
        Placement.objects.select_for_update(of=("self",)).select_related(
            "application__student__user",
            "application__student__program__department",
            "application__position__company",
        ),
        pk=placement_id,
        application__student__program__department_id=coordinator.department_id,
    )


def _lock_placement_for_advisor(advisor, placement_id, *, require_active):
    """Lock a placement visible to the advisor via any assignment row.

    An advisor with no assignment row for the placement (or an unknown placement)
    receives 404; an advisor whose assignment rows are all historical receives 403
    when an active assignment is required (A-43).
    """
    visible_placement_ids = AdvisorAssignment.objects.filter(
        advisor=advisor
    ).values("placement_id")
    placement = get_object_or_404(
        Placement.objects.select_for_update(of=("self",))
        .select_related(
            "application__student__user",
            "application__student__program__department",
            "application__position__company",
        )
        .filter(pk__in=visible_placement_ids),
        pk=placement_id,
    )
    if require_active:
        has_active = AdvisorAssignment.objects.filter(
            placement=placement,
            advisor=advisor,
            is_active=True,
        ).exists()
        if not has_active:
            raise PermissionDenied(
                "Only an actively assigned academic advisor can perform this action."
            )
    return placement


def _clean_letter_and_score(*, letter_grade, numeric_score, absence_failure_triggered):
    cleaned_letter = ("" if letter_grade is None else str(letter_grade)).strip()
    if not cleaned_letter:
        raise DRFValidationError({"letter_grade": ["This field may not be blank."]})
    if len(cleaned_letter) > 5:
        raise DRFValidationError(
            {"letter_grade": ["Ensure this field has no more than 5 characters."]}
        )
    if absence_failure_triggered:
        if cleaned_letter.upper() != "F":
            raise DRFValidationError(
                {
                    "letter_grade": [
                        "The placement has an unexcused-absence failure; the letter "
                        "grade must be F."
                    ]
                }
            )
        cleaned_letter = "F"

    cleaned_score = None
    if numeric_score is not None and numeric_score != "":
        try:
            score = Decimal(str(numeric_score))
        except (InvalidOperation, ValueError, TypeError) as exc:
            raise DRFValidationError(
                {"numeric_score": ["A valid number is required."]}
            ) from exc
        if not score.is_finite():
            raise DRFValidationError({"numeric_score": ["A finite number is required."]})
        if score < 0 or score > 100:
            raise DRFValidationError(
                {"numeric_score": ["Numeric score must be between 0 and 100."]}
            )
        try:
            quantized = score.quantize(Decimal("0.01"))
        except InvalidOperation as exc:
            raise DRFValidationError(
                {"numeric_score": ["Numeric score must have at most two decimal places."]}
            ) from exc
        if score != quantized:
            raise DRFValidationError(
                {"numeric_score": ["Numeric score must have at most two decimal places."]}
            )
        cleaned_score = quantized
    return cleaned_letter, cleaned_score


def _clean_optional_text(value, *, field, max_length=2000):
    cleaned = (value or "").strip()
    if len(cleaned) > max_length:
        raise DRFValidationError(
            {field: [f"Ensure this field has no more than {max_length} characters."]}
        )
    return cleaned


def _clean_required_text(value, *, field, message, max_length=2000):
    cleaned = (value or "").strip()
    if not cleaned:
        raise DRFValidationError({field: [message]})
    if len(cleaned) > max_length:
        raise DRFValidationError(
            {field: [f"Ensure this field has no more than {max_length} characters."]}
        )
    return cleaned


def _grade_snapshot(grade):
    if grade is None:
        return None
    return {
        "status": grade.status,
        "letter_grade": grade.letter_grade,
        "numeric_score": (
            str(grade.numeric_score) if grade.numeric_score is not None else None
        ),
        "remarks": grade.remarks,
        "provisional_reason": grade.provisional_reason,
    }


def _base_grade_metadata(placement, grade):
    student = placement.application.student
    position = placement.application.position
    company = position.company
    return {
        "placement_id": placement.pk,
        "grade_id": grade.pk,
        "student_id": student.pk,
        "student_number": student.student_number,
        "position_id": position.pk,
        "position_title": position.title,
        "company_id": company.pk,
        "company_name": company.name,
        "letter_grade": grade.letter_grade,
        "numeric_score": (
            str(grade.numeric_score) if grade.numeric_score is not None else None
        ),
    }


def _submitted_supervisor_evaluation_exists(placement):
    return SupervisorEvaluation.objects.filter(
        placement=placement,
        status=SupervisorEvaluation.Status.SUBMITTED,
    ).exists()


def _save_grade(grade, *, placement, status, letter_grade, numeric_score, remarks,
                provisional_reason, actor, now):
    if grade is None:
        return FinalGrade.objects.create(
            placement=placement,
            status=status,
            letter_grade=letter_grade,
            numeric_score=numeric_score,
            provisional_reason=provisional_reason,
            remarks=remarks,
            entered_by=actor,
            entered_at=now,
            finalized_by=None,
            finalized_at=None,
        )
    grade.status = status
    grade.letter_grade = letter_grade
    grade.numeric_score = numeric_score
    grade.provisional_reason = provisional_reason
    grade.remarks = remarks
    grade.entered_by = actor
    grade.entered_at = now
    grade.finalized_by = None
    grade.finalized_at = None
    grade.save(
        update_fields=[
            "status",
            "letter_grade",
            "numeric_score",
            "provisional_reason",
            "remarks",
            "entered_by",
            "entered_at",
            "finalized_by",
            "finalized_at",
            "updated_at",
        ]
    )
    return grade


# ---------------------------------------------------------------------------
# Provisional grade (A-08, A-43)
# ---------------------------------------------------------------------------


def enter_provisional_grade(
    actor,
    placement_id,
    *,
    letter_grade,
    numeric_score=None,
    remarks="",
    provisional_reason,
    request=None,
) -> FinalGrade:
    """Enter or replace a provisional grade when supervisor evaluation is missing."""
    role = getattr(actor, "role", None)
    if role == User.Role.COORDINATOR:
        coordinator = _require_coordinator(actor)
        advisor = None
    elif role == User.Role.ADVISOR:
        advisor = _require_advisor(actor)
        coordinator = None
    else:
        raise PermissionDenied(
            "Only the department coordinator or active academic advisor can enter a "
            "provisional grade."
        )

    cleaned_reason = _clean_required_text(
        provisional_reason,
        field="provisional_reason",
        message="A reason is required for a provisional grade.",
    )
    cleaned_remarks = _clean_optional_text(remarks, field="remarks")

    with transaction.atomic():
        if coordinator is not None:
            placement = _lock_placement_for_coordinator(coordinator, placement_id)
        else:
            placement = _lock_placement_for_advisor(
                advisor, placement_id, require_active=True
            )
        if placement.status != Placement.Status.OFFICIAL:
            raise DRFValidationError(
                {
                    "status": [
                        "A provisional grade can only be recorded for an official "
                        f"placement (current status: {placement.status})."
                    ]
                }
            )
        grade = (
            FinalGrade.objects.select_for_update(of=("self",))
            .filter(placement_id=placement.pk)
            .first()
        )
        if grade is not None and grade.status == FinalGrade.Status.FINALIZED:
            raise DRFValidationError(
                {"status": ["A finalized grade cannot be changed."]}
            )
        if _submitted_supervisor_evaluation_exists(placement):
            raise DRFValidationError(
                {
                    "supervisor_evaluation": [
                        "A provisional grade cannot be entered after the supervisor "
                        "evaluation has been submitted."
                    ]
                }
            )
        cleaned_letter, cleaned_score = _clean_letter_and_score(
            letter_grade=letter_grade,
            numeric_score=numeric_score,
            absence_failure_triggered=placement.absence_failure_triggered,
        )

        previous = _grade_snapshot(grade)
        now = timezone.now()
        grade = _save_grade(
            grade,
            placement=placement,
            status=FinalGrade.Status.PROVISIONAL,
            letter_grade=cleaned_letter,
            numeric_score=cleaned_score,
            remarks=cleaned_remarks,
            provisional_reason=cleaned_reason,
            actor=actor,
            now=now,
        )

        student = placement.application.student
        position = placement.application.position
        company = position.company
        record_audit(
            actor=actor,
            action="grade.provisional_entered",
            entity_type="grading.FinalGrade",
            entity_id=grade.pk,
            summary=(
                f"Entered provisional grade {grade.letter_grade} for placement "
                f"#{placement.pk} ({student.student_number})."
            ),
            metadata={
                **_base_grade_metadata(placement, grade),
                "status_from": previous["status"] if previous else None,
                "status_to": FinalGrade.Status.PROVISIONAL,
                "provisional_reason": cleaned_reason,
                "remarks": cleaned_remarks,
                "entered_by_user_id": actor.pk,
                "entered_at": now.isoformat(),
                "previous": previous,
            },
            request=request,
        )

        recipients = [student.user]
        if coordinator is not None:
            advisor_user = _active_advisor_user(placement)
            if advisor_user is not None:
                recipients.append(advisor_user)
        else:
            recipients.extend(
                _active_department_coordinators(student.program.department_id)
            )
        message = (
            f"A PROVISIONAL grade of {grade.letter_grade} has been recorded for "
            f"{student.user.full_name} ({student.student_number}) for placement "
            f"#{placement.pk} ({position.title} at {company.name}). Reason: "
            f"{cleaned_reason} This is provisional and does not complete the placement "
            "or issue a completion certificate."
        )
        for recipient in recipients:
            notify(
                recipient=recipient,
                category=Notification.Category.GRADE,
                title="Provisional grade recorded",
                message=message,
            )
    return grade


# ---------------------------------------------------------------------------
# Proposed final grade (C-07, A-43)
# ---------------------------------------------------------------------------


def propose_final_grade(
    actor,
    placement_id,
    *,
    letter_grade,
    numeric_score=None,
    remarks="",
    request=None,
) -> FinalGrade:
    """Active advisor proposes the final grade for an official placement."""
    advisor = _require_advisor(actor)
    cleaned_remarks = _clean_optional_text(remarks, field="remarks")

    with transaction.atomic():
        placement = _lock_placement_for_advisor(
            advisor, placement_id, require_active=True
        )
        if placement.status != Placement.Status.OFFICIAL:
            raise DRFValidationError(
                {
                    "status": [
                        "A final grade can only be proposed for an official placement "
                        f"(current status: {placement.status})."
                    ]
                }
            )
        grade = (
            FinalGrade.objects.select_for_update(of=("self",))
            .filter(placement_id=placement.pk)
            .first()
        )
        if grade is not None and grade.status == FinalGrade.Status.FINALIZED:
            raise DRFValidationError(
                {"status": ["A finalized grade cannot be changed."]}
            )
        if not _submitted_supervisor_evaluation_exists(placement):
            raise DRFValidationError(
                {
                    "supervisor_evaluation": [
                        "The supervisor evaluation must be submitted before a final "
                        "grade can be proposed."
                    ]
                }
            )
        if not FinalReport.objects.filter(placement_id=placement.pk).exists():
            raise DRFValidationError(
                {
                    "final_report": [
                        "A final report must be submitted before a final grade can be "
                        "proposed."
                    ]
                }
            )
        cleaned_letter, cleaned_score = _clean_letter_and_score(
            letter_grade=letter_grade,
            numeric_score=numeric_score,
            absence_failure_triggered=placement.absence_failure_triggered,
        )

        previous = _grade_snapshot(grade)
        now = timezone.now()
        grade = _save_grade(
            grade,
            placement=placement,
            status=FinalGrade.Status.PROPOSED,
            letter_grade=cleaned_letter,
            numeric_score=cleaned_score,
            remarks=cleaned_remarks,
            provisional_reason="",
            actor=actor,
            now=now,
        )

        student = placement.application.student
        position = placement.application.position
        company = position.company
        record_audit(
            actor=actor,
            action="grade.proposed",
            entity_type="grading.FinalGrade",
            entity_id=grade.pk,
            summary=(
                f"Proposed final grade {grade.letter_grade} for placement "
                f"#{placement.pk} ({student.student_number})."
            ),
            metadata={
                **_base_grade_metadata(placement, grade),
                "status_from": previous["status"] if previous else None,
                "status_to": FinalGrade.Status.PROPOSED,
                "remarks": cleaned_remarks,
                "entered_by_user_id": actor.pk,
                "entered_at": now.isoformat(),
                "previous": previous,
            },
            request=request,
        )

        recipients = _active_department_coordinators(student.program.department_id)
        message = (
            f"{actor.full_name} proposed a final grade of {grade.letter_grade} for "
            f"{student.user.full_name} ({student.student_number}) for placement "
            f"#{placement.pk} ({position.title} at {company.name}). The grade is "
            "awaiting coordinator finalization."
        )
        for recipient in recipients:
            notify(
                recipient=recipient,
                category=Notification.Category.GRADE,
                title="Final grade proposed",
                message=message,
            )
    return grade


# ---------------------------------------------------------------------------
# Finalization, placement completion and certificate (FR-19, FR-20, C-08, A-08)
# ---------------------------------------------------------------------------


def finalize_final_grade(actor, placement_id, *, request=None) -> FinalGrade:
    """Coordinator finalizes the proposed grade, completes the placement and issues
    the completion certificate in one transaction (A-43, A-44)."""
    coordinator = _require_coordinator(actor)

    with transaction.atomic():
        placement = _lock_placement_for_coordinator(coordinator, placement_id)
        if placement.status != Placement.Status.OFFICIAL:
            raise DRFValidationError(
                {
                    "status": [
                        "A final grade can only be finalized for an official placement "
                        f"(current status: {placement.status})."
                    ]
                }
            )
        grade = (
            FinalGrade.objects.select_for_update(of=("self",))
            .filter(placement_id=placement.pk)
            .first()
        )
        if grade is None:
            raise DRFValidationError(
                {"grade": ["No final grade has been proposed for this placement."]}
            )
        if grade.status == FinalGrade.Status.PROVISIONAL:
            raise DRFValidationError(
                {
                    "status": [
                        "A provisional grade cannot be finalized; it must first be "
                        "replaced by a proposed final grade after the supervisor "
                        "evaluation is submitted."
                    ]
                }
            )
        if grade.status != FinalGrade.Status.PROPOSED:
            raise DRFValidationError(
                {
                    "status": [
                        "Only a proposed final grade can be finalized "
                        f"(current status: {grade.status})."
                    ]
                }
            )
        if not _submitted_supervisor_evaluation_exists(placement):
            raise DRFValidationError(
                {
                    "supervisor_evaluation": [
                        "A submitted supervisor evaluation is required before the "
                        "final grade can be finalized."
                    ]
                }
            )
        report = (
            FinalReport.objects.filter(placement_id=placement.pk)
            .only("id", "is_late", "late_acknowledged_at")
            .first()
        )
        if report is None:
            raise DRFValidationError(
                {
                    "final_report": [
                        "A final report is required before the final grade can be "
                        "finalized."
                    ]
                }
            )
        if report.is_late and report.late_acknowledged_at is None:
            raise DRFValidationError(
                {
                    "late_acknowledged_at": [
                        "The late final report must be acknowledged before the final "
                        "grade can be finalized."
                    ]
                }
            )
        latest_defense = (
            Defense.objects.filter(
                placement=placement,
                status=Defense.Status.COMPLETED,
            )
            .order_by("-scheduled_at", "-id")
            .first()
        )
        if latest_defense is None or latest_defense.outcome != Defense.Outcome.PASSED:
            raise DRFValidationError(
                {
                    "defense": [
                        "The latest completed defense must have a PASSED outcome before "
                        "the final grade can be finalized."
                    ]
                }
            )
        if placement.absence_failure_triggered and grade.letter_grade != "F":
            raise DRFValidationError(
                {
                    "letter_grade": [
                        "The placement has an unexcused-absence failure; the letter "
                        "grade must be F. Submit a new proposed grade before finalizing."
                    ]
                }
            )

        now = timezone.now()
        previous_grade_status = grade.status
        grade.status = FinalGrade.Status.FINALIZED
        grade.finalized_by = actor
        grade.finalized_at = now
        grade.provisional_reason = ""
        grade.save(
            update_fields=[
                "status",
                "finalized_by",
                "finalized_at",
                "provisional_reason",
                "updated_at",
            ]
        )
        placement.status = Placement.Status.COMPLETED
        placement.completed_at = now
        placement.save(update_fields=["status", "completed_at", "updated_at"])

        certificate = issue_completion_certificate(
            placement=placement,
            final_grade=grade,
            issued_by=actor,
            issued_at=now,
        )
        document = certificate.document
        student = placement.application.student
        position = placement.application.position
        company = position.company
        base_metadata = _base_grade_metadata(placement, grade)

        record_audit(
            actor=actor,
            action="document.generated",
            entity_type="documents.Document",
            entity_id=document.pk,
            summary=(
                f"Generated completion certificate PDF {certificate.certificate_number} "
                f"for placement #{placement.pk}."
            ),
            metadata={
                "document_id": document.pk,
                "document_type": Document.DocumentType.COMPLETION_CERTIFICATE,
                "placement_id": placement.pk,
                "certificate_number": certificate.certificate_number,
                "original_filename": document.original_filename,
                "content_type": document.content_type,
                "size_bytes": document.size_bytes,
                "sha256": document.sha256,
                "is_generated": True,
            },
            request=request,
        )
        record_audit(
            actor=actor,
            action="certificate.issued",
            entity_type="documents.CompletionCertificate",
            entity_id=certificate.pk,
            summary=(
                f"Issued completion certificate {certificate.certificate_number} for "
                f"placement #{placement.pk} ({student.student_number})."
            ),
            metadata={
                **base_metadata,
                "certificate_id": certificate.pk,
                "certificate_number": certificate.certificate_number,
                "document_id": document.pk,
                "issued_by_user_id": actor.pk,
                "issued_at": now.isoformat(),
            },
            request=request,
        )
        record_audit(
            actor=actor,
            action="grade.finalized",
            entity_type="grading.FinalGrade",
            entity_id=grade.pk,
            summary=(
                f"Finalized grade {grade.letter_grade} for placement #{placement.pk} "
                f"({student.student_number})."
            ),
            metadata={
                **base_metadata,
                "status_from": previous_grade_status,
                "status_to": FinalGrade.Status.FINALIZED,
                "provisional_reason": "",
                "finalized_by_user_id": actor.pk,
                "finalized_at": now.isoformat(),
                "certificate_number": certificate.certificate_number,
                "certificate_document_id": document.pk,
            },
            request=request,
        )
        record_audit(
            actor=actor,
            action="placement.completed",
            entity_type="placements.Placement",
            entity_id=placement.pk,
            summary=(
                f"Completed placement #{placement.pk} for {student.student_number} after "
                f"final grade finalization."
            ),
            metadata={
                "placement_id": placement.pk,
                "application_id": placement.application_id,
                "student_id": student.pk,
                "student_number": student.student_number,
                "position_id": position.pk,
                "position_title": position.title,
                "company_id": company.pk,
                "company_name": company.name,
                "status_from": Placement.Status.OFFICIAL,
                "status_to": Placement.Status.COMPLETED,
                "completed_at": now.isoformat(),
                "final_grade": grade.letter_grade,
                "certificate_number": certificate.certificate_number,
            },
            request=request,
        )

        notify(
            recipient=student.user,
            category=Notification.Category.GRADE,
            title="Final grade finalized",
            message=(
                f"Your final grade for placement #{placement.pk} ({position.title} at "
                f"{company.name}) has been finalized: {grade.letter_grade}."
            ),
        )
        notify(
            recipient=student.user,
            category=Notification.Category.CERTIFICATE,
            title="Completion certificate issued",
            message=(
                "Your internship completion certificate "
                f"{certificate.certificate_number} has been issued and is available for "
                "download."
            ),
        )
        advisor_user = _active_advisor_user(placement)
        if advisor_user is not None:
            notify(
                recipient=advisor_user,
                category=Notification.Category.GRADE,
                title="Final grade finalized",
                message=(
                    f"The final grade for {student.user.full_name} "
                    f"({student.student_number}) for placement #{placement.pk} has been "
                    f"finalized: {grade.letter_grade}."
                ),
            )
    return grade
