"""Defense workflow services: scheduling, outcome and cancellation (FR-18, A-07, A-42)."""

from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied
from rest_framework.exceptions import ValidationError as DRFValidationError

from apps.accounts.models import User
from apps.accounts.selectors import get_profile
from apps.audit.services import record_audit
from apps.notifications.models import Notification
from apps.notifications.services import notify
from apps.placements.models import AdvisorAssignment, Placement

from .models import Defense


def _require_coordinator(actor):
    if getattr(actor, "role", None) != User.Role.COORDINATOR:
        raise PermissionDenied("Only the department coordinator can manage defenses.")
    coordinator = get_profile(actor, "coordinator_profile")
    if coordinator is None:
        raise PermissionDenied("Your coordinator profile is not configured.")
    return coordinator


def _active_advisor_user(placement):
    assignment = (
        AdvisorAssignment.objects.filter(placement=placement, is_active=True)
        .select_related("advisor__user")
        .first()
    )
    if assignment is None or not assignment.advisor.user.is_active:
        return None
    return assignment.advisor.user


def _placement_for_coordinator(coordinator, placement_id):
    return get_object_or_404(
        Placement.objects.select_for_update(of=("self",)).select_related(
            "application__student__user",
            "application__student__program__department",
            "application__position__company",
        ),
        pk=placement_id,
        application__student__program__department_id=coordinator.department_id,
    )


def _locked_defense_for_coordinator(coordinator, defense_id):
    preview = get_object_or_404(
        Defense.objects.filter(
            placement__application__student__program__department_id=(
                coordinator.department_id
            )
        ),
        pk=defense_id,
    )
    # Lock ordering: placement first, then defense (matches grade finalization).
    placement = _placement_for_coordinator(coordinator, preview.placement_id)
    defense = get_object_or_404(
        Defense.objects.select_for_update(of=("self",)),
        pk=defense_id,
    )
    defense.placement = placement
    return defense


def _clean_notes(notes, *, field="notes", max_length=5000):
    cleaned = (notes or "").strip()
    if len(cleaned) > max_length:
        raise DRFValidationError(
            {field: [f"Ensure this field has no more than {max_length} characters."]}
        )
    return cleaned


def schedule_defense(
    actor,
    placement_id,
    *,
    scheduled_at,
    venue,
    notes="",
    request=None,
) -> Defense:
    """Schedule one final defense attempt for an OFFICIAL placement (A-42)."""
    coordinator = _require_coordinator(actor)
    if scheduled_at is None:
        raise DRFValidationError({"scheduled_at": ["This field is required."]})
    cleaned_venue = (venue or "").strip()
    if not cleaned_venue:
        raise DRFValidationError({"venue": ["Venue is required."]})
    if len(cleaned_venue) > 200:
        raise DRFValidationError(
            {"venue": ["Ensure this field has no more than 200 characters."]}
        )
    cleaned_notes = _clean_notes(notes)

    with transaction.atomic():
        placement = _placement_for_coordinator(coordinator, placement_id)
        if placement.status != Placement.Status.OFFICIAL:
            raise DRFValidationError(
                {
                    "status": [
                        "A defense can only be scheduled for an official placement "
                        f"(current status: {placement.status})."
                    ]
                }
            )
        if Defense.objects.filter(
            placement=placement, status=Defense.Status.SCHEDULED
        ).exists():
            raise DRFValidationError(
                {"placement": ["This placement already has a scheduled defense."]}
            )

        defense = Defense.objects.create(
            placement=placement,
            scheduled_at=scheduled_at,
            venue=cleaned_venue,
            status=Defense.Status.SCHEDULED,
            outcome=None,
            notes=cleaned_notes,
            scheduled_by=actor,
        )
        student = placement.application.student
        position = placement.application.position
        company = position.company
        record_audit(
            actor=actor,
            action="defense.scheduled",
            entity_type="defenses.Defense",
            entity_id=defense.pk,
            summary=(
                f"Scheduled defense #{defense.pk} for placement #{placement.pk} "
                f"({student.student_number}) at {cleaned_venue}."
            ),
            metadata={
                "defense_id": defense.pk,
                "placement_id": placement.pk,
                "student_id": student.pk,
                "student_number": student.student_number,
                "position_id": position.pk,
                "company_id": company.pk,
                "company_name": company.name,
                "scheduled_at": scheduled_at.isoformat(),
                "venue": cleaned_venue,
                "notes": cleaned_notes,
            },
            request=request,
        )
        local_time = timezone.localtime(scheduled_at).isoformat()
        message = (
            f"A defense has been scheduled for {student.user.full_name} "
            f"({student.student_number}) on {local_time} at {cleaned_venue} "
            f"(placement #{placement.pk}, {position.title} at {company.name})."
        )
        recipients = [student.user]
        advisor_user = _active_advisor_user(placement)
        if advisor_user is not None:
            recipients.append(advisor_user)
        for recipient in recipients:
            notify(
                recipient=recipient,
                category=Notification.Category.DEFENSE,
                title="Defense scheduled",
                message=message,
            )
    return defense


