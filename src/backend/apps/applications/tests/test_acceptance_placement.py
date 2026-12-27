"""Acceptance-letter upload, verification, placement and endorsement tests (FR-10, C-04/C-05)."""

import hashlib

import pytest
from django.test import override_settings

from apps.accounts.models import User
from apps.accounts.tests.helpers import fetch_csrf
from apps.applications.models import Application
from apps.applications.tests.helpers import (
    JPEG_BYTES,
    PDF_BYTES,
    PNG_BYTES,
    approved_application,
    create_application,
    create_placement,
    logged_in_client,
    make_position,
    set_eligibility,
    upload_acceptance_letter,
)
from apps.audit.models import AuditLog
from apps.documents.models import Document
from apps.notifications.models import Notification
from apps.opportunities.selectors import reserved_slots_for
from apps.placements.models import Placement
from conftest import TEST_PASSWORD


def _upload_raw(client, application_id, filename=None, content=None, content_type=None):
    token = fetch_csrf(client)
    data = {}
    if filename is not None:
        from django.core.files.uploadedfile import SimpleUploadedFile

        data["file"] = SimpleUploadedFile(filename, content, content_type=content_type)
    return client.post(
        f"/api/applications/{application_id}/acceptance-letter/",
        data,
        format="multipart",
        HTTP_X_CSRFTOKEN=token,
    )


# ---------------------------------------------------------------------------
# Acceptance letter upload
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_upload_acceptance_letter_scope_and_response(
    student,
    other_student,
    coordinator,
    other_coordinator,
    uil_admin,
    advisor,
    supervisor,
    company,
):
    position = make_position(company)
    pending = create_application(
        student, make_position(company, title="Pending Role"), Application.Status.PENDING
    )
    approved = create_application(student, position, Application.Status.APPROVED)
    student_client = logged_in_client("student")

    # Only an APPROVED application accepts an acceptance letter.
    not_approved = upload_acceptance_letter(student_client, pending.pk)
    assert not_approved.status_code == 400
    assert "status" in not_approved.json()

    # Another student cannot touch the application.
    other_client = logged_in_client("other_student")
    assert upload_acceptance_letter(other_client, approved.pk).status_code == 404

    # Non-student roles are forbidden.
    for username in ("coordinator", "uil_admin", "advisor", "supervisor"):
        response = upload_acceptance_letter(logged_in_client(username), approved.pk)
        assert response.status_code == 403, username

    # Missing file part.
    missing = _upload_raw(student_client, approved.pk)
    assert missing.status_code == 400
    assert "file" in missing.json()

    response = upload_acceptance_letter(student_client, approved.pk)
    assert response.status_code == 201, response.content
    body = response.json()
    expected_sha = hashlib.sha256(PDF_BYTES).hexdigest()
    assert body["document_type"] == "ACCEPTANCE_LETTER"
    assert body["application"] == approved.pk
    assert body["placement"] is None
    assert body["original_filename"] == "acceptance.pdf"
    assert body["content_type"] == "application/pdf"
    assert body["size_bytes"] == len(PDF_BYTES)
    assert body["sha256"] == expected_sha
    assert body["is_generated"] is False
    assert body["is_late"] is False
    assert body["uploaded_by"] == student.pk
    assert body["uploaded_by_name"] == "Student One"
    assert body["superseded_at"] is None
    assert body["superseded_by"] is None
    assert body["download_url"] == f"/api/documents/{body['id']}/download/"

    document = Document.objects.get(pk=body["id"])
    assert document.file.name.startswith("documents/")
    assert document.file.name.endswith(".pdf")
    assert "acceptance" not in document.file.name
    assert document.file.storage.exists(document.file.name)
    with document.file.open("rb") as stored:
        assert stored.read() == PDF_BYTES

    audit = AuditLog.objects.get(action="document.uploaded", entity_id=str(document.pk))
    assert audit.actor_id == student.pk
    assert audit.metadata["document_type"] == "ACCEPTANCE_LETTER"
    assert audit.metadata["superseded_document_ids"] == []
    assert audit.metadata["sha256"] == expected_sha
    assert audit.metadata["size_bytes"] == len(PDF_BYTES)

    notice = Notification.objects.get(recipient=coordinator, title="Acceptance letter uploaded")
    assert notice.category == Notification.Category.APPLICATION
    assert not Notification.objects.filter(recipient=other_coordinator).exists()

    detail = logged_in_client("coordinator").get(
        f"/api/applications/{approved.pk}/"
    ).json()
    assert detail["acceptance_letter_document_id"] == document.pk
    assert detail["request_letter_document_id"] is None


