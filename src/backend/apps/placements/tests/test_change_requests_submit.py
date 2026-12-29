"""Submit company change requests: multipart, target checks, roles and documents (A-45)."""

import hashlib

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings

from apps.accounts.models import User
from apps.accounts.tests.helpers import fetch_csrf
from apps.applications.models import Application
from apps.applications.tests.helpers import (
    PDF_BYTES,
    PNG_BYTES,
    logged_in_client,
    make_student,
)
from apps.audit.models import AuditLog
from apps.companies.models import Company
from apps.documents.models import Document
from apps.logbooks.tests.helpers import make_coordinator
from apps.notifications.models import Notification
from apps.opportunities.models import Position
from apps.placements.models import Placement, PlacementChangeRequest
from apps.placements.tests.change_request_helpers import (
    official_placement,
    submit_change_request,
    target_position,
)


@pytest.mark.django_db
def test_submit_change_request_creates_appeal_document_audit_and_notifications(
    company,
    second_company,
    student,
    coordinator,
    other_coordinator,
    advisor,
    uil_admin,
    department,
):
    coordinator_client = logged_in_client("coordinator")
    coordinator_two = make_coordinator(department, "coordinator_two")
    inactive_coordinator = make_coordinator(department, "inactive_coordinator")
    User.objects.filter(pk=inactive_coordinator.pk).update(is_active=False)
    student_client = logged_in_client("student")
    placement = official_placement(
        company, student, coordinator_client, advisor, title="Backend Intern"
    )
    baseline_documents = Document.objects.count()
    target = target_position(second_company, "Data Analyst Intern", slots=3)
    old_position = placement.application.position

    response = submit_change_request(
        student_client,
        placement.pk,
        target.pk,
        reason="  Family relocation closer to home  ",
    )
    assert response.status_code == 201, response.content
    body = response.json()
    cr_id = body["id"]
    assert body["placement"] == placement.pk
    assert body["placement_status"] == Placement.Status.OFFICIAL
    assert body["status"] == PlacementChangeRequest.Status.PENDING
    assert body["coordinator_decision"] == PlacementChangeRequest.Decision.PENDING
    assert body["uil_decision"] == PlacementChangeRequest.Decision.PENDING
    assert body["coordinator_decided_by"] is None
    assert body["coordinator_decided_by_name"] is None
    assert body["coordinator_decided_at"] is None
    assert body["coordinator_note"] == ""
    assert body["uil_decided_by"] is None
    assert body["uil_decided_by_name"] is None
    assert body["uil_decided_at"] is None
    assert body["uil_note"] == ""
    assert body["reason"] == "Family relocation closer to home"
    assert body["student"]["student_number"] == student.student_profile.student_number
    assert body["current_position"]["id"] == old_position.pk
    assert body["current_position"]["title"] == "Backend Intern"
    assert body["current_position"]["company"]["name"] == company.name
    assert body["requested_position"]["id"] == target.pk
    assert body["requested_position"]["title"] == "Data Analyst Intern"
    assert body["requested_position"]["company"]["name"] == second_company.name
    assert set(body) >= {"appeal_document", "created_at", "updated_at"}

    appeal = body["appeal_document"]
    assert appeal["document_type"] == Document.DocumentType.APPEAL_DOCUMENT
    assert appeal["change_request"] == cr_id
    assert appeal["application"] is None
    assert appeal["placement"] is None
    assert appeal["original_filename"] == "appeal.pdf"
    assert appeal["content_type"] == "application/pdf"
    assert appeal["size_bytes"] == len(PDF_BYTES)
    assert appeal["sha256"] == hashlib.sha256(PDF_BYTES).hexdigest()
    assert appeal["is_generated"] is False
    assert appeal["is_late"] is False
    assert appeal["uploaded_by"] == student.pk
    assert appeal["uploaded_by_name"] == student.full_name
    assert appeal["download_url"] == f"/api/documents/{appeal['id']}/download/"

    change_request = PlacementChangeRequest.objects.get(pk=cr_id)
    assert change_request.placement_id == placement.pk
    assert change_request.requested_position_id == target.pk
    assert change_request.reason == "Family relocation closer to home"
    assert change_request.status == PlacementChangeRequest.Status.PENDING

    document = Document.objects.get(pk=appeal["id"])
    assert document.change_request_id == cr_id
    assert document.application_id is None
    assert document.placement_id is None
    assert document.file.name.startswith("documents/")
    assert "appeal.pdf" not in document.file.name
    with document.file.open("rb") as stored:
        stored_bytes = stored.read()
    assert stored_bytes == PDF_BYTES
    assert document.sha256 == hashlib.sha256(stored_bytes).hexdigest()
    assert document.size_bytes == len(stored_bytes)

    audit = AuditLog.objects.get(
        action="placement.change_requested", entity_id=str(cr_id)
    )
    assert audit.actor_id == student.pk
    assert audit.actor_role == User.Role.STUDENT
    assert audit.entity_type == "placements.PlacementChangeRequest"
    assert audit.metadata["status_from"] is None
    assert audit.metadata["status_to"] == PlacementChangeRequest.Status.PENDING
    assert audit.metadata["change_request_id"] == cr_id
    assert audit.metadata["placement_id"] == placement.pk
    assert audit.metadata["application_id"] == placement.application_id
    assert audit.metadata["student_id"] == student.student_profile.pk
    assert audit.metadata["current_position_id"] == old_position.pk
    assert audit.metadata["current_company_id"] == company.pk
    assert audit.metadata["requested_position_id"] == target.pk
    assert audit.metadata["requested_company_id"] == second_company.pk
    assert audit.metadata["reason"] == "Family relocation closer to home"
    assert audit.metadata["document_id"] == document.pk
    assert audit.metadata["sha256"] == document.sha256
    assert audit.metadata["original_filename"] == "appeal.pdf"
    assert audit.metadata["content_type"] == "application/pdf"
    assert audit.metadata["size_bytes"] == len(PDF_BYTES)

    notices = Notification.objects.filter(
        category=Notification.Category.PLACEMENT,
        title="Placement change request submitted",
    )
    assert {notice.recipient_id for notice in notices} == {
        coordinator.pk,
        coordinator_two.pk,
    }
    assert other_coordinator.pk not in {notice.recipient_id for notice in notices}
    assert inactive_coordinator.pk not in {
        notice.recipient_id for notice in notices
    }
    for notice in notices:
        assert student.full_name in notice.message
        assert student.student_profile.student_number in notice.message
        assert f"placement #{placement.pk}" in notice.message
        assert company.name in notice.message
        assert second_company.name in notice.message
        assert "Data Analyst Intern" in notice.message
        assert "Family relocation closer to home" in notice.message

    placement.refresh_from_db()
    assert placement.status == Placement.Status.OFFICIAL
    old_application = Application.objects.get(pk=placement.application_id)
    assert old_application.status == Application.Status.PLACED

    # A second open request for the same placement is rejected.
    duplicate = submit_change_request(student_client, placement.pk, target.pk)
    assert duplicate.status_code == 400
    assert "placement" in duplicate.json()
    assert PlacementChangeRequest.objects.count() == 1
    assert Document.objects.count() == baseline_documents + 1
    assert Notification.objects.filter(
        title="Placement change request submitted"
    ).count() == 2


