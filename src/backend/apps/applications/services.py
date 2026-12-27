"""Application workflow services (FR-07, FR-08, FR-09, FR-10, C-05, A-24..A-32)."""

from django.conf import settings
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied
from rest_framework.exceptions import ValidationError as DRFValidationError

from apps.accounts.models import Student, User
from apps.accounts.selectors import get_profile
from apps.audit.services import record_audit
from apps.documents.models import Document
from apps.documents.pdf import build_request_letter_pdf
from apps.documents.selectors import current_document_for
from apps.documents.services import create_document, supersede_documents
from apps.documents.validators import validate_and_read_upload
from apps.notifications.models import Notification
from apps.notifications.services import notify
from apps.opportunities.models import Position
from apps.opportunities.selectors import positions_visible_to, reserved_slots_for
from apps.placements.models import Placement

from .models import Application

PENDING = Application.Status.PENDING
APPROVED = Application.Status.APPROVED
REJECTED = Application.Status.REJECTED
PLACED = Application.Status.PLACED
CANCELLED = Application.Status.CANCELLED


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------


def _require_student(actor) -> Student:
    if getattr(actor, "role", None) != User.Role.STUDENT:
        raise PermissionDenied("Only students can perform this action.")
    profile = get_profile(actor, "student_profile")
    if profile is None:
        raise PermissionDenied("Your student profile is not configured.")
    return profile


def _require_coordinator(actor):
    if getattr(actor, "role", None) != User.Role.COORDINATOR:
        raise PermissionDenied("Only the department coordinator can perform this action.")
    coordinator = get_profile(actor, "coordinator_profile")
    if coordinator is None:
        raise PermissionDenied("Your coordinator profile is not configured.")
    return coordinator


def _active_department_coordinators(department_id):
    return list(
        User.objects.filter(
            role=User.Role.COORDINATOR,
            is_active=True,
            coordinator_profile__department_id=department_id,
        )
    )


def _active_uil_admins():
    return list(User.objects.filter(role=User.Role.UIL_ADMIN, is_active=True))


def _lock_application_for_coordinator(coordinator, application_id):
    return get_object_or_404(
        Application.objects.select_for_update(of=("self",)).select_related(
            "student__user",
            "student__program__department",
            "position__company",
            "reviewed_by",
        ),
        pk=application_id,
        student__program__department_id=coordinator.department_id,
    )


def _require_note(note, field="note", message="A reason is required."):
    cleaned = (note or "").strip()
    if not cleaned:
        raise DRFValidationError({field: [message]})
    return cleaned


def generate_request_letter_document(*, application, actor, request=None):
    """Generate the request-letter PDF for an application and supersede older letters."""
    pdf_bytes = build_request_letter_pdf(application)
    filename = f"internship-request-letter-application-{application.pk}.pdf"
    document = create_document(
        document_type=Document.DocumentType.REQUEST_LETTER,
        data=pdf_bytes,
        filename=filename,
        content_type="application/pdf",
        uploaded_by=actor,
        application=application,
        is_generated=True,
    )
    superseded_ids = supersede_documents(
        application=application,
        document_type=Document.DocumentType.REQUEST_LETTER,
        new_document=document,
    )
    record_audit(
        actor=actor,
        action="document.generated",
        entity_type="documents.Document",
        entity_id=document.pk,
        summary=f"Generated internship request letter for application #{application.pk}.",
        metadata={
            "document_id": document.pk,
            "application_id": application.pk,
            "document_type": Document.DocumentType.REQUEST_LETTER,
            "original_filename": document.original_filename,
            "size_bytes": document.size_bytes,
            "sha256": document.sha256,
            "superseded_document_ids": superseded_ids,
            "regenerated": bool(superseded_ids),
        },
        request=request,
    )
    return document, superseded_ids


def auto_cancel_pending_applications(*, application, actor, placement, now, request=None):
    """Cancel the student's remaining PENDING applications after a placement is confirmed."""
    pending = list(
        Application.objects.filter(
            student_id=application.student_id,
            status=PENDING,
        ).exclude(pk=application.pk)
    )
    reason = (
        f"Automatically cancelled because the student's placement for application "
        f"#{application.pk} was confirmed."
    )
    cancelled_ids = []
    for other in pending:
        other.status = CANCELLED
        other.decision_note = reason
        other.reviewed_at = now
        other.save(update_fields=["status", "decision_note", "reviewed_at", "updated_at"])
        record_audit(
            actor=actor,
            action="application.cancelled",
            entity_type="applications.Application",
            entity_id=other.pk,
            summary=(
                f"Auto-cancelled application #{other.pk} after placement confirmation "
                f"for application #{application.pk}."
            ),
            metadata={
                "from": PENDING,
                "to": CANCELLED,
                "reason": reason,
                "auto_cancelled": True,
                "triggered_by_application_id": application.pk,
                "placement_id": placement.pk,
            },
            request=request,
        )
        cancelled_ids.append(other.pk)
    return cancelled_ids