@pytest.mark.django_db
@override_settings(MAX_UPLOAD_SIZE_MB=0.001)
def test_upload_acceptance_letter_validation_matrix(student, coordinator, company):
    position = make_position(company)
    application = create_application(student, position, Application.Status.APPROVED)
    client = logged_in_client("student")

    cases = [
        ("letter.txt", PDF_BYTES, "text/plain", "Unsupported file type"),
        ("acceptance.pdf", PDF_BYTES, "image/png", "content type"),
        ("acceptance.pdf", PNG_BYTES, "application/pdf", "does not match"),
        ("acceptance.png", JPEG_BYTES, "image/png", "does not match"),
        ("acceptance.pdf", b"", "application/pdf", ""),
        ("acceptance.pdf", PDF_BYTES + b"0" * 2000, "application/pdf", "maximum allowed size"),
    ]
    for filename, content, content_type, message in cases:
        response = _upload_raw(client, application.pk, filename, content, content_type)
        assert response.status_code == 400, (filename, response.content)
        body = response.json()
        assert "file" in body, (filename, body)
        if message:
            assert message.lower() in body["file"][0].lower(), (filename, body)
    assert Document.objects.count() == 0

    # Allowed formats and magic bytes (extension matching is case-insensitive).
    valid_cases = [
        ("acceptance.pdf", PDF_BYTES, "application/pdf", "application/pdf"),
        ("ACCEPTANCE.PDF", PDF_BYTES, "application/pdf", "application/pdf"),
        ("acceptance.png", PNG_BYTES, "image/png", "image/png"),
        ("acceptance.jpg", JPEG_BYTES, "image/jpeg", "image/jpeg"),
        ("acceptance.jpeg", JPEG_BYTES, "image/jpeg", "image/jpeg"),
    ]
    for filename, content, content_type, stored_type in valid_cases:
        response = _upload_raw(client, application.pk, filename, content, content_type)
        assert response.status_code == 201, (filename, response.content)
        assert response.json()["content_type"] == stored_type
    assert Document.objects.filter(application=application).count() == len(valid_cases)


@pytest.mark.django_db
def test_upload_acceptance_letter_sanitizes_filename_and_supersedes(
    student, coordinator, company
):
    position = make_position(company)
    application = create_application(student, position, Application.Status.APPROVED)
    client = logged_in_client("student")

    first = upload_acceptance_letter(client, application.pk)
    assert first.status_code == 201
    first_id = first.json()["id"]

    second = _upload_raw(
        client, application.pk, "../nested/revised.pdf", PDF_BYTES, "application/pdf"
    )
    assert second.status_code == 201, second.content
    second_body = second.json()
    second_id = second_body["id"]
    assert second_body["original_filename"] == "revised.pdf"
    assert second_id != first_id

    first_document = Document.objects.get(pk=first_id)
    assert first_document.superseded_at is not None
    assert first_document.superseded_by_id == second_id
    second_document = Document.objects.get(pk=second_id)
    assert second_document.superseded_at is None
    assert second_document.file.name.startswith("documents/")
    assert "revised" not in second_document.file.name

    audits = AuditLog.objects.filter(
        action="document.uploaded", entity_id=str(second_id)
    )
    audit = audits.get()
    assert audit.metadata["superseded_document_ids"] == [first_id]

    detail = logged_in_client("coordinator").get(
        f"/api/applications/{application.pk}/"
    ).json()
    assert detail["acceptance_letter_document_id"] == second_id


