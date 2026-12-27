"""Placement workflow services: endorsement, cancellation, advisor assignment (C-04, A-30..A-33)."""

from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied
from rest_framework.exceptions import ValidationError as DRFValidationError

from apps.accounts.models import Advisor, User
from apps.accounts.selectors import get_profile
from apps.applications.models import Application
from apps.applications.services import auto_cancel_pending_applications
from apps.audit.services import record_audit
from apps.notifications.models import Notification
from apps.notifications.services import notify
from apps.opportunities.selectors import reserved_slots_for

from .models import AdvisorAssignment, Placement

PENDING_ENDORSEMENT = Placement.Status.PENDING_ENDORSEMENT
OFFICIAL = Placement.Status.OFFICIAL
CANCELLED = Placement.Status.CANCELLED


def _require_coordinator(actor):
    if getattr(actor, "role", None) != User.Role.COORDINATOR:
        raise PermissionDenied("Only the department coordinator can perform this action.")
    coordinator = get_profile(actor, "coordinator_profile")
    if coordinator is None:
        raise PermissionDenied("Your coordinator profile is not configured.")
    return coordinator


def _lock_placement_for_coordinator(coordinator, placement_id):
    return get_object_or_404(
        Placement.objects.select_for_update(of=("self",)).select_related(
            "application__student__user",
            "application__student__program__department",
            "application__position__company",
            "verified_by",
            "uil_endorsed_by",
        ),
        pk=placement_id,
        application__student__program__department_id=coordinator.department_id,
    )


def _require_reason(reason):
    cleaned = (reason or "").strip()
    if not cleaned:
        raise DRFValidationError({"reason": ["A reason is required."]})
    return cleaned


def endorse_placement(actor, placement_id, request=None) -> Placement:
    """UIL endorsement (A-30).

    - On a `PENDING_ENDORSEMENT` placement (endorsement mandatory): moves it to
      `OFFICIAL`, marks the application `PLACED`, and auto-cancels the student's other
      pending applications.
    - On an `OFFICIAL`, not-yet-endorsed placement (endorsement optional): records the
      endorsement without changing the placement or application status.
    """
    if getattr(actor, "role", None) != User.Role.UIL_ADMIN:
        raise PermissionDenied("Only a UIL Admin can endorse placements.")
    if not getattr(actor, "is_active", False):
        raise PermissionDenied("Only an active UIL Admin can endorse placements.")

    with transaction.atomic():
        placement = get_object_or_404(
            Placement.objects.select_for_update(of=("self",)).select_related(
                "application__student__user",
                "application__student__program__department",
                "application__position__company",
                "verified_by",
                "uil_endorsed_by",
            ),
            pk=placement_id,
        )
        application = Application.objects.select_for_update(of=("self",)).get(
            pk=placement.application_id
        )
        placement.application = application
        if placement.status not in (PENDING_ENDORSEMENT, OFFICIAL):
            raise DRFValidationError(
                {
                    "status": [
                        "Only pending-endorsement or official placements can be endorsed "
                        f"(current status: {placement.status})."
                    ]
                }
            )
        if placement.uil_endorsed_at is not None:
            raise DRFValidationError(
                {"status": ["This placement has already been endorsed by the UIL."]}
            )

        now = timezone.now()
        student = application.student
        position = application.position
        company = position.company
        placement.uil_endorsed_by = actor
        placement.uil_endorsed_at = now
        base_metadata = {
            "placement_id": placement.pk,
            "application_id": application.pk,
            "student_id": student.pk,
            "student_number": student.student_number,
            "position_id": position.pk,
            "position_title": position.title,
            "company_id": company.pk,
            "company_name": company.name,
            "start_date": placement.start_date.isoformat(),
            "end_date": placement.end_date.isoformat(),
        }

        if placement.status == PENDING_ENDORSEMENT:
            if application.status != Application.Status.APPROVED:
                raise DRFValidationError(
                    {
                        "status": [
                            "The application for this placement is not awaiting endorsement "
                            f"(current status: {application.status})."
                        ]
                    }
                )
            placement.status = OFFICIAL
            placement.save(
                update_fields=["status", "uil_endorsed_by", "uil_endorsed_at", "updated_at"]
            )
            application.status = Application.Status.PLACED
            application.save(update_fields=["status", "updated_at"])
            cancelled_ids = auto_cancel_pending_applications(
                application=application,
                actor=actor,
                placement=placement,
                now=now,
                request=request,
            )
            record_audit(
                actor=actor,
                action="placement.endorsed",
                entity_type="placements.Placement",
                entity_id=placement.pk,
                summary=(
                    f"UIL endorsed placement #{placement.pk}; application #{application.pk} "
                    "is now PLACED."
                ),
                metadata={
                    **base_metadata,
                    "placement_from": PENDING_ENDORSEMENT,
                    "placement_to": OFFICIAL,
                    "application_from": Application.Status.APPROVED,
                    "application_to": Application.Status.PLACED,
                    "auto_cancelled_application_ids": cancelled_ids,
                },
                request=request,
            )
            message = (
                f"Your placement for {position.title} at {company.name} has been endorsed by "
                "the UIL office and is now official."
            )
            if cancelled_ids:
                message = (
                    f"{message} Your other pending applications were automatically cancelled."
                )
            notify(
                recipient=student.user,
                category=Notification.Category.PLACEMENT,
                title="Placement endorsed and confirmed",
                message=message,
            )
        else:
            placement.save(update_fields=["uil_endorsed_by", "uil_endorsed_at", "updated_at"])
            record_audit(
                actor=actor,
                action="placement.endorsed",
                entity_type="placements.Placement",
                entity_id=placement.pk,
                summary=f"UIL recorded an endorsement on official placement #{placement.pk}.",
                metadata={
                    **base_metadata,
                    "placement_from": OFFICIAL,
                    "placement_to": OFFICIAL,
                    "application_from": application.status,
                    "application_to": application.status,
                    "auto_cancelled_application_ids": [],
                },
                request=request,
            )
            notify(
                recipient=student.user,
                category=Notification.Category.PLACEMENT,
                title="Placement endorsed",
                message=(
                    f"Your placement for {position.title} at {company.name} has been "
                    "endorsed by the UIL office."
                ),
            )
    return placement