def complete_defense(actor, defense_id, *, outcome, notes=None, request=None) -> Defense:
    """Record the outcome of a scheduled defense (A-07, A-42)."""
    coordinator = _require_coordinator(actor)
    outcome = (outcome or "").strip().upper()
    if outcome not in Defense.Outcome.values:
        raise DRFValidationError({"outcome": ["Outcome must be PASSED or FAILED."]})
    cleaned_notes = None
    if notes is not None:
        cleaned_notes = _clean_notes(notes)

    with transaction.atomic():
        defense = _locked_defense_for_coordinator(coordinator, defense_id)
        placement = defense.placement
        if placement.status != Placement.Status.OFFICIAL:
            raise DRFValidationError(
                {
                    "status": [
                        "A defense outcome can only be recorded while the placement is "
                        f"official (current status: {placement.status})."
                    ]
                }
            )
        if defense.status != Defense.Status.SCHEDULED:
            raise DRFValidationError(
                {
                    "status": [
                        "Only a scheduled defense can be completed "
                        f"(current status: {defense.status})."
                    ]
                }
            )
        previous_status = defense.status
        defense.status = Defense.Status.COMPLETED
        defense.outcome = outcome
        update_fields = ["status", "outcome", "updated_at"]
        if cleaned_notes is not None:
            defense.notes = cleaned_notes
            update_fields.append("notes")
        defense.save(update_fields=update_fields)

        student = placement.application.student
        position = placement.application.position
        company = position.company
        record_audit(
            actor=actor,
            action="defense.completed",
            entity_type="defenses.Defense",
            entity_id=defense.pk,
            summary=(
                f"Recorded defense outcome {outcome} for placement #{placement.pk} "
                f"({student.student_number})."
            ),
            metadata={
                "defense_id": defense.pk,
                "placement_id": placement.pk,
                "student_id": student.pk,
                "student_number": student.student_number,
                "position_id": position.pk,
                "company_id": company.pk,
                "company_name": company.name,
                "status_from": previous_status,
                "status_to": Defense.Status.COMPLETED,
                "outcome": outcome,
                "notes": defense.notes,
            },
            request=request,
        )
        message = (
            f"The defense for {student.user.full_name} ({student.student_number}) "
            f"(placement #{placement.pk}) was completed with outcome {outcome}."
        )
        if outcome == Defense.Outcome.FAILED:
            message = (
                f"{message} A later passing defense outcome is required before the final "
                "grade can be finalized."
            )
        recipients = [student.user]
        advisor_user = _active_advisor_user(placement)
        if advisor_user is not None:
            recipients.append(advisor_user)
        for recipient in recipients:
            notify(
                recipient=recipient,
                category=Notification.Category.DEFENSE,
                title="Defense outcome recorded",
                message=message,
            )
    return defense


def cancel_defense(actor, defense_id, *, reason="", request=None) -> Defense:
    """Cancel a scheduled defense so a new attempt can be scheduled (A-07, A-42)."""
    coordinator = _require_coordinator(actor)
    cleaned_reason = (reason or "").strip()
    if len(cleaned_reason) > 2000:
        raise DRFValidationError(
            {"reason": ["Ensure this field has no more than 2000 characters."]}
        )

    with transaction.atomic():
        defense = _locked_defense_for_coordinator(coordinator, defense_id)
        if defense.status != Defense.Status.SCHEDULED:
            raise DRFValidationError(
                {
                    "status": [
                        "Only a scheduled defense can be cancelled "
                        f"(current status: {defense.status})."
                    ]
                }
            )
        placement = defense.placement
        student = placement.application.student
        position = placement.application.position
        company = position.company
        previous_status = defense.status
        defense.status = Defense.Status.CANCELLED
        defense.outcome = None
        defense.save(update_fields=["status", "outcome", "updated_at"])

        record_audit(
            actor=actor,
            action="defense.cancelled",
            entity_type="defenses.Defense",
            entity_id=defense.pk,
            summary=(
                f"Cancelled scheduled defense #{defense.pk} for placement #{placement.pk} "
                f"({student.student_number})."
            ),
            metadata={
                "defense_id": defense.pk,
                "placement_id": placement.pk,
                "student_id": student.pk,
                "student_number": student.student_number,
                "position_id": position.pk,
                "company_id": company.pk,
                "company_name": company.name,
                "status_from": previous_status,
                "status_to": Defense.Status.CANCELLED,
                "reason": cleaned_reason,
            },
            request=request,
        )
        message = (
            f"The scheduled defense for {student.user.full_name} "
            f"({student.student_number}) (placement #{placement.pk}) was cancelled. "
            "A new defense date will be communicated."
        )
        if cleaned_reason:
            message = f"{message} Reason: {cleaned_reason}"
        recipients = [student.user]
        advisor_user = _active_advisor_user(placement)
        if advisor_user is not None:
            recipients.append(advisor_user)
        for recipient in recipients:
            notify(
                recipient=recipient,
                category=Notification.Category.DEFENSE,
                title="Defense cancelled",
                message=message,
            )
    return defense