# ---------------------------------------------------------------------------
# Acceptance verification and official placement
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_verify_acceptance_workflow(
    student, coordinator, other_coordinator, uil_admin, advisor, supervisor, company
):
    coordinator_client = logged_in_client("coordinator")
    position, application_id, student_client = approved_application(
        company, student, coordinator_client
    )
    url = f"/api/applications/{application_id}/verify-acceptance/"
    payload = {"start_date": "2027-01-04", "end_date": "2027-03-26"}

    # Role and scope checks happen before any state validation.
    assert student_client.post(url, payload, format="json").status_code == 403
    for username in ("uil_admin", "advisor", "supervisor"):
        assert logged_in_client(username).post(url, payload, format="json").status_code == 403
    other_coordinator_client = logged_in_client("other_coordinator")
    assert other_coordinator_client.post(url, payload, format="json").status_code == 404
    assert coordinator_client.post(
        "/api/applications/99999/verify-acceptance/", payload, format="json"
    ).status_code == 404

    # No acceptance letter uploaded yet.
    no_letter = coordinator_client.post(url, payload, format="json")
    assert no_letter.status_code == 400
    assert "acceptance_letter" in no_letter.json()
    assert Placement.objects.count() == 0

    upload = upload_acceptance_letter(student_client, application_id)
    assert upload.status_code == 201
    letter_id = upload.json()["id"]

    # Date validation.
    assert coordinator_client.post(url, {}, format="json").status_code == 400
    assert coordinator_client.post(
        url, {"start_date": "2027-01-04"}, format="json"
    ).status_code == 400
    same_day = coordinator_client.post(
        url, {"start_date": "2027-01-04", "end_date": "2027-01-04"}, format="json"
    )
    assert same_day.status_code == 400
    assert "after start date" in same_day.json()["end_date"][0]
    backwards = coordinator_client.post(
        url, {"start_date": "2027-03-26", "end_date": "2027-01-04"}, format="json"
    )
    assert backwards.status_code == 400
    assert coordinator_client.post(
        url, {"start_date": "not-a-date", "end_date": "2027-03-26"}, format="json"
    ).status_code == 400
    assert Placement.objects.count() == 0

    response = coordinator_client.post(url, payload, format="json")
    assert response.status_code == 201, response.content
    body = response.json()
    assert body["status"] == "OFFICIAL"
    assert body["application"] == application_id
    assert body["student"]["student_number"] == "AMU/1234/13"
    assert body["position"]["id"] == position.pk
    assert body["start_date"] == "2027-01-04"
    assert body["end_date"] == "2027-03-26"
    assert body["verified_by"] == coordinator.pk
    assert body["verified_by_name"] == "Department Coordinator"
    assert body["verified_at"] is not None
    assert body["uil_endorsed_by"] is None
    assert body["uil_endorsed_at"] is None
    assert body["cancelled_at"] is None
    assert body["completed_at"] is None
    assert body["report_deadline"] is None
    assert body["absence_failure_triggered"] is False

    placement = Placement.objects.get(pk=body["id"])
    assert placement.status == Placement.Status.OFFICIAL
    application = Application.objects.get(pk=application_id)
    assert application.status == Application.Status.PLACED
    assert reserved_slots_for(position) == 1

    audit = AuditLog.objects.get(action="placement.created", entity_id=str(placement.pk))
    assert audit.actor_id == coordinator.pk
    assert audit.metadata["status"] == "OFFICIAL"
    assert audit.metadata["endorsement_required"] is False
    assert audit.metadata["acceptance_letter_document_id"] == letter_id
    assert audit.metadata["start_date"] == "2027-01-04"
    assert audit.metadata["end_date"] == "2027-03-26"
    assert audit.metadata["auto_cancelled_application_ids"] == []
    assert audit.metadata["application_from"] == "APPROVED"
    assert audit.metadata["application_to"] == "PLACED"

    notice = Notification.objects.get(recipient=student, title="Placement confirmed")
    assert notice.category == Notification.Category.PLACEMENT
    assert "now official" in notice.message

    detail = coordinator_client.get(f"/api/applications/{application_id}/").json()
    assert detail["status"] == "PLACED"
    assert detail["placement"] == {
        "id": placement.pk,
        "status": "OFFICIAL",
        "start_date": "2027-01-04",
        "end_date": "2027-03-26",
    }
    assert detail["acceptance_letter_document_id"] == letter_id

    # Re-verification, re-upload and new applications are blocked after placement.
    redo = coordinator_client.post(url, payload, format="json")
    assert redo.status_code == 400
    assert "status" in redo.json()
    reupload = upload_acceptance_letter(student_client, application_id)
    assert reupload.status_code == 400
    new_position = make_position(company, title="Another Intern")
    blocked = student_client.post(
        "/api/applications/", {"position": new_position.pk}, format="json"
    )
    assert blocked.status_code == 400
    assert "approved or placed" in blocked.json()["position"][0]
    assert Placement.objects.count() == 1