def cancel_placement(actor, placement_id, *, reason, request=None) -> Placement:
    """Cancel a placement (A-31), cancel its application, and release the reserved slot."""
    coordinator = _require_coordinator(actor)
    cleaned_reason = _require_reason(reason)
    with transaction.atomic():
        placement = _lock_placement_for_coordinator(coordinator, placement_id)
        if placement.status not in (PENDING_ENDORSEMENT, OFFICIAL):
            raise DRFValidationError(
                {
                    "status": [
                        "Only pending-endorsement or official placements can be cancelled "
                        f"(current status: {placement.status})."
                    ]
                }
            )
        application = Application.objects.select_for_update(of=("self",)).select_related(
            "student__user",
            "student__program__department",
            "position__company",
        ).get(pk=placement.application_id)
        expected_statuses = {
            PENDING_ENDORSEMENT: Application.Status.APPROVED,
            OFFICIAL: Application.Status.PLACED,
        }
        if application.status != expected_statuses[placement.status]:
            raise DRFValidationError(
                {
                    "status": [
                        "The application status is inconsistent with the placement status "
                        f"(application: {application.status}, placement: {placement.status})."
                    ]
                }
            )
        placement.application = application
        now = timezone.now()
        previous_placement_status = placement.status
        previous_application_status = application.status
        position = application.position
        student = application.student
        reserved_before = reserved_slots_for(position)

        active_assignments = list(
            AdvisorAssignment.objects.select_for_update(of=("self",)).filter(
                placement=placement, is_active=True
            )
        )
        ended_assignment_ids = []
        for assignment in active_assignments:
            assignment.is_active = False
            assignment.ended_at = now
            assignment.save(update_fields=["is_active", "ended_at"])
            ended_assignment_ids.append(assignment.pk)

        placement.status = CANCELLED
        placement.cancelled_at = now
        placement.cancellation_reason = cleaned_reason
        placement.save(
            update_fields=["status", "cancelled_at", "cancellation_reason", "updated_at"]
        )
        application.status = Application.Status.CANCELLED
        application.reviewed_by = actor
        application.reviewed_at = now
        application.decision_note = cleaned_reason
        application.save(
            update_fields=[
                "status",
                "reviewed_by",
                "reviewed_at",
                "decision_note",
                "updated_at",
            ]
        )
        reserved_after = reserved_slots_for(position)
        record_audit(
            actor=actor,
            action="placement.cancelled",
            entity_type="placements.Placement",
            entity_id=placement.pk,
            summary=(
                f"Cancelled placement #{placement.pk} for application #{application.pk} "
                f"and released the reserved slot: {cleaned_reason}"
            ),
            metadata={
                "placement_id": placement.pk,
                "application_id": application.pk,
                "student_id": student.pk,
                "student_number": student.student_number,
                "position_id": position.pk,
                "position_title": position.title,
                "company_id": position.company_id,
                "company_name": position.company.name,
                "reason": cleaned_reason,
                "placement_from": previous_placement_status,
                "placement_to": CANCELLED,
                "application_from": previous_application_status,
                "application_to": Application.Status.CANCELLED,
                "reserved_slots_before": reserved_before,
                "reserved_slots_after": reserved_after,
                "slots": position.slots,
                "ended_advisor_assignment_ids": ended_assignment_ids,
            },
            request=request,
        )
        notify(
            recipient=student.user,
            category=Notification.Category.PLACEMENT,
            title="Placement cancelled",
            message=(
                f"Your placement for {position.title} at {position.company.name} was "
                f"cancelled. Reason: {cleaned_reason}. You may apply to other positions."
            ),
        )
    return placement