@pytest.mark.django_db
def test_submit_change_request_roles_target_validation_reason_and_files(
    company,
    second_company,
    student,
    other_student,
    coordinator,
    advisor,
    uil_admin,
    supervisor,
):
    coordinator_client = logged_in_client("coordinator")
    student_client = logged_in_client("student")
    other_student_client = logged_in_client("other_student")
    placement = official_placement(company, student, coordinator_client)
    baseline_documents = Document.objects.count()
    target = target_position(second_company, "Target Role", slots=2)
    url = f"/api/placements/{placement.pk}/change-requests/"

    for client in (
        coordinator_client,
        logged_in_client("advisor"),
        logged_in_client("uil_admin"),
        logged_in_client("supervisor"),
    ):
        response = submit_change_request(client, placement.pk, target.pk)
        assert response.status_code == 403, response.content
    from rest_framework.test import APIClient

    assert APIClient().post(url, {}, format="json").status_code == 403
    assert (
        submit_change_request(other_student_client, placement.pk, target.pk).status_code
        == 404
    )
    assert (
        submit_change_request(student_client, 99999, target.pk).status_code == 404
    )

    # Reason validation.
    for reason in ("", "   ", "x" * 2001):
        response = submit_change_request(
            student_client, placement.pk, target.pk, reason=reason
        )
        assert response.status_code == 400, (reason, response.content)
        assert "reason" in response.json()
    token = fetch_csrf(student_client)
    upload = SimpleUploadedFile("appeal.pdf", PDF_BYTES, content_type="application/pdf")
    response = student_client.post(
        url,
        {"requested_position": str(target.pk), "file": upload},
        format="multipart",
        HTTP_X_CSRFTOKEN=token,
    )
    assert response.status_code == 400
    assert "reason" in response.json()

    # Target field validation.
    for body_target in ("abc", 0, 99999, None):
        fields = {"reason": "Valid reason"}
        if body_target is not None:
            fields["requested_position"] = str(body_target)
        token = fetch_csrf(student_client)
        upload = SimpleUploadedFile(
            "appeal.pdf", PDF_BYTES, content_type="application/pdf"
        )
        fields["file"] = upload
        response = student_client.post(
            url, fields, format="multipart", HTTP_X_CSRFTOKEN=token
        )
        assert response.status_code == 400, (body_target, response.content)
        assert "requested_position" in response.json()

    # Non-official placement.
    Placement.objects.filter(pk=placement.pk).update(
        status=Placement.Status.CANCELLED
    )
    response = submit_change_request(student_client, placement.pk, target.pk)
    assert response.status_code == 400
    assert "status" in response.json()
    Placement.objects.filter(pk=placement.pk).update(
        status=Placement.Status.OFFICIAL
    )

    # Target position must be active and belong to an active company.
    Position.objects.filter(pk=target.pk).update(status=Position.Status.RETIRED)
    response = submit_change_request(student_client, placement.pk, target.pk)
    assert response.status_code == 400
    assert "requested_position" in response.json()
    Position.objects.filter(pk=target.pk).update(status=Position.Status.ACTIVE)

    Company.objects.filter(pk=second_company.pk).update(is_active=False)
    response = submit_change_request(student_client, placement.pk, target.pk)
    assert response.status_code == 400
    assert "requested_position" in response.json()
    Company.objects.filter(pk=second_company.pk).update(is_active=True)

    # Target must be at a different company from the current placement.
    same_company_target = target_position(company, "Same Company Role", slots=2)
    response = submit_change_request(
        student_client, placement.pk, same_company_target.pk
    )
    assert response.status_code == 400
    assert "requested_position" in response.json()
    assert any(
        "different from the current placement company" in message
        for message in response.json()["requested_position"]
    )

    # Full target position (reserved slots >= slots).
    full_target = target_position(second_company, "Full Role", slots=1)
    occupant_user, occupant_profile = make_student(
        student.student_profile.program,
        username="slot_occupant",
        student_number="AMU/G66/13",
    )
    occupant_app = Application.objects.create(
        student=occupant_profile,
        position=full_target,
        status=Application.Status.APPROVED,
    )
    response = submit_change_request(student_client, placement.pk, full_target.pk)
    assert response.status_code == 400
    assert "requested_position" in response.json()
    assert any(
        "no available slots" in message
        for message in response.json()["requested_position"]
    )
    occupant_app.status = Application.Status.CANCELLED
    occupant_app.save(update_fields=["status"])

    # Student cannot already have an active application for the target position.
    pending_app = Application.objects.create(
        student=student.student_profile,
        position=target,
        status=Application.Status.PENDING,
    )
    response = submit_change_request(student_client, placement.pk, target.pk)
    assert response.status_code == 400
    assert "requested_position" in response.json()
    assert any(
        "already has an active application" in message
        for message in response.json()["requested_position"]
    )
    pending_app.status = Application.Status.CANCELLED
    pending_app.save(update_fields=["status"])

    # File validation using the shared upload validator.
    invalid_files = [
        ("appeal.txt", b"plain text", "text/plain"),
        ("appeal.pdf", PDF_BYTES, "image/png"),
        ("appeal.pdf", b"not a pdf", "application/pdf"),
        ("appeal.pdf", b"", "application/pdf"),
    ]
    for filename, content, content_type in invalid_files:
        response = submit_change_request(
            student_client,
            placement.pk,
            target.pk,
            filename=filename,
            content=content,
            content_type=content_type,
        )
        assert response.status_code == 400, (filename, content_type, response.content)
        assert "file" in response.json(), (filename, response.content)

    token = fetch_csrf(student_client)
    response = student_client.post(
        url,
        {"requested_position": str(target.pk), "reason": "Valid reason"},
        format="multipart",
        HTTP_X_CSRFTOKEN=token,
    )
    assert response.status_code == 400
    assert "file" in response.json()

    with override_settings(MAX_UPLOAD_SIZE_MB=1):
        oversized = b"%PDF-1.4\n" + b"0" * (1024 * 1024 + 10)
        response = submit_change_request(
            student_client,
            placement.pk,
            target.pk,
            content=oversized,
        )
        assert response.status_code == 400
        assert "file" in response.json()

    assert not PlacementChangeRequest.objects.exists()
    assert Document.objects.count() == baseline_documents
    assert not AuditLog.objects.filter(action="placement.change_requested").exists()
    assert not Notification.objects.filter(
        title="Placement change request submitted"
    ).exists()

    # Valid PNG appeal is accepted with trimmed reason.
    response = submit_change_request(
        student_client,
        placement.pk,
        target.pk,
        reason="  Health reasons  ",
        content=PNG_BYTES,
        filename="appeal.png",
        content_type="image/png",
    )
    assert response.status_code == 201, response.content
    body = response.json()
    assert body["reason"] == "Health reasons"
    appeal = body["appeal_document"]
    assert appeal["original_filename"] == "appeal.png"
    assert appeal["content_type"] == "image/png"
    assert appeal["size_bytes"] == len(PNG_BYTES)
    assert appeal["sha256"] == hashlib.sha256(PNG_BYTES).hexdigest()
    document = Document.objects.get(pk=appeal["id"])
    assert document.file.name.endswith(".png")
    with document.file.open("rb") as stored:
        assert stored.read() == PNG_BYTES
    assert PlacementChangeRequest.objects.count() == 1
    assert Document.objects.count() == baseline_documents + 1
    assert AuditLog.objects.filter(action="placement.change_requested").count() == 1
    assert Notification.objects.filter(
        title="Placement change request submitted"
    ).count() == 1
