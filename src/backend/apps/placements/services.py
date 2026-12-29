"""Placement workflow services: endorsement, cancellation, advisor assignment,
company change requests (C-04, A-13, A-30..A-33, A-45)."""

from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied
from rest_framework.exceptions import ValidationError as DRFValidationError

from apps.accounts.models import Advisor, User
from apps.accounts.selectors import get_profile
from apps.applications.models import Application
from apps.applications.services import auto_cancel_pending_applications
from apps.audit.services import record_audit
from apps.documents.models import Document
from apps.documents.services import create_document
from apps.documents.validators import validate_and_read_upload
from apps.notifications.models import Notification
from apps.notifications.services import notify
from apps.opportunities.models import Position
from apps.opportunities.selectors import reserved_slots_for

from .models import AdvisorAssignment, Placement, PlacementChangeRequest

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


# ---------------------------------------------------------------------------
# Company change requests (A-13, A-45)
# ---------------------------------------------------------------------------


CHANGE_REQUEST_OPEN_STATUSES = (
    PlacementChangeRequest.Status.PENDING,
    PlacementChangeRequest.Status.AWAITING_UIL,
)


def _require_student(actor):
    if getattr(actor, "role", None) != User.Role.STUDENT:
        raise PermissionDenied("Only students can perform this action.")
    student = get_profile(actor, "student_profile")
    if student is None:
        raise PermissionDenied("Your student profile is not configured.")
    return student


def _require_uil_admin(actor):
    if getattr(actor, "role", None) != User.Role.UIL_ADMIN:
        raise PermissionDenied("Only a UIL Admin can perform this action.")
    if not getattr(actor, "is_active", False):
        raise PermissionDenied("Only an active UIL Admin can perform this action.")
    return actor


def _active_department_coordinators(department_id):
    return list(
        User.objects.filter(
            role=User.Role.COORDINATOR,
            is_active=True,
            coordinator_profile__department_id=department_id,
        ).order_by("id")
    )


def _active_uil_admins():
    return list(
        User.objects.filter(role=User.Role.UIL_ADMIN, is_active=True).order_by("id")
    )


def _clean_change_reason(reason, *, field="reason"):
    cleaned = (reason or "").strip()
    if not cleaned:
        raise DRFValidationError({field: ["A reason is required."]})
    if len(cleaned) > 2000:
        raise DRFValidationError(
            {field: ["Ensure this field has no more than 2000 characters."]}
        )
    return cleaned


def _clean_decision_note(note, *, decision):
    cleaned = (note or "").strip()
    if len(cleaned) > 2000:
        raise DRFValidationError(
            {"note": ["Ensure this field has no more than 2000 characters."]}
        )
    if decision == PlacementChangeRequest.Decision.REJECTED and not cleaned:
        raise DRFValidationError(
            {"note": ["A rejection note is required."]}
        )
    return cleaned


def _normalize_decision(decision):
    cleaned = (decision or "").strip().upper()
    if cleaned not in (
        PlacementChangeRequest.Decision.APPROVED,
        PlacementChangeRequest.Decision.REJECTED,
    ):
        raise DRFValidationError(
            {"decision": ["Decision must be APPROVED or REJECTED."]}
        )
    return cleaned


def _validate_change_target(*, target_position, old_position, student):
    errors = []
    if target_position is None:
        errors.append("Select a valid target position.")
    else:
        if target_position.status != Position.Status.ACTIVE:
            errors.append("The requested position is not active.")
        if not target_position.company.is_active:
            errors.append("The requested position's company is not active.")
        if target_position.company_id == old_position.company_id:
            errors.append(
                "The requested position must belong to a company different from the "
                "current placement company."
            )
        if reserved_slots_for(target_position) >= target_position.slots:
            errors.append("The requested position has no available slots.")
        if Application.objects.filter(
            student=student,
            position=target_position,
            status__in=Application.ACTIVE_STATUSES,
        ).exists():
            errors.append(
                "The student already has an active application for the requested "
                "position."
            )
    if errors:
        raise DRFValidationError({"requested_position": errors})