def assign_advisor(actor, placement_id, *, advisor_id, reason="", request=None) -> Placement:
    """Assign or reassign the academic advisor for an OFFICIAL placement (A-33).

    Reassignment requires a non-empty reason, closes the current active row and inserts
    a new active row; history rows are preserved.
    """
    coordinator = _require_coordinator(actor)
    cleaned_reason = (reason or "").strip()
    with transaction.atomic():
        placement = _lock_placement_for_coordinator(coordinator, placement_id)
        if placement.status != OFFICIAL:
            raise DRFValidationError(
                {
                    "status": [
                        "An advisor can only be assigned to an official placement "
                        f"(current status: {placement.status})."
                    ]
                }
            )
        advisor = (
            Advisor.objects.select_for_update(of=("self",))
            .select_related("user", "department")
            .filter(pk=advisor_id, department_id=coordinator.department_id)
            .first()
        )
        if advisor is None or not advisor.user.is_active:
            raise DRFValidationError(
                {
                    "advisor": [
                        "Select an active advisor from the student's department."
                    ]
                }
            )

        active = (
            AdvisorAssignment.objects.select_for_update(of=("self",))
            .select_related("advisor__user")
            .filter(placement=placement, is_active=True)
            .first()
        )
        if active is not None and active.advisor_id == advisor.pk:
            raise DRFValidationError(
                {"advisor": ["This advisor is already assigned to the placement."]}
            )
        if active is not None and not cleaned_reason:
            raise DRFValidationError(
                {"reason": ["A reason is required to reassign an advisor."]}
            )

        now = timezone.now()
        previous_advisor_id = None
        previous_assignment_id = None
        if active is not None:
            previous_advisor_id = active.advisor_id
            previous_assignment_id = active.pk
            active.is_active = False
            active.ended_at = now
            active.save(update_fields=["is_active", "ended_at"])

        assignment = AdvisorAssignment.objects.create(
            placement=placement,
            advisor=advisor,
            assigned_by=actor,
            assigned_at=now,
            is_active=True,
            change_reason=cleaned_reason,
        )
        application = placement.application
        student = application.student
        position = application.position
        company = position.company
        reassigned = active is not None

        record_audit(
            actor=actor,
            action="placement.advisor_assigned",
            entity_type="placements.Placement",
            entity_id=placement.pk,
            summary=(
                f"{'Reassigned' if reassigned else 'Assigned'} academic advisor "
                f"{advisor.user.full_name} to placement #{placement.pk}."
            ),
            metadata={
                "placement_id": placement.pk,
                "assignment_id": assignment.pk,
                "student_id": student.pk,
                "student_number": student.student_number,
                "advisor_id": advisor.pk,
                "advisor_user_id": advisor.user_id,
                "advisor_name": advisor.user.full_name,
                "previous_advisor_id": previous_advisor_id,
                "previous_assignment_id": previous_assignment_id,
                "reassigned": reassigned,
                "reason": cleaned_reason,
            },
            request=request,
        )

        advisor_notice_title = (
            "Internship advisee reassigned to you"
            if reassigned
            else "New internship advisee assigned"
        )
        notify(
            recipient=advisor.user,
            category=Notification.Category.PLACEMENT,
            title=advisor_notice_title,
            message=(
                f"You are now the academic advisor for {student.user.full_name} "
                f"({student.student_number}) during the internship for {position.title} "
                f"at {company.name} ({placement.start_date} to {placement.end_date})."
            ),
        )
        if active is not None and active.advisor.user.is_active:
            notify(
                recipient=active.advisor.user,
                category=Notification.Category.PLACEMENT,
                title="Internship advisee reassigned",
                message=(
                    f"{student.user.full_name} ({student.student_number}) has been "
                    "reassigned to another academic advisor. Historical logbooks and "
                    "records remain available to view."
                ),
            )
        notify(
            recipient=student.user,
            category=Notification.Category.PLACEMENT,
            title=(
                "Academic advisor changed" if reassigned else "Academic advisor assigned"
            ),
            message=(
                f"Your academic advisor is now {advisor.user.full_name}. "
                "Share logbook updates and raise any internship issues with them."
            ),
        )
    return placement