# ---------------------------------------------------------------------------
# Student actions
# ---------------------------------------------------------------------------


def submit_application(actor, position_id, request=None) -> Application:
    student_profile = _require_student(actor)
    with transaction.atomic():
        position = get_object_or_404(
            positions_visible_to(actor).select_for_update(of=("self",)),
            pk=position_id,
        )
        if position.status != Position.Status.ACTIVE or not position.company.is_active:
            raise DRFValidationError(
                {"position": ["This position is not open for applications."]}
            )
        student = (
            Student.objects.select_for_update(of=("self",))
            .select_related("user", "program__department")
            .get(pk=student_profile.pk)
        )
        if not student.user.is_active:
            raise DRFValidationError(
                {"detail": ["Inactive student accounts cannot submit applications."]}
            )
        if student.eligibility_status == Student.EligibilityStatus.INELIGIBLE:
            raise DRFValidationError(
                {
                    "eligibility": [
                        "Your internship eligibility is marked INELIGIBLE. "
                        "Contact your department coordinator."
                    ]
                }
            )
        today = timezone.localdate()
        if position.application_deadline and today > position.application_deadline:
            raise DRFValidationError(
                {"position": ["The application deadline for this position has passed."]}
            )
        reserved = reserved_slots_for(position)
        if reserved >= position.slots:
            raise DRFValidationError(
                {"position": ["No internship slots are currently available for this position."]}
            )
        if Application.objects.filter(student=student, status__in=[APPROVED, PLACED]).exists():
            raise DRFValidationError(
                {
                    "position": [
                        "You already have an approved or placed application and cannot "
                        "apply to another position."
                    ]
                }
            )
        if Application.objects.filter(
            student=student,
            position=position,
            status__in=[PENDING, APPROVED],
        ).exists():
            raise DRFValidationError(
                {"position": ["You already have an active application for this position."]}
            )

        application = Application.objects.create(
            student=student,
            position=position,
            status=PENDING,
            applied_at=timezone.now(),
        )
        record_audit(
            actor=actor,
            action="application.submitted",
            entity_type="applications.Application",
            entity_id=application.pk,
            summary=(
                f"Student {student.student_number} applied for {position.title} at "
                f"{position.company.name}."
            ),
            metadata={
                "application_id": application.pk,
                "student_id": student.pk,
                "student_number": student.student_number,
                "position_id": position.pk,
                "position_title": position.title,
                "company_id": position.company_id,
                "company_name": position.company.name,
                "status": PENDING,
            },
            request=request,
        )
        notify(
            recipient=student.user,
            category=Notification.Category.APPLICATION,
            title="Application submitted",
            message=(
                f"Your application for {position.title} at {position.company.name} has "
                "been submitted and is pending coordinator review."
            ),
        )
        for coordinator in _active_department_coordinators(student.program.department_id):
            notify(
                recipient=coordinator,
                category=Notification.Category.APPLICATION,
                title="New internship application",
                message=(
                    f"{student.user.full_name} ({student.student_number}) applied for "
                    f"{position.title} at {position.company.name}."
                ),
            )
    return application


def withdraw_application(actor, application_id, request=None) -> Application:
    _require_student(actor)
    with transaction.atomic():
        application = get_object_or_404(
            Application.objects.select_for_update(of=("self",)).select_related(
                "student__user", "position__company", "reviewed_by"
            ),
            pk=application_id,
            student__user_id=actor.pk,
        )
        if application.status != PENDING:
            raise DRFValidationError(
                {"status": ["Only pending applications can be withdrawn."]}
            )
        application.status = CANCELLED
        application.decision_note = "Withdrawn by student."
        application.save(update_fields=["status", "decision_note", "updated_at"])
        record_audit(
            actor=actor,
            action="application.withdrawn",
            entity_type="applications.Application",
            entity_id=application.pk,
            summary=f"Student withdrew application #{application.pk}.",
            metadata={
                "application_id": application.pk,
                "position_id": application.position_id,
                "from": PENDING,
                "to": CANCELLED,
                "note": application.decision_note,
            },
            request=request,
        )
    return application