def _change_request_metadata(change_request):
    placement = change_request.placement
    student = placement.application.student
    old_position = placement.application.position
    old_company = old_position.company
    target_position = change_request.requested_position
    target_company = target_position.company
    return {
        "change_request_id": change_request.pk,
        "placement_id": placement.pk,
        "application_id": placement.application_id,
        "student_id": student.pk,
        "student_number": student.student_number,
        "current_position_id": old_position.pk,
        "current_position_title": old_position.title,
        "current_company_id": old_company.pk,
        "current_company_name": old_company.name,
        "requested_position_id": target_position.pk,
        "requested_position_title": target_position.title,
        "requested_company_id": target_company.pk,
        "requested_company_name": target_company.name,
        "reason": change_request.reason,
    }


def submit_change_request(
    actor,
    placement_id,
    *,
    requested_position,
    reason,
    uploaded_file,
    request=None,
) -> PlacementChangeRequest:
    """Owning student submits a company change request with appeal document (A-45)."""
    _require_student(actor)
    cleaned_reason = _clean_change_reason(reason)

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
        if placement.status != OFFICIAL:
            raise DRFValidationError(
                {
                    "status": [
                        "A company change request can only be submitted for an official "
                        f"placement (current status: {placement.status})."
                    ]
                }
            )
        position_id = getattr(requested_position, "pk", requested_position)
        target_position = (
            Position.objects.select_related("company").filter(pk=position_id).first()
        )
        old_position = placement.application.position
        student = placement.application.student
        _validate_change_target(
            target_position=target_position,
            old_position=old_position,
            student=student,
        )
        if PlacementChangeRequest.objects.filter(
            placement=placement,
            status__in=CHANGE_REQUEST_OPEN_STATUSES,
        ).exists():
            raise DRFValidationError(
                {
                    "placement": [
                        "This placement already has an open company change request."
                    ]
                }
            )
        metadata = validate_and_read_upload(uploaded_file)
        try:
            with transaction.atomic():
                change_request = PlacementChangeRequest.objects.create(
                    placement=placement,
                    requested_position=target_position,
                    reason=cleaned_reason,
                    status=PlacementChangeRequest.Status.PENDING,
                    coordinator_decision=PlacementChangeRequest.Decision.PENDING,
                    uil_decision=PlacementChangeRequest.Decision.PENDING,
                )
        except IntegrityError as exc:
            raise DRFValidationError(
                {
                    "placement": [
                        "This placement already has an open company change request."
                    ]
                }
            ) from exc
        document = create_document(
            document_type=Document.DocumentType.APPEAL_DOCUMENT,
            data=metadata["data"],
            filename=metadata["original_filename"],
            content_type=metadata["content_type"],
            uploaded_by=actor,
            change_request=change_request,
        )
        target_position = change_request.requested_position
        target_company = target_position.company
        old_company = old_position.company
        record_audit(
            actor=actor,
            action="placement.change_requested",
            entity_type="placements.PlacementChangeRequest",
            entity_id=change_request.pk,
            summary=(
                f"Student {student.student_number} requested a company change for "
                f"placement #{placement.pk} from {old_company.name} to "
                f"{target_company.name}."
            ),
            metadata={
                **_change_request_metadata(change_request),
                "status_from": None,
                "status_to": PlacementChangeRequest.Status.PENDING,
                "document_id": document.pk,
                "original_filename": document.original_filename,
                "content_type": document.content_type,
                "size_bytes": document.size_bytes,
                "sha256": document.sha256,
            },
            request=request,
        )
        recipients = _active_department_coordinators(student.program.department_id)
        message = (
            f"{student.user.full_name} ({student.student_number}) submitted a company "
            f"change request for placement #{placement.pk} from {old_company.name} "
            f"({old_position.title}) to {target_company.name} ({target_position.title}). "
            f"Reason: {cleaned_reason}"
        )
        for recipient in recipients:
            notify(
                recipient=recipient,
                category=Notification.Category.PLACEMENT,
                title="Placement change request submitted",
                message=message,
            )
    return change_request


