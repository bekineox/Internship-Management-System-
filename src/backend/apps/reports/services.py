"""Final report workflow services: deadline, upload, lateness, acknowledgement
(FR-17, C-08, A-06, A-39, A-40)."""

from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied
from rest_framework.exceptions import ValidationError as DRFValidationError

from apps.accounts.models import User
from apps.accounts.selectors import get_profile
from apps.audit.services import record_audit
from apps.documents.models import Document
from apps.documents.services import create_document, supersede_documents
from apps.documents.validators import validate_and_read_upload
from apps.notifications.models import Notification
from apps.notifications.services import notify
from apps.placements.models import AdvisorAssignment, Placement

from .models import FinalReport


def _require_student(actor):
    if getattr(actor, "role", None) != User.Role.STUDENT:
        raise PermissionDenied("Only the owning student can submit a final report.")
    student = get_profile(actor, "student_profile")
    if student is None:
        raise PermissionDenied("Your student profile is not configured.")
    return student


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


# ---------------------------------------------------------------------------
# Report deadline (FR-17, A-06, A-40)
# ---------------------------------------------------------------------------


def set_report_deadline(actor, placement_id, *, report_deadline, request=None) -> Placement:
    coordinator = _require_coordinator(actor)
    if report_deadline is None:
        raise DRFValidationError({"report_deadline": ["This field is required."]})

    with transaction.atomic():
        placement = get_object_or_404(
            Placement.objects.select_for_update(of=("self",)).select_related(
                "application__student__user",
                "application__student__program__department",
                "application__position__company",
            ),
            pk=placement_id,
            application__student__program__department_id=coordinator.department_id,
        )
        if placement.status != Placement.Status.OFFICIAL:
            raise DRFValidationError(
                {
                    "status": [
                        "The report deadline can only be set for an official placement "
                        f"(current status: {placement.status})."
                    ]
                }
            )
        if report_deadline < placement.start_date:
            raise DRFValidationError(
                {
                    "report_deadline": [
                        "Report deadline cannot be before the placement start date."
                    ]
                }
            )
        previous_deadline = placement.report_deadline
        if previous_deadline == report_deadline:
            return placement
        if FinalReport.objects.filter(placement_id=placement.pk).exists():
            raise DRFValidationError(
                {
                    "report_deadline": [
                        "The report deadline cannot be changed after a final report has "
                        "been submitted."
                    ]
                }
            )

        placement.report_deadline = report_deadline
        placement.save(update_fields=["report_deadline", "updated_at"])

        student = placement.application.student
        company = placement.application.position.company
        record_audit(
            actor=actor,
            action="placement.report_deadline_set",
            entity_type="placements.Placement",
            entity_id=placement.pk,
            summary=(
                f"Set final report deadline for placement #{placement.pk} to "
                f"{report_deadline.isoformat()}."
            ),
            metadata={
                "placement_id": placement.pk,
                "student_id": student.pk,
                "student_number": student.student_number,
                "company_id": company.pk,
                "company_name": company.name,
                "previous_report_deadline": (
                    previous_deadline.isoformat() if previous_deadline else None
                ),
                "report_deadline": report_deadline.isoformat(),
            },
            request=request,
        )
        notify(
            recipient=student.user,
            category=Notification.Category.REPORT,
            title=(
                "Final report deadline updated"
                if previous_deadline is not None
                else "Final report deadline set"
            ),
            message=(
                f"The final report deadline for your internship placement at "
                f"{company.name} is {report_deadline.isoformat()}."
            ),
        )
    return placement


# ---------------------------------------------------------------------------
# Final report upload (FR-17, A-39)
# ---------------------------------------------------------------------------