def upload_acceptance_letter(actor, application_id, uploaded_file, request=None) -> Document:
    _require_student(actor)
    with transaction.atomic():
        application = get_object_or_404(
            Application.objects.select_for_update(of=("self",)).select_related(
                "student__user", "student__program__department", "position__company"
            ),
            pk=application_id,
            student__user_id=actor.pk,
        )
        if application.status != APPROVED:
            raise DRFValidationError(
                {
                    "status": [
                        "Acceptance letters can only be uploaded for approved applications."
                    ]
                }
            )
        if Placement.objects.filter(application_id=application.pk).exists():
            raise DRFValidationError(
                {
                    "status": [
                        "The acceptance letter for this application has already been verified."
                    ]
                }
            )
        metadata = validate_and_read_upload(uploaded_file)
        document = create_document(
            document_type=Document.DocumentType.ACCEPTANCE_LETTER,
            data=metadata["data"],
            filename=metadata["original_filename"],
            content_type=metadata["content_type"],
            uploaded_by=actor,
            application=application,
        )
        superseded_ids = supersede_documents(
            application=application,
            document_type=Document.DocumentType.ACCEPTANCE_LETTER,
            new_document=document,
        )
        record_audit(
            actor=actor,
            action="document.uploaded",
            entity_type="documents.Document",
            entity_id=document.pk,
            summary=(
                f"Student uploaded acceptance letter {document.original_filename} for "
                f"application #{application.pk}."
            ),
            metadata={
                "document_id": document.pk,
                "application_id": application.pk,
                "document_type": Document.DocumentType.ACCEPTANCE_LETTER,
                "original_filename": document.original_filename,
                "content_type": document.content_type,
                "size_bytes": document.size_bytes,
                "sha256": document.sha256,
                "superseded_document_ids": superseded_ids,
            },
            request=request,
        )
        for coordinator in _active_department_coordinators(
            application.student.program.department_id
        ):
            notify(
                recipient=coordinator,
                category=Notification.Category.APPLICATION,
                title="Acceptance letter uploaded",
                message=(
                    f"{application.student.user.full_name} "
                    f"({application.student.student_number}) uploaded an acceptance letter "
                    f"for {application.position.title} at "
                    f"{application.position.company.name}. Review and verify the placement."
                ),
            )
    return document


# ---------------------------------------------------------------------------
# Coordinator actions
# ---------------------------------------------------------------------------


def approve_application(actor, application_id, *, note="", request=None) -> Application:
    coordinator = _require_coordinator(actor)
    with transaction.atomic():
        application = _lock_application_for_coordinator(coordinator, application_id)
        if application.status != PENDING:
            raise DRFValidationError(
                {
                    "status": [
                        "Only pending applications can be approved "
                        f"(current status: {application.status})."
                    ]
                }
            )
        position = (
            Position.objects.select_for_update(of=("self",))
            .select_related("company")
            .get(pk=application.position_id)
        )
        student = (
            Student.objects.select_for_update(of=("self",))
            .select_related("user", "program__department")
            .get(pk=application.student_id)
        )
        application.position = position
        application.student = student

        if not student.user.is_active:
            raise DRFValidationError(
                {"student": ["Inactive student accounts cannot be approved."]}
            )
        if student.eligibility_status != Student.EligibilityStatus.ELIGIBLE:
            raise DRFValidationError(
                {
                    "student": [
                        "Student eligibility must be verified as ELIGIBLE before the "
                        "application can be approved."
                    ]
                }
            )
        if position.status != Position.Status.ACTIVE:
            raise DRFValidationError(
                {"position": ["The position is no longer active."]}
            )
        if not position.company.is_active:
            raise DRFValidationError(
                {"position": ["The company for this position is inactive."]}
            )
        if (
            Application.objects.filter(student_id=student.pk, status__in=[APPROVED, PLACED])
            .exclude(pk=application.pk)
            .exists()
        ):
            raise DRFValidationError(
                {"student": ["Student already has an approved or placed application."]}
            )
        reserved = reserved_slots_for(position)
        if reserved >= position.slots:
            raise DRFValidationError(
                {"position": ["No internship slots are available for this position."]}
            )

        cleaned_note = (note or "").strip()
        application.status = APPROVED
        application.reviewed_by = actor
        application.reviewed_at = timezone.now()
        application.decision_note = cleaned_note
        application.save(
            update_fields=["status", "reviewed_by", "reviewed_at", "decision_note", "updated_at"]
        )

        document, superseded_ids = generate_request_letter_document(
            application=application, actor=actor, request=request
        )
        record_audit(
            actor=actor,
            action="application.approved",
            entity_type="applications.Application",
            entity_id=application.pk,
            summary=(
                f"Approved application #{application.pk} for {student.student_number}: "
                f"{position.title} at {position.company.name}."
            ),
            metadata={
                "application_id": application.pk,
                "student_id": student.pk,
                "student_number": student.student_number,
                "position_id": position.pk,
                "position_title": position.title,
                "company_id": position.company_id,
                "company_name": position.company.name,
                "from": PENDING,
                "to": APPROVED,
                "note": cleaned_note,
                "reserved_slots": reserved + 1,
                "slots": position.slots,
                "request_letter_document_id": document.pk,
                "superseded_request_letter_ids": superseded_ids,
            },
            request=request,
        )
        message = (
            f"Your application for {position.title} at {position.company.name} was approved. "
            "Download the internship request letter and upload the company acceptance letter "
            "to continue."
        )
        if cleaned_note:
            message = f"{message} Coordinator note: {cleaned_note}"
        notify(
            recipient=student.user,
            category=Notification.Category.APPLICATION,
            title="Application approved",
            message=message,
        )
    return application