def decide_change_request_coordinator(
    actor,
    change_request_id,
    *,
    decision,
    note="",
    request=None,
) -> PlacementChangeRequest:
    """Department Coordinator approves or rejects a pending change request (A-45)."""
    coordinator = _require_coordinator(actor)
    normalized_decision = _normalize_decision(decision)
    cleaned_note = _clean_decision_note(note, decision=normalized_decision)

    with transaction.atomic():
        change_request = get_object_or_404(
            PlacementChangeRequest.objects.select_for_update(of=("self",)).select_related(
                "placement__application__student__user",
                "placement__application__student__program__department",
                "placement__application__position__company",
                "requested_position__company",
            ),
            pk=change_request_id,
            placement__application__student__program__department_id=(
                coordinator.department_id
            ),
        )
        if change_request.status != PlacementChangeRequest.Status.PENDING:
            raise DRFValidationError(
                {
                    "status": [
                        "Only a PENDING change request can receive a coordinator "
                        f"decision (current status: {change_request.status})."
                    ]
                }
            )
        now = timezone.now()
        previous_status = change_request.status
        change_request.coordinator_decision = normalized_decision
        change_request.coordinator_decided_by = actor
        change_request.coordinator_decided_at = now
        change_request.coordinator_note = cleaned_note
        if normalized_decision == PlacementChangeRequest.Decision.APPROVED:
            change_request.status = PlacementChangeRequest.Status.AWAITING_UIL
            action = "placement.change_request_coordinator_approved"
        else:
            change_request.status = PlacementChangeRequest.Status.REJECTED
            action = "placement.change_request_coordinator_rejected"
        change_request.save(
            update_fields=[
                "status",
                "coordinator_decision",
                "coordinator_decided_by",
                "coordinator_decided_at",
                "coordinator_note",
                "updated_at",
            ]
        )
        placement = change_request.placement
        student = placement.application.student
        target_position = change_request.requested_position
        target_company = target_position.company
        old_company = placement.application.position.company
        record_audit(
            actor=actor,
            action=action,
            entity_type="placements.PlacementChangeRequest",
            entity_id=change_request.pk,
            summary=(
                f"Coordinator {normalized_decision.lower()} change request "
                f"#{change_request.pk} for placement #{placement.pk} "
                f"({student.student_number})."
            ),
            metadata={
                **_change_request_metadata(change_request),
                "decision": normalized_decision,
                "note": cleaned_note,
                "status_from": previous_status,
                "status_to": change_request.status,
                "decided_by_user_id": actor.pk,
                "decided_at": now.isoformat(),
            },
            request=request,
        )

        if normalized_decision == PlacementChangeRequest.Decision.APPROVED:
            student_title = "Placement change request approved by department"
            student_message = (
                f"Your request to change from {old_company.name} to "
                f"{target_position.title} at {target_company.name} was approved by the "
                "department coordinator and is awaiting UIL approval. Your original "
                "placement remains in force until the UIL decision."
            )
            if cleaned_note:
                student_message = f"{student_message} Note: {cleaned_note}"
        else:
            student_title = "Placement change request rejected"
            student_message = (
                f"Your request to change from {old_company.name} to "
                f"{target_position.title} at {target_company.name} was rejected by the "
                f"department coordinator. Reason: {cleaned_note} Your original "
                "placement remains in force."
            )
        notify(
            recipient=student.user,
            category=Notification.Category.PLACEMENT,
            title=student_title,
            message=student_message,
        )
        if normalized_decision == PlacementChangeRequest.Decision.APPROVED:
            uil_message = (
                f"Change request #{change_request.pk} for "
                f"{student.user.full_name} ({student.student_number}) was approved by "
                f"the department coordinator and awaits UIL approval: {old_company.name} "
                f"to {target_position.title} at {target_company.name}."
            )
            for recipient in _active_uil_admins():
                notify(
                    recipient=recipient,
                    category=Notification.Category.PLACEMENT,
                    title="Placement change request awaiting UIL approval",
                    message=uil_message,
                )
    return change_request