@pytest.mark.django_db
def test_verify_acceptance_auto_cancels_other_pending_applications(
    student, coordinator, company
):
    coordinator_client = logged_in_client("coordinator")
    set_eligibility(student)
    chosen_position = make_position(company, title="Chosen Intern")
    other_position = make_position(company, title="Other Intern")
    rejected_position = make_position(company, title="Rejected Intern")
    student_client = logged_in_client("student")

    chosen_id = student_client.post(
        "/api/applications/", {"position": chosen_position.pk}, format="json"
    ).json()["id"]
    other_id = student_client.post(
        "/api/applications/", {"position": other_position.pk}, format="json"
    ).json()["id"]
    rejected_id = student_client.post(
        "/api/applications/", {"position": rejected_position.pk}, format="json"
    ).json()["id"]
    assert coordinator_client.post(
        f"/api/applications/{rejected_id}/reject/",
        {"note": "Not a match."},
        format="json",
    ).status_code == 200
    assert coordinator_client.post(
        f"/api/applications/{chosen_id}/approve/", {}, format="json"
    ).status_code == 200

    first_upload = upload_acceptance_letter(student_client, chosen_id)
    assert first_upload.status_code == 201
    second_upload = upload_acceptance_letter(
        student_client,
        chosen_id,
        PNG_BYTES,
        filename="revised.png",
        content_type="image/png",
    )
    assert second_upload.status_code == 201
    current_letter_id = second_upload.json()["id"]

    verify = coordinator_client.post(
        f"/api/applications/{chosen_id}/verify-acceptance/",
        {"start_date": "2027-02-01", "end_date": "2027-04-30"},
        format="json",
    )
    assert verify.status_code == 201, verify.content
    placement_id = verify.json()["id"]

    # The verification audit references the current (superseding) acceptance letter.
    audit = AuditLog.objects.get(action="placement.created", entity_id=str(placement_id))
    assert audit.metadata["acceptance_letter_document_id"] == current_letter_id
    assert audit.metadata["auto_cancelled_application_ids"] == [other_id]

    expected_reason = (
        f"Automatically cancelled because the student's placement for application "
        f"#{chosen_id} was confirmed."
    )
    other = Application.objects.get(pk=other_id)
    assert other.status == Application.Status.CANCELLED
    assert other.decision_note == expected_reason
    assert other.reviewed_at is not None
    assert Application.objects.get(pk=rejected_id).status == Application.Status.REJECTED
    assert Application.objects.get(pk=chosen_id).status == Application.Status.PLACED

    auto_audit = AuditLog.objects.get(action="application.cancelled", entity_id=str(other_id))
    assert auto_audit.metadata["auto_cancelled"] is True
    assert auto_audit.metadata["triggered_by_application_id"] == chosen_id
    assert auto_audit.metadata["placement_id"] == placement_id
    assert auto_audit.metadata["from"] == "PENDING"
    assert auto_audit.metadata["to"] == "CANCELLED"
    assert auto_audit.metadata["reason"] == expected_reason

    notice = Notification.objects.get(recipient=student, title="Placement confirmed")
    assert "automatically cancelled" in notice.message
    assert reserved_slots_for(chosen_position) == 1
    assert reserved_slots_for(other_position) == 0
    assert reserved_slots_for(rejected_position) == 0