def reject_application(actor, application_id, *, note, request=None) -> Application:
    coordinator = _require_coordinator(actor)
    reason = _require_note(note, message="A reason is required to reject an application.")
    with transaction.atomic():
        application = _lock_application_for_coordinator(coordinator, application_id)
        if application.status != PENDING:
            raise DRFValidationError(
                {
                    "status": [
                        "Only pending applications can be rejected "
                        f"(current status: {application.status})."
                    ]
                }
            )
        application.status = REJECTED
        application.reviewed_by = actor
        application.reviewed_at = timezone.now()
        application.decision_note = reason
        application.save(
            update_fields=["status", "reviewed_by", "reviewed_at", "decision_note", "updated_at"]
        )
        record_audit(
            actor=actor,
            action="application.rejected",
            entity_type="applications.Application",
            entity_id=application.pk,
            summary=f"Rejected application #{application.pk}: {reason}",
            metadata={
                "application_id": application.pk,
                "student_id": application.student_id,
                "student_number": application.student.student_number,
                "position_id": application.position_id,
                "position_title": application.position.title,
                "company_id": application.position.company_id,
                "company_name": application.position.company.name,
                "from": PENDING,
                "to": REJECTED,
                "note": reason,
            },
            request=request,
        )
        notify(
            recipient=application.student.user,
            category=Notification.Category.APPLICATION,
            title="Application rejected",
            message=(
                f"Your application for {application.position.title} at "
                f"{application.position.company.name} was rejected. Reason: {reason}"
            ),
        )
    return application


def cancel_approved_application(actor, application_id, *, note, request=None) -> Application:
    coordinator = _require_coordinator(actor)
    reason = _require_note(
        note,
        message="A reason is required to cancel an approved application.",
    )
    with transaction.atomic():
        application = _lock_application_for_coordinator(coordinator, application_id)
        if application.status != APPROVED:
            raise DRFValidationError(
                {
                    "status": [
                        "Only approved applications can be cancelled by the coordinator "
                        f"(current status: {application.status})."
                    ]
                }
            )
        if Placement.objects.filter(application_id=application.pk).exists():
            raise DRFValidationError(
                {
                    "detail": [
                        "A placement record already exists for this application; "
                        "cancel the placement instead."
                    ]
                }
            )
        position = application.position
        reserved = reserved_slots_for(position)
        application.status = CANCELLED
        application.reviewed_by = actor
        application.reviewed_at = timezone.now()
        application.decision_note = reason
        application.save(
            update_fields=["status", "reviewed_by", "reviewed_at", "decision_note", "updated_at"]
        )
        record_audit(
            actor=actor,
            action="application.cancelled",
            entity_type="applications.Application",
            entity_id=application.pk,
            summary=(
                f"Cancelled approved application #{application.pk} and released its "
                f"reserved slot: {reason}"
            ),
            metadata={
                "application_id": application.pk,
                "student_id": application.student_id,
                "position_id": application.position_id,
                "from": APPROVED,
                "to": CANCELLED,
                "note": reason,
                "auto_cancelled": False,
                "released_reserved_slots": max(reserved - 1, 0),
                "slots": position.slots,
            },
            request=request,
        )
        notify(
            recipient=application.student.user,
            category=Notification.Category.APPLICATION,
            title="Application cancelled",
            message=(
                f"Your approved application for {position.title} at "
                f"{position.company.name} was cancelled. Reason: {reason}"
            ),
        )
    return application


def regenerate_request_letter(actor, application_id, request=None) -> Document:
    coordinator = _require_coordinator(actor)
    with transaction.atomic():
        application = _lock_application_for_coordinator(coordinator, application_id)
        if application.status not in (APPROVED, PLACED):
            raise DRFValidationError(
                {
                    "status": [
                        "A request letter can only be generated for an approved or "
                        "placed application."
                    ]
                }
            )
        document, _ = generate_request_letter_document(
            application=application, actor=actor, request=request
        )
    return document