def decide_change_request_uil(
    actor,
    change_request_id,
    *,
    decision,
    note="",
    request=None,
) -> PlacementChangeRequest:
    """UIL Admin rejects or approves an awaiting change request (A-45).

    Approval executes the company switch transactionally: closes old advisor
    assignments, cancels the old placement/application (preserving all history),
    creates a new PLACED application and OFFICIAL placement for the target position,
    and carries over the same advisor only when still eligible.
    """
    _require_uil_admin(actor)
    normalized_decision = _normalize_decision(decision)
    cleaned_note = _clean_decision_note(note, decision=normalized_decision)

    with transaction.atomic():
        preview = get_object_or_404(
            PlacementChangeRequest.objects.only("id", "placement_id"),
            pk=change_request_id,
        )
        # Lock order per ERD §7: placement, then change request (then application,
        # target position during approval).
        placement = get_object_or_404(
            Placement.objects.select_for_update(of=("self",)).select_related(
                "application__student__user",
                "application__student__program__department",
                "application__position__company",
            ),
            pk=preview.placement_id,
        )
        change_request = get_object_or_404(
            PlacementChangeRequest.objects.select_for_update(of=("self",)).select_related(
                "requested_position__company",
                "coordinator_decided_by",
                "uil_decided_by",
            ),
            pk=change_request_id,
        )
        change_request.placement = placement
        if change_request.status != PlacementChangeRequest.Status.AWAITING_UIL:
            raise DRFValidationError(
                {
                    "status": [
                        "Only an AWAITING_UIL change request can receive a UIL decision "
                        f"(current status: {change_request.status})."
                    ]
                }
            )
        student = placement.application.student
        old_application = placement.application
        old_position = old_application.position
        old_company = old_position.company
        now = timezone.now()

        if normalized_decision == PlacementChangeRequest.Decision.REJECTED:
            previous_status = change_request.status
            change_request.status = PlacementChangeRequest.Status.REJECTED
            change_request.uil_decision = PlacementChangeRequest.Decision.REJECTED
            change_request.uil_decided_by = actor
            change_request.uil_decided_at = now
            change_request.uil_note = cleaned_note
            change_request.save(
                update_fields=[
                    "status",
                    "uil_decision",
                    "uil_decided_by",
                    "uil_decided_at",
                    "uil_note",
                    "updated_at",
                ]
            )
            target_position = change_request.requested_position
            target_company = target_position.company
            record_audit(
                actor=actor,
                action="placement.change_request_uil_rejected",
                entity_type="placements.PlacementChangeRequest",
                entity_id=change_request.pk,
                summary=(
                    f"UIL rejected change request #{change_request.pk} for placement "
                    f"#{placement.pk} ({student.student_number})."
                ),
                metadata={
                    **_change_request_metadata(change_request),
                    "decision": PlacementChangeRequest.Decision.REJECTED,
                    "note": cleaned_note,
                    "status_from": previous_status,
                    "status_to": change_request.status,
                    "decided_by_user_id": actor.pk,
                    "decided_at": now.isoformat(),
                },
                request=request,
            )
            notify(
                recipient=student.user,
                category=Notification.Category.PLACEMENT,
                title="Placement change request rejected",
                message=(
                    f"Your request to change from {old_company.name} to "
                    f"{target_position.title} at {target_company.name} was rejected by "
                    f"the UIL office. Reason: {cleaned_note} Your original placement "
                    "remains in force."
                ),
            )
            coordinator_message = (
                f"UIL rejected change request #{change_request.pk} for "
                f"{student.user.full_name} ({student.student_number}); the original "
                f"placement at {old_company.name} remains in force. Reason: {cleaned_note}"
            )
            for recipient in _active_department_coordinators(
                student.program.department_id
            ):
                notify(
                    recipient=recipient,
                    category=Notification.Category.PLACEMENT,
                    title="Placement change request rejected by UIL",
                    message=coordinator_message,
                )
            return change_request

        if placement.status != OFFICIAL:
            raise DRFValidationError(
                {
                    "status": [
                        "The placement must still be official to approve a company "
                        f"change (current status: {placement.status})."
                    ]
                }
            )
        locked_application = (
            Application.objects.select_for_update(of=("self",))
            .select_related(
                "student__user",
                "student__program__department",
                "position__company",
            )
            .get(pk=placement.application_id)
        )
        if locked_application.status != Application.Status.PLACED:
            raise DRFValidationError(
                {
                    "status": [
                        "The placement's application must still be PLACED to approve a "
                        f"company change (current status: {locked_application.status})."
                    ]
                }
            )
        placement.application = locked_application
        old_application = locked_application
        target_position = (
            Position.objects.select_for_update(of=("self",))
            .select_related("company")
            .filter(pk=change_request.requested_position_id)
            .first()
        )
        _validate_change_target(
            target_position=target_position,
            old_position=old_position,
            student=student,
        )

        target_company = target_position.company
        active_assignments = list(
            AdvisorAssignment.objects.select_for_update(of=("self",))
            .select_related("advisor__user", "advisor__department")
            .filter(placement=placement, is_active=True)
        )
        carried_advisor = None
        for assignment in active_assignments:
            if (
                assignment.advisor.user.is_active
                and assignment.advisor.department_id == student.program.department_id
            ):
                carried_advisor = assignment.advisor
                break
        ended_assignment_ids = []
        for assignment in active_assignments:
            assignment.is_active = False
            assignment.ended_at = now
            assignment.save(update_fields=["is_active", "ended_at"])
            ended_assignment_ids.append(assignment.pk)

        previous_status = change_request.status
        change_request.status = PlacementChangeRequest.Status.APPROVED
        change_request.uil_decision = PlacementChangeRequest.Decision.APPROVED
        change_request.uil_decided_by = actor
        change_request.uil_decided_at = now
        change_request.uil_note = cleaned_note
        change_request.save(
            update_fields=[
                "status",
                "uil_decision",
                "uil_decided_by",
                "uil_decided_at",
                "uil_note",
                "updated_at",
            ]
        )

        old_reserved_before = reserved_slots_for(old_position)
        cancellation_reason = (
            f"Company change request #{change_request.pk} approved by UIL."
        )
        placement.status = CANCELLED
        placement.cancelled_at = now
        placement.cancellation_reason = cancellation_reason
        placement.save(
            update_fields=[
                "status",
                "cancelled_at",
                "cancellation_reason",
                "updated_at",
            ]
        )
        old_application.status = Application.Status.CANCELLED
        old_application.reviewed_by = actor
        old_application.reviewed_at = now
        old_application.decision_note = (
            f"Replaced via approved company change request #{change_request.pk}: "
            f"new placement for {target_position.title} at {target_company.name}."
        )
        old_application.save(
            update_fields=[
                "status",
                "reviewed_by",
                "reviewed_at",
                "decision_note",
                "updated_at",
            ]
        )
        old_reserved_after = reserved_slots_for(old_position)

        new_application = Application.objects.create(
            student=student,
            position=target_position,
            status=Application.Status.PLACED,
            applied_at=now,
            reviewed_by=actor,
            reviewed_at=now,
            decision_note=(
                f"Created from approved company change request #{change_request.pk} "
                f"replacing application #{old_application.pk}."
            ),
        )
        new_placement = Placement.objects.create(
            application=new_application,
            start_date=placement.start_date,
            end_date=placement.end_date,
            report_deadline=placement.report_deadline,
            status=OFFICIAL,
            absence_failure_triggered=False,
            verified_by=actor,
            verified_at=now,
        )
        carried_reason = (
            f"Carried over from placement #{placement.pk} after approved company "
            f"change request #{change_request.pk}."
        )
        new_assignment = None
        if carried_advisor is not None:
            new_assignment = AdvisorAssignment.objects.create(
                placement=new_placement,
                advisor=carried_advisor,
                assigned_by=actor,
                assigned_at=now,
                is_active=True,
                change_reason=carried_reason,
            )

        record_audit(
            actor=actor,
            action="placement.change_request_uil_approved",
            entity_type="placements.PlacementChangeRequest",
            entity_id=change_request.pk,
            summary=(
                f"UIL approved company change request #{change_request.pk} for "
                f"{student.student_number}: placement #{placement.pk} at "
                f"{old_company.name} replaced by placement #{new_placement.pk} at "
                f"{target_company.name}."
            ),
            metadata={
                **_change_request_metadata(change_request),
                "decision": PlacementChangeRequest.Decision.APPROVED,
                "note": cleaned_note,
                "status_from": previous_status,
                "status_to": change_request.status,
                "decided_by_user_id": actor.pk,
                "decided_at": now.isoformat(),
                "new_placement_id": new_placement.pk,
                "new_application_id": new_application.pk,
                "ended_advisor_assignment_ids": ended_assignment_ids,
                "carried_advisor_id": (
                    carried_advisor.pk if carried_advisor is not None else None
                ),
                "new_advisor_assignment_id": (
                    new_assignment.pk if new_assignment is not None else None
                ),
            },
            request=request,
        )
        record_audit(
            actor=actor,
            action="placement.cancelled",
            entity_type="placements.Placement",
            entity_id=placement.pk,
            summary=(
                f"Cancelled placement #{placement.pk} for application "
                f"#{old_application.pk} due to approved company change request "
                f"#{change_request.pk}."
            ),
            metadata={
                "placement_id": placement.pk,
                "application_id": old_application.pk,
                "student_id": student.pk,
                "student_number": student.student_number,
                "position_id": old_position.pk,
                "position_title": old_position.title,
                "company_id": old_company.pk,
                "company_name": old_company.name,
                "reason": cancellation_reason,
                "placement_from": OFFICIAL,
                "placement_to": CANCELLED,
                "application_from": Application.Status.PLACED,
                "application_to": Application.Status.CANCELLED,
                "reserved_slots_before": old_reserved_before,
                "reserved_slots_after": old_reserved_after,
                "slots": old_position.slots,
                "ended_advisor_assignment_ids": ended_assignment_ids,
                "change_request_id": change_request.pk,
                "replacement_placement_id": new_placement.pk,
            },
            request=request,
        )
        record_audit(
            actor=actor,
            action="placement.created",
            entity_type="placements.Placement",
            entity_id=new_placement.pk,
            summary=(
                f"Created official placement #{new_placement.pk} for application "
                f"#{new_application.pk} via approved company change request "
                f"#{change_request.pk}."
            ),
            metadata={
                "placement_id": new_placement.pk,
                "application_id": new_application.pk,
                "student_id": student.pk,
                "student_number": student.student_number,
                "position_id": target_position.pk,
                "position_title": target_position.title,
                "company_id": target_company.pk,
                "company_name": target_company.name,
                "start_date": new_placement.start_date.isoformat(),
                "end_date": new_placement.end_date.isoformat(),
                "report_deadline": (
                    new_placement.report_deadline.isoformat()
                    if new_placement.report_deadline is not None
                    else None
                ),
                "status": OFFICIAL,
                "verified_by_user_id": actor.pk,
                "verified_at": now.isoformat(),
                "change_request_id": change_request.pk,
                "source_placement_id": placement.pk,
                "source_application_id": old_application.pk,
            },
            request=request,
        )
        if new_assignment is not None:
            record_audit(
                actor=actor,
                action="placement.advisor_assigned",
                entity_type="placements.Placement",
                entity_id=new_placement.pk,
                summary=(
                    f"Carried over academic advisor {carried_advisor.user.full_name} to "
                    f"new placement #{new_placement.pk}."
                ),
                metadata={
                    "placement_id": new_placement.pk,
                    "assignment_id": new_assignment.pk,
                    "student_id": student.pk,
                    "student_number": student.student_number,
                    "advisor_id": carried_advisor.pk,
                    "advisor_user_id": carried_advisor.user_id,
                    "advisor_name": carried_advisor.user.full_name,
                    "previous_advisor_id": carried_advisor.pk,
                    "previous_assignment_id": None,
                    "reassigned": False,
                    "reason": carried_reason,
                    "change_request_id": change_request.pk,
                    "source_placement_id": placement.pk,
                },
                request=request,
            )

        advisor_sentence = (
            f"Your academic advisor {carried_advisor.user.full_name} remains assigned "
            "to the new placement."
            if carried_advisor is not None
            else "Your department coordinator will assign an academic advisor to the "
            "new placement."
        )
        notify(
            recipient=student.user,
            category=Notification.Category.PLACEMENT,
            title="Company change request approved",
            message=(
                f"Your company change request was approved by the UIL office. "
                f"Placement #{placement.pk} at {old_company.name} was cancelled and new "
                f"official placement #{new_placement.pk} for {target_position.title} at "
                f"{target_company.name} has been created with the same start/end dates "
                f"({new_placement.start_date} to {new_placement.end_date}). "
                f"{advisor_sentence} Your earlier records remain attached to placement "
                f"#{placement.pk}."
            ),
        )
        coordinator_message = (
            f"Company change request #{change_request.pk} for "
            f"{student.user.full_name} ({student.student_number}) was approved by the "
            f"UIL office: placement #{placement.pk} at {old_company.name} was cancelled "
            f"and placement #{new_placement.pk} for {target_position.title} at "
            f"{target_company.name} is now official."
        )
        if carried_advisor is not None:
            coordinator_message = (
                f"{coordinator_message} Advisor {carried_advisor.user.full_name} was "
                "carried over."
            )
        else:
            coordinator_message = (
                f"{coordinator_message} No eligible advisor was carried over; assign "
                "one to the new placement."
            )
        for recipient in _active_department_coordinators(
            student.program.department_id
        ):
            notify(
                recipient=recipient,
                category=Notification.Category.PLACEMENT,
                title="Company change completed",
                message=coordinator_message,
            )
        if carried_advisor is not None:
            notify(
                recipient=carried_advisor.user,
                category=Notification.Category.PLACEMENT,
                title="Internship advisee company changed",
                message=(
                    f"{student.user.full_name} ({student.student_number}) changed "
                    f"companies from {old_company.name} to {target_company.name}. You "
                    f"remain the academic advisor for the new placement "
                    f"#{new_placement.pk} for {target_position.title}."
                ),
            )
    return change_request