def submit_final_report(actor, placement_id, uploaded_file, request=None) -> FinalReport:
    student = _require_student(actor)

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
        if placement.status != Placement.Status.OFFICIAL:
            raise DRFValidationError(
                {
                    "status": [
                        "Final reports can only be uploaded for an official placement "
                        f"(current status: {placement.status})."
                    ]
                }
            )
        if placement.report_deadline is None:
            raise DRFValidationError(
                {
                    "report_deadline": [
                        "The department coordinator has not set a report deadline yet."
                    ]
                }
            )

        metadata = validate_and_read_upload(uploaded_file)
        if metadata["extension"] != ".pdf":
            raise DRFValidationError(
                {"file": ["Final reports must be uploaded as a PDF file."]}
            )

        existing_report = (
            FinalReport.objects.select_for_update(of=("self",))
            .filter(placement_id=placement.pk)
            .first()
        )
        now = timezone.now()
        local_date = timezone.localtime(now).date()
        is_late = local_date > placement.report_deadline

        document = create_document(
            document_type=Document.DocumentType.FINAL_REPORT,
            data=metadata["data"],
            filename=metadata["original_filename"],
            content_type=metadata["content_type"],
            uploaded_by=actor,
            placement=placement,
            is_late=is_late,
        )
        superseded_ids = supersede_documents(
            placement=placement,
            document_type=Document.DocumentType.FINAL_REPORT,
            new_document=document,
        )

        previous_state = None
        if existing_report is None:
            report = FinalReport.objects.create(
                placement=placement,
                document=document,
                submitted_at=now,
                is_late=is_late,
            )
            resubmission = False
        else:
            previous_state = {
                "submitted_at": existing_report.submitted_at.isoformat(),
                "is_late": existing_report.is_late,
                "acknowledged": existing_report.late_acknowledged_at is not None,
            }
            report = existing_report
            report.document = document
            report.submitted_at = now
            report.is_late = is_late
            report.late_acknowledged_by = None
            report.late_acknowledged_at = None
            report.save(
                update_fields=[
                    "document",
                    "submitted_at",
                    "is_late",
                    "late_acknowledged_by",
                    "late_acknowledged_at",
                    "updated_at",
                ]
            )
            resubmission = True

        company = placement.application.position.company
        recipients = []
        advisor_user = _active_advisor_user(placement)
        if advisor_user is not None:
            recipients.append(advisor_user)
        recipients.extend(
            _active_department_coordinators(student.program.department_id)
        )

        title = (
            "Late final report submitted" if is_late else "Final report submitted"
        )
        if is_late:
            status_sentence = (
                "The submission is late and requires coordinator acknowledgement before "
                "grade finalization."
            )
        else:
            status_sentence = "The submission is on time."
        message = (
            f"{student.user.full_name} ({student.student_number}) submitted the final "
            f"report for placement #{placement.pk} at {company.name} on "
            f"{local_date.isoformat()} (deadline {placement.report_deadline.isoformat()}). "
            f"{status_sentence}"
        )
        for recipient in recipients:
            notify(
                recipient=recipient,
                category=Notification.Category.REPORT,
                title=title,
                message=message,
            )

        audit_metadata = {
            "report_id": report.pk,
            "placement_id": placement.pk,
            "student_id": student.pk,
            "student_number": student.student_number,
            "company_id": company.pk,
            "company_name": company.name,
            "document_id": document.pk,
            "original_filename": document.original_filename,
            "content_type": document.content_type,
            "size_bytes": document.size_bytes,
            "sha256": document.sha256,
            "submitted_at": now.isoformat(),
            "submission_local_date": local_date.isoformat(),
            "report_deadline": placement.report_deadline.isoformat(),
            "is_late": is_late,
            "superseded_document_ids": superseded_ids,
            "resubmission": resubmission,
            "previous": previous_state,
            "acknowledgement_reset": bool(
                previous_state is not None and previous_state["acknowledged"]
            ),
            "notified_user_ids": [user.pk for user in recipients],
        }
        record_audit(
            actor=actor,
            action="report.submitted",
            entity_type="reports.FinalReport",
            entity_id=report.pk,
            summary=(
                f"Student submitted final report for placement #{placement.pk} "
                f"({'late' if is_late else 'on time'})."
            ),
            metadata=audit_metadata,
            request=request,
        )
    return report


# ---------------------------------------------------------------------------
# Late acknowledgement (C-08, A-40)
# ---------------------------------------------------------------------------


def acknowledge_late_report(actor, report_id, *, note="", request=None) -> FinalReport:
    coordinator = _require_coordinator(actor)
    cleaned_note = (note or "").strip()
    if len(cleaned_note) > 2000:
        raise DRFValidationError(
            {"note": ["Ensure this field has no more than 2000 characters."]}
        )

    with transaction.atomic():
        preview = get_object_or_404(
            FinalReport.objects.filter(
                placement__application__student__program__department_id=(
                    coordinator.department_id
                )
            ),
            pk=report_id,
        )
        # Lock the placement row first, then the report (ERD §7).
        Placement.objects.select_for_update(of=("self",)).get(pk=preview.placement_id)
        report = get_object_or_404(
            FinalReport.objects.select_for_update(of=("self",)).select_related(
                "placement__application__student__user",
                "placement__application__student__program__department",
                "placement__application__position__company",
                "document",
            ),
            pk=report_id,
        )
        if not report.is_late:
            raise DRFValidationError(
                {"is_late": ["Only late final reports require acknowledgement."]}
            )
        if (
            report.late_acknowledged_at is not None
            or report.late_acknowledged_by_id is not None
        ):
            raise DRFValidationError(
                {
                    "late_acknowledged_at": [
                        "This late final report has already been acknowledged."
                    ]
                }
            )

        now = timezone.now()
        report.late_acknowledged_by = actor
        report.late_acknowledged_at = now
        report.save(
            update_fields=[
                "late_acknowledged_by",
                "late_acknowledged_at",
                "updated_at",
            ]
        )
        placement = report.placement
        student = placement.application.student
        company = placement.application.position.company
        record_audit(
            actor=actor,
            action="report.late_acknowledged",
            entity_type="reports.FinalReport",
            entity_id=report.pk,
            summary=(
                f"Coordinator acknowledged late final report for placement "
                f"#{placement.pk} ({student.student_number})."
            ),
            metadata={
                "report_id": report.pk,
                "placement_id": placement.pk,
                "document_id": report.document_id,
                "student_id": student.pk,
                "student_number": student.student_number,
                "company_id": company.pk,
                "company_name": company.name,
                "note": cleaned_note,
                "acknowledged_at": now.isoformat(),
                "acknowledged_by_user_id": actor.pk,
            },
            request=request,
        )
        message = (
            f"{actor.full_name} acknowledged the late final report for placement "
            f"#{placement.pk} at {company.name}."
        )
        if cleaned_note:
            message = f"{message} Note: {cleaned_note}"
        notify(
            recipient=student.user,
            category=Notification.Category.REPORT,
            title="Late final report acknowledged",
            message=message,
        )
    return report