# ---------------------------------------------------------------------------
# UIL endorsement (mandatory vs optional)
# ---------------------------------------------------------------------------


@pytest.mark.django_db
@override_settings(REQUIRE_UIL_PLACEMENT_ENDORSEMENT=True)
def test_verify_acceptance_with_mandatory_uil_endorsement(
    student, coordinator, uil_admin, advisor, supervisor, company
):
    inactive_uil = User.objects.create_user(
        username="inactive_uil",
        email="inactive_uil@amu.edu.et",
        password=TEST_PASSWORD,
        full_name="Inactive UIL",
        role=User.Role.UIL_ADMIN,
        must_change_password=False,
    )
    active_uil_two = User.objects.create_user(
        username="uil_two",
        email="uil_two@amu.edu.et",
        password=TEST_PASSWORD,
        full_name="UIL Officer Two",
        role=User.Role.UIL_ADMIN,
        must_change_password=False,
    )
    inactive_uil.is_active = False
    inactive_uil.save(update_fields=["is_active"])

    coordinator_client = logged_in_client("coordinator")
    set_eligibility(student)
    chosen_position = make_position(company, title="Chosen Intern")
    other_position = make_position(company, title="Other Intern")
    student_client = logged_in_client("student")
    chosen_id = student_client.post(
        "/api/applications/", {"position": chosen_position.pk}, format="json"
    ).json()["id"]
    other_id = student_client.post(
        "/api/applications/", {"position": other_position.pk}, format="json"
    ).json()["id"]
    assert coordinator_client.post(
        f"/api/applications/{chosen_id}/approve/", {}, format="json"
    ).status_code == 200
    assert upload_acceptance_letter(student_client, chosen_id).status_code == 201

    verify = coordinator_client.post(
        f"/api/applications/{chosen_id}/verify-acceptance/",
        {"start_date": "2027-02-01", "end_date": "2027-04-30"},
        format="json",
    )
    assert verify.status_code == 201, verify.content
    placement = verify.json()
    placement_id = placement["id"]
    assert placement["status"] == "PENDING_ENDORSEMENT"
    assert placement["verified_by"] == coordinator.pk
    assert placement["uil_endorsed_by"] is None
    assert placement["uil_endorsed_at"] is None

    # Application stays APPROVED and other pending applications are kept until endorsement.
    assert Application.objects.get(pk=chosen_id).status == Application.Status.APPROVED
    assert Application.objects.get(pk=other_id).status == Application.Status.PENDING
    assert reserved_slots_for(chosen_position) == 1

    created_audit = AuditLog.objects.get(
        action="placement.created", entity_id=str(placement_id)
    )
    assert created_audit.metadata["status"] == "PENDING_ENDORSEMENT"
    assert created_audit.metadata["endorsement_required"] is True
    student_notice = Notification.objects.get(recipient=student, title="Acceptance letter verified")
    assert "awaiting UIL endorsement" in student_notice.message
    for admin_user in (uil_admin, active_uil_two):
        notice = Notification.objects.get(
            recipient=admin_user, title="Placement awaiting UIL endorsement"
        )
        assert notice.category == Notification.Category.PLACEMENT
        assert "Chosen Intern" in notice.message
    assert not Notification.objects.filter(recipient=inactive_uil).exists()

    # While pending endorsement, the application cannot be re-verified, re-uploaded, or
    # cancelled through the application release action.
    redo = coordinator_client.post(
        f"/api/applications/{chosen_id}/verify-acceptance/",
        {"start_date": "2027-02-01", "end_date": "2027-04-30"},
        format="json",
    )
    assert redo.status_code == 400
    assert "placement" in redo.json()["detail"][0].lower()
    reupload = upload_acceptance_letter(student_client, chosen_id)
    assert reupload.status_code == 400
    assert "already been verified" in reupload.json()["status"][0].lower()
    release = coordinator_client.post(
        f"/api/applications/{chosen_id}/cancel/", {"note": "Release."}, format="json"
    )
    assert release.status_code == 400
    assert "cancel the placement" in release.json()["detail"][0].lower()

    # Only an active UIL Admin may endorse.
    endorse_url = f"/api/placements/{placement_id}/endorse/"
    for username in ("student", "coordinator", "advisor", "supervisor"):
        assert logged_in_client(username).post(endorse_url, {}, format="json").status_code == 403
    uil_client = logged_in_client("uil_admin")
    assert uil_client.post("/api/placements/99999/endorse/", {}, format="json").status_code == 404

    endorsed = uil_client.post(endorse_url, {}, format="json")
    assert endorsed.status_code == 200, endorsed.content
    body = endorsed.json()
    assert body["status"] == "OFFICIAL"
    assert body["uil_endorsed_by"] == uil_admin.pk
    assert body["uil_endorsed_by_name"] == "UIL Administrator"
    assert body["uil_endorsed_at"] is not None
    assert body["application"] == chosen_id
    assert Application.objects.get(pk=chosen_id).status == Application.Status.PLACED
    other = Application.objects.get(pk=other_id)
    assert other.status == Application.Status.CANCELLED
    assert other.reviewed_at is not None

    endorse_audit = AuditLog.objects.get(action="placement.endorsed", entity_id=str(placement_id))
    assert endorse_audit.actor_id == uil_admin.pk
    assert endorse_audit.metadata["placement_from"] == "PENDING_ENDORSEMENT"
    assert endorse_audit.metadata["placement_to"] == "OFFICIAL"
    assert endorse_audit.metadata["application_from"] == "APPROVED"
    assert endorse_audit.metadata["application_to"] == "PLACED"
    assert endorse_audit.metadata["auto_cancelled_application_ids"] == [other_id]

    notice = Notification.objects.get(recipient=student, title="Placement endorsed and confirmed")
    assert "automatically cancelled" in notice.message
    assert "now official" in notice.message

    # Endorsing twice is rejected.
    repeat = uil_client.post(endorse_url, {}, format="json")
    assert repeat.status_code == 400
    assert "already been endorsed" in repeat.json()["status"][0].lower()