def withdraw_change_request(
    actor,
    change_request_id,
    *,
    request=None,
) -> PlacementChangeRequest:
    """Owning student withdraws a PENDING or AWAITING_UIL change request (A-45)."""
    _require_student(actor)
    with transaction.atomic():
        change_request = get_object_or_404(
            PlacementChangeRequest.objects.select_for_update(of=("self",)).select_related(
                "placement__application__student__user",
                "placement__application__student__program__department",
                "placement__application__position__company",
                "requested_position__company",
            ),
            pk=change_request_id,
            placement__application__student__user_id=actor.pk,
        )
        if change_request.status not in CHANGE_REQUEST_OPEN_STATUSES:
            raise DRFValidationError(
                {
                    "status": [
                        "Only a PENDING or AWAITING_UIL change request can be withdrawn "
                        f"(current status: {change_request.status})."
                    ]
                }
            )
        previous_status = change_request.status
        now = timezone.now()
        change_request.status = PlacementChangeRequest.Status.WITHDRAWN
        change_request.save(update_fields=["status", "updated_at"])
        placement = change_request.placement
        student = placement.application.student
        target_position = change_request.requested_position
        target_company = target_position.company
        record_audit(
            actor=actor,
            action="placement.change_request_withdrawn",
            entity_type="placements.PlacementChangeRequest",
            entity_id=change_request.pk,
            summary=(
                f"Student withdrew change request #{change_request.pk} for placement "
                f"#{placement.pk} ({student.student_number})."
            ),
            metadata={
                **_change_request_metadata(change_request),
                "status_from": previous_status,
                "status_to": PlacementChangeRequest.Status.WITHDRAWN,
                "withdrawn_at": now.isoformat(),
                "withdrawn_by_user_id": actor.pk,
            },
            request=request,
        )
        coordinator_message = (
            f"{student.user.full_name} ({student.student_number}) withdrew company "
            f"change request #{change_request.pk} for placement #{placement.pk} "
            f"(requested {target_position.title} at {target_company.name})."
        )
        for recipient in _active_department_coordinators(
            student.program.department_id
        ):
            notify(
                recipient=recipient,
                category=Notification.Category.PLACEMENT,
                title="Placement change request withdrawn",
                message=coordinator_message,
            )
        if previous_status == PlacementChangeRequest.Status.AWAITING_UIL:
            for recipient in _active_uil_admins():
                notify(
                    recipient=recipient,
                    category=Notification.Category.PLACEMENT,
                    title="Placement change request withdrawn",
                    message=coordinator_message,
                )
    return change_request