def verify_acceptance(actor, application_id, *, start_date, end_date, request=None) -> Placement:
    coordinator = _require_coordinator(actor)
    if start_date is None or end_date is None:
        raise DRFValidationError({"end_date": ["Both start_date and end_date are required."]})
    if end_date <= start_date:
        raise DRFValidationError({"end_date": ["End date must be after start date."]})

    with transaction.atomic():
        application = _lock_application_for_coordinator(coordinator, application_id)
        if application.status != APPROVED:
            raise DRFValidationError(
                {
                    "status": [
                        "Only approved applications can be verified for placement "
                        f"(current status: {application.status})."
                    ]
                }
            )
        if Placement.objects.filter(application_id=application.pk).exists():
            raise DRFValidationError(
                {"detail": ["A placement has already been created for this application."]}
            )
        # Lock the position row as required by ERD §7 for acceptance verification.
        Position.objects.select_for_update(of=("self",)).get(pk=application.position_id)
        letter = current_document_for(
            application=application,
            document_type=Document.DocumentType.ACCEPTANCE_LETTER,
        )
        if letter is None:
            raise DRFValidationError(
                {
                    "acceptance_letter": [
                        "Upload a company acceptance letter before verifying the placement."
                    ]
                }
            )

        now = timezone.now()
        position = application.position
        company = position.company
        student = application.student
        base_metadata = {
            "application_id": application.pk,
            "student_id": student.pk,
            "student_number": student.student_number,
            "position_id": position.pk,
            "position_title": position.title,
            "company_id": company.pk,
            "company_name": company.name,
            "start_date": start_date.isoformat(),
            "end_date": end_date.isoformat(),
            "acceptance_letter_document_id": letter.pk,
        }

        if settings.REQUIRE_UIL_PLACEMENT_ENDORSEMENT:
            placement = Placement.objects.create(
                application=application,
                start_date=start_date,
                end_date=end_date,
                status=Placement.Status.PENDING_ENDORSEMENT,
                verified_by=actor,
                verified_at=now,
            )
            record_audit(
                actor=actor,
                action="placement.created",
                entity_type="placements.Placement",
                entity_id=placement.pk,
                summary=(
                    f"Verified acceptance letter for application #{application.pk}; "
                    f"placement #{placement.pk} awaits UIL endorsement."
                ),
                metadata={
                    **base_metadata,
                    "placement_id": placement.pk,
                    "status": Placement.Status.PENDING_ENDORSEMENT,
                    "endorsement_required": True,
                },
                request=request,
            )
            notify(
                recipient=student.user,
                category=Notification.Category.PLACEMENT,
                title="Acceptance letter verified",
                message=(
                    f"Your acceptance letter for {position.title} at {company.name} was "
                    "verified. The placement is awaiting UIL endorsement before it becomes "
                    "official."
                ),
            )
            for admin_user in _active_uil_admins():
                notify(
                    recipient=admin_user,
                    category=Notification.Category.PLACEMENT,
                    title="Placement awaiting UIL endorsement",
                    message=(
                        f"Placement for {student.user.full_name} ({student.student_number}) "
                        f"— {position.title} at {company.name} — was verified by "
                        f"{actor.full_name} and awaits UIL endorsement."
                    ),
                )
            return placement

        placement = Placement.objects.create(
            application=application,
            start_date=start_date,
            end_date=end_date,
            status=Placement.Status.OFFICIAL,
            verified_by=actor,
            verified_at=now,
        )
        application.status = PLACED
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
            action="placement.created",
            entity_type="placements.Placement",
            entity_id=placement.pk,
            summary=(
                f"Verified acceptance letter and confirmed official placement #{placement.pk} "
                f"for application #{application.pk}."
            ),
            metadata={
                **base_metadata,
                "placement_id": placement.pk,
                "status": Placement.Status.OFFICIAL,
                "application_from": APPROVED,
                "application_to": PLACED,
                "endorsement_required": False,
                "auto_cancelled_application_ids": cancelled_ids,
            },
            request=request,
        )
        message = (
            f"Your placement for {position.title} at {company.name} from {start_date} to "
            f"{end_date} is now official."
        )
        if cancelled_ids:
            message = f"{message} Your other pending applications were automatically cancelled."
        notify(
            recipient=student.user,
            category=Notification.Category.PLACEMENT,
            title="Placement confirmed",
            message=message,
        )
    return placement