@pytest.mark.django_db
def test_endorse_official_placement_optional(student, coordinator, uil_admin, company):
    coordinator_client = logged_in_client("coordinator")
    created = create_placement(company, student, coordinator_client)
    placement = created["placement"]
    assert placement["status"] == "OFFICIAL"
    endorse_url = f"/api/placements/{placement['id']}/endorse/"

    assert logged_in_client("coordinator").post(
        endorse_url, {}, format="json"
    ).status_code == 403
    assert logged_in_client("student").post(endorse_url, {}, format="json").status_code == 403
    assert logged_in_client("uil_admin").post(
        "/api/placements/99999/endorse/", {}, format="json"
    ).status_code == 404

    uil_client = logged_in_client("uil_admin")
    response = uil_client.post(endorse_url, {}, format="json")
    assert response.status_code == 200, response.content
    body = response.json()
    assert body["status"] == "OFFICIAL"
    assert body["uil_endorsed_by"] == uil_admin.pk
    assert body["uil_endorsed_at"] is not None
    assert Application.objects.get(pk=placement["application"]).status == Application.Status.PLACED

    audit = AuditLog.objects.get(action="placement.endorsed", entity_id=str(placement["id"]))
    assert audit.metadata["placement_from"] == "OFFICIAL"
    assert audit.metadata["placement_to"] == "OFFICIAL"
    assert audit.metadata["application_from"] == "PLACED"
    assert audit.metadata["application_to"] == "PLACED"
    assert audit.metadata["auto_cancelled_application_ids"] == []
    notice = Notification.objects.get(recipient=student, title="Placement endorsed")
    assert "UIL office" in notice.message

    repeat = uil_client.post(endorse_url, {}, format="json")
    assert repeat.status_code == 400
    assert "already been endorsed" in repeat.json()["status"][0].lower()
