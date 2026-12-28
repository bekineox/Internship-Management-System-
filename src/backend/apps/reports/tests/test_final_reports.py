"""Final report submission, deadline, lateness, acknowledgement, visibility and
download scoping (FR-17, C-08, A-06, A-39, A-40)."""

import hashlib
from datetime import UTC, datetime, timedelta
from datetime import time as dt_time
from unittest.mock import patch
from zoneinfo import ZoneInfo

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError, transaction
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.tests.helpers import fetch_csrf
from apps.applications.tests.helpers import (
    JPEG_BYTES,
    PDF_BYTES,
    PNG_BYTES,
    logged_in_client,
    make_student,
)
from apps.audit.models import AuditLog
from apps.documents.models import Document
from apps.documents.services import create_document
from apps.logbooks.tests.helpers import (
    assign_advisor,
    make_advised_placement,
    make_advisor,
    make_coordinator,
)
from apps.notifications.models import Notification
from apps.placements.models import Placement
from apps.reports.models import FinalReport


def upload_report(
    client,
    placement_id,
    content=PDF_BYTES,
    *,
    filename="final-report.pdf",
    content_type="application/pdf",
):
    token = fetch_csrf(client)
    upload = SimpleUploadedFile(filename, content, content_type=content_type)
    return client.post(
        f"/api/placements/{placement_id}/final-report/",
        {"file": upload},
        format="multipart",
        HTTP_X_CSRFTOKEN=token,
    )


def set_deadline(client, placement_id, deadline):
    value = deadline.isoformat() if hasattr(deadline, "isoformat") else deadline
    return client.patch(
        f"/api/placements/{placement_id}/report-deadline/",
        {"report_deadline": value},
        format="json",
    )


def _response_bytes(response):
    return b"".join(response.streaming_content)


@pytest.mark.django_db
def test_final_report_model_constraints(student, coordinator, advisor, company):
    coordinator_client = logged_in_client("coordinator")
    created = make_advised_placement(
        company, student, coordinator_client, advisor_user=advisor
    )
    placement = Placement.objects.get(pk=created["placement_id"])
    document = create_document(
        document_type=Document.DocumentType.FINAL_REPORT,
        data=PDF_BYTES,
        filename="report.pdf",
        content_type="application/pdf",
        uploaded_by=student,
        placement=placement,
    )
    report = FinalReport.objects.create(
        placement=placement,
        document=document,
        submitted_at=timezone.now(),
        is_late=False,
    )
    assert report.is_late is False
    assert report.late_acknowledged_by is None
    assert report.late_acknowledged_at is None
    with pytest.raises(IntegrityError), transaction.atomic():
        FinalReport.objects.create(
            placement=placement,
            document=document,
            submitted_at=timezone.now(),
        )
    with pytest.raises(IntegrityError), transaction.atomic():
        Document.objects.create(
            document_type=Document.DocumentType.FINAL_REPORT,
            original_filename="bad.pdf",
            file="documents/2027/01/bad.pdf",
            content_type="application/pdf",
            size_bytes=10,
            sha256="a" * 64,
        )


@pytest.mark.django_db
def test_report_deadline_permissions_guards_audit_and_notifications(
    student,
    other_student,
    coordinator,
    other_coordinator,
    advisor,
    supervisor,
    uil_admin,
    company,
):
    coordinator_client = logged_in_client("coordinator")
    created = make_advised_placement(
        company, student, coordinator_client, advisor_user=advisor
    )
    placement_id = created["placement_id"]
    placement = Placement.objects.get(pk=placement_id)
    url = f"/api/placements/{placement_id}/report-deadline/"
    today = timezone.localdate()
    deadline = today + timedelta(days=5)

    for username in ("student", "advisor", "supervisor", "uil_admin"):
        response = logged_in_client(username).patch(
            url, {"report_deadline": deadline.isoformat()}, format="json"
        )
        assert response.status_code == 403, username
    assert APIClient().patch(
        url, {"report_deadline": deadline.isoformat()}, format="json"
    ).status_code == 403
    assert logged_in_client("other_coordinator").patch(
        url, {"report_deadline": deadline.isoformat()}, format="json"
    ).status_code == 404
    assert logged_in_client("other_student").get(url).status_code == 403
    assert coordinator_client.patch(
        "/api/placements/99999/report-deadline/",
        {"report_deadline": deadline.isoformat()},
        format="json",
    ).status_code == 404
    assert coordinator_client.get(url).status_code == 405

    for payload, field in (
        ({}, "report_deadline"),
        ({"report_deadline": None}, "report_deadline"),
        ({"report_deadline": "bad-date"}, "report_deadline"),
        (
            {"report_deadline": (placement.start_date - timedelta(days=1)).isoformat()},
            "report_deadline",
        ),
    ):
        response = coordinator_client.patch(url, payload, format="json")
        assert response.status_code == 400, (payload, response.content)
        assert field in response.json()
    placement.refresh_from_db()
    assert placement.report_deadline is None
    assert AuditLog.objects.filter(action="placement.report_deadline_set").count() == 0
    assert not Notification.objects.filter(
        category=Notification.Category.REPORT
    ).exists()

    Placement.objects.filter(pk=placement_id).update(status=Placement.Status.CANCELLED)
    response = coordinator_client.patch(
        url, {"report_deadline": deadline.isoformat()}, format="json"
    )
    assert response.status_code == 400
    assert "status" in response.json()
    Placement.objects.filter(pk=placement_id).update(status=Placement.Status.OFFICIAL)

    response = coordinator_client.patch(
        url, {"report_deadline": deadline.isoformat()}, format="json"
    )
    assert response.status_code == 200, response.content
    assert response.json()["report_deadline"] == deadline.isoformat()
    placement.refresh_from_db()
    assert placement.report_deadline == deadline
    audit = AuditLog.objects.get(action="placement.report_deadline_set")
    assert audit.actor_id == coordinator.pk
    assert audit.metadata["previous_report_deadline"] is None
    assert audit.metadata["report_deadline"] == deadline.isoformat()
    report_notices = Notification.objects.filter(category=Notification.Category.REPORT)
    notice = report_notices.get(recipient=student)
    assert notice.title == "Final report deadline set"
    assert deadline.isoformat() in notice.message
    assert report_notices.count() == 1

    # Setting the same deadline again is a no-op.
    response = coordinator_client.patch(
        url, {"report_deadline": deadline.isoformat()}, format="json"
    )
    assert response.status_code == 200
    assert AuditLog.objects.filter(action="placement.report_deadline_set").count() == 1
    assert report_notices.count() == 1

    new_deadline = today + timedelta(days=8)
    response = coordinator_client.patch(
        url, {"report_deadline": new_deadline.isoformat()}, format="json"
    )
    assert response.status_code == 200
    assert response.json()["report_deadline"] == new_deadline.isoformat()
    audits = AuditLog.objects.filter(action="placement.report_deadline_set").order_by("id")
    assert audits.count() == 2
    assert audits.last().metadata["previous_report_deadline"] == deadline.isoformat()
    assert audits.last().metadata["report_deadline"] == new_deadline.isoformat()
    student_notices = report_notices.filter(recipient=student).order_by("id")
    assert student_notices.count() == 2
    assert student_notices.last().title == "Final report deadline updated"

    # Once a report exists the deadline cannot change, but the same date is a no-op.
    student_client = logged_in_client("student")
    upload = upload_report(student_client, placement_id)
    assert upload.status_code == 201, upload.content
    response = coordinator_client.patch(
        url,
        {"report_deadline": (new_deadline + timedelta(days=1)).isoformat()},
        format="json",
    )
    assert response.status_code == 400
    assert "report_deadline" in response.json()
    placement.refresh_from_db()
    assert placement.report_deadline == new_deadline
    assert AuditLog.objects.filter(action="placement.report_deadline_set").count() == 2
    assert report_notices.filter(recipient=student).count() == 2
    response = coordinator_client.patch(
        url, {"report_deadline": new_deadline.isoformat()}, format="json"
    )
    assert response.status_code == 200
    assert AuditLog.objects.filter(action="placement.report_deadline_set").count() == 2


@pytest.mark.django_db
def test_final_report_upload_validation_on_time_and_download(
    student,
    other_student,
    coordinator,
    other_coordinator,
    advisor,
    supervisor,
    uil_admin,
    company,
    department,
):
    coordinator_client = logged_in_client("coordinator")
    second_coordinator = make_coordinator(department, "report_coord_second")
    inactive_coordinator = make_coordinator(department, "report_coord_inactive")
    from apps.accounts.models import User

    User.objects.filter(pk=inactive_coordinator.pk).update(is_active=False)
    created = make_advised_placement(
        company, student, coordinator_client, advisor_user=advisor
    )
    placement_id = created["placement_id"]
    today = timezone.localdate()
    deadline = today + timedelta(days=5)
    response = set_deadline(coordinator_client, placement_id, deadline)
    assert response.status_code == 200, response.content
    baseline_notifications = Notification.objects.count()
    student_client = logged_in_client("student")

    # Role and ownership guards.
    for username in ("advisor", "coordinator", "supervisor", "uil_admin"):
        response = upload_report(logged_in_client(username), placement_id)
        assert response.status_code == 403, username
    assert upload_report(APIClient(), placement_id).status_code == 403
    response = upload_report(logged_in_client("other_student"), placement_id)
    assert response.status_code == 404
    response = upload_report(student_client, 99999)
    assert response.status_code == 404

    # Placement state and deadline guards.
    Placement.objects.filter(pk=placement_id).update(status=Placement.Status.CANCELLED)
    response = upload_report(student_client, placement_id)
    assert response.status_code == 400
    assert "status" in response.json()
    Placement.objects.filter(pk=placement_id).update(status=Placement.Status.OFFICIAL)
    Placement.objects.filter(pk=placement_id).update(report_deadline=None)
    response = upload_report(student_client, placement_id)
    assert response.status_code == 400
    assert "report_deadline" in response.json()
    Placement.objects.filter(pk=placement_id).update(report_deadline=deadline)

    # File validation.
    token = fetch_csrf(student_client)
    response = student_client.post(
        f"/api/placements/{placement_id}/final-report/",
        {},
        format="multipart",
        HTTP_X_CSRFTOKEN=token,
    )
    assert response.status_code == 400
    assert "file" in response.json()
    invalid_files = [
        ("photo.png", PNG_BYTES, "image/png"),
        ("photo.jpg", JPEG_BYTES, "image/jpeg"),
        ("fake.pdf", PNG_BYTES, "application/pdf"),
        ("mismatch.pdf", PDF_BYTES, "image/png"),
        ("program.exe", b"MZ" + b"\x00" * 20, "application/octet-stream"),
        ("empty.pdf", b"", "application/pdf"),
    ]
    for filename, content, content_type in invalid_files:
        response = upload_report(
            student_client,
            placement_id,
            content,
            filename=filename,
            content_type=content_type,
        )
        assert response.status_code == 400, (filename, response.content)
        assert "file" in response.json(), (filename, response.content)
    with override_settings(MAX_UPLOAD_SIZE_MB=0.000001):
        response = upload_report(student_client, placement_id)
    assert response.status_code == 400
    assert "file" in response.json()
    assert FinalReport.objects.count() == 0
    assert Document.objects.filter(document_type=Document.DocumentType.FINAL_REPORT).count() == 0
    assert AuditLog.objects.filter(action="report.submitted").count() == 0
    assert Notification.objects.count() == baseline_notifications

    # Valid on-time upload.
    response = upload_report(student_client, placement_id)
    assert response.status_code == 201, response.content
    body = response.json()
    report_id = body["id"]
    document_id = body["document"]["id"]
    assert body["placement"] == placement_id
    assert body["student_number"] == student.student_profile.student_number
    assert body["student_name"] == student.full_name
    assert body["company_name"] == company.name
    assert body["is_late"] is False
    assert body["late_acknowledged_by"] is None
    assert body["late_acknowledged_by_name"] is None
    assert body["late_acknowledged_at"] is None
    assert body["submitted_at"] is not None
    assert body["submitted_local_date"] == today.isoformat()
    doc_body = body["document"]
    expected_sha = hashlib.sha256(PDF_BYTES).hexdigest()
    assert doc_body["document_type"] == "FINAL_REPORT"
    assert doc_body["placement"] == placement_id
    assert doc_body["application"] is None
    assert doc_body["original_filename"] == "final-report.pdf"
    assert doc_body["content_type"] == "application/pdf"
    assert doc_body["size_bytes"] == len(PDF_BYTES)
    assert doc_body["sha256"] == expected_sha
    assert doc_body["is_generated"] is False
    assert doc_body["is_late"] is False
    assert doc_body["uploaded_by"] == student.pk
    assert doc_body["uploaded_by_name"] == student.full_name
    assert doc_body["superseded_at"] is None
    assert doc_body["superseded_by"] is None
    assert doc_body["download_url"] == f"/api/documents/{document_id}/download/"

    report = FinalReport.objects.get(pk=report_id)
    document = Document.objects.get(pk=document_id)
    assert report.placement_id == placement_id
    assert report.document_id == document_id
    assert report.is_late is False
    assert report.late_acknowledged_by is None
    assert report.late_acknowledged_at is None
    assert document.document_type == Document.DocumentType.FINAL_REPORT
    assert document.placement_id == placement_id
    assert document.application_id is None
    assert document.uploaded_by_id == student.pk
    assert document.is_late is False
    assert document.sha256 == expected_sha
    assert document.file.name.startswith("documents/")
    assert document.file.name.endswith(".pdf")
    assert "final-report" not in document.file.name
    assert document.file.storage.exists(document.file.name)

    audit = AuditLog.objects.get(action="report.submitted", entity_id=str(report_id))
    assert audit.actor_id == student.pk
    assert audit.metadata["report_id"] == report_id
    assert audit.metadata["placement_id"] == placement_id
    assert audit.metadata["document_id"] == document_id
    assert audit.metadata["original_filename"] == "final-report.pdf"
    assert audit.metadata["content_type"] == "application/pdf"
    assert audit.metadata["size_bytes"] == len(PDF_BYTES)
    assert audit.metadata["sha256"] == expected_sha
    assert audit.metadata["report_deadline"] == deadline.isoformat()
    assert audit.metadata["submission_local_date"] == today.isoformat()
    assert audit.metadata["is_late"] is False
    assert audit.metadata["superseded_document_ids"] == []
    assert audit.metadata["resubmission"] is False
    assert audit.metadata["previous"] is None
    assert audit.metadata["acknowledgement_reset"] is False
    assert audit.metadata["notified_user_ids"] == [
        advisor.pk,
        coordinator.pk,
        second_coordinator.pk,
    ]

    submission_notices = Notification.objects.filter(
        category=Notification.Category.REPORT,
        title="Final report submitted",
    )
    assert submission_notices.count() == 3
    assert set(submission_notices.values_list("recipient_id", flat=True)) == {
        advisor.pk,
        coordinator.pk,
        second_coordinator.pk,
    }
    for notice in submission_notices:
        assert student.student_profile.student_number in notice.message
        assert company.name in notice.message
        assert "on time" in notice.message
    report_notices = Notification.objects.filter(category=Notification.Category.REPORT)
    assert not report_notices.filter(recipient=inactive_coordinator).exists()
    assert not report_notices.filter(recipient=other_coordinator).exists()
    assert report_notices.filter(recipient=student).count() == 1
    assert not report_notices.filter(recipient=supervisor).exists()

    # Protected download scoping.
    download_url = doc_body["download_url"]
    for username in ("student", "coordinator", "advisor", "uil_admin"):
        response = logged_in_client(username).get(download_url)
        assert response.status_code == 200, username
        assert _response_bytes(response) == PDF_BYTES
    for username in ("other_coordinator", "other_student"):
        assert logged_in_client(username).get(download_url).status_code == 404, username
    assert logged_in_client("supervisor").get(download_url).status_code == 404
    assert APIClient().get(download_url).status_code == 403

    # Final report update/delete endpoints do not exist.
    assert student_client.get("/api/final-reports/").json()["results"][0]["id"] == report_id
    assert student_client.get(f"/api/final-reports/{report_id}/").status_code == 200
    assert student_client.patch(
        f"/api/final-reports/{report_id}/", {"is_late": True}, format="json"
    ).status_code == 405
    assert student_client.delete(f"/api/final-reports/{report_id}/").status_code == 405


@pytest.mark.django_db
def test_late_report_acknowledgement_and_resubmission(
    student,
    coordinator,
    other_coordinator,
    advisor,
    supervisor,
    uil_admin,
    company,
    program,
):
    coordinator_client = logged_in_client("coordinator")
    created = make_advised_placement(
        company, student, coordinator_client, advisor_user=advisor
    )
    placement_id = created["placement_id"]
    today = timezone.localdate()
    deadline = today - timedelta(days=1)
    response = set_deadline(coordinator_client, placement_id, deadline)
    assert response.status_code == 200, response.content
    student_client = logged_in_client("student")

    response = upload_report(student_client, placement_id)
    assert response.status_code == 201, response.content
    body = response.json()
    report_id = body["id"]
    first_document_id = body["document"]["id"]
    assert body["is_late"] is True
    assert body["document"]["is_late"] is True
    assert body["submitted_local_date"] == today.isoformat()
    late_audit = AuditLog.objects.get(action="report.submitted", entity_id=str(report_id))
    assert late_audit.metadata["is_late"] is True
    assert late_audit.metadata["report_deadline"] == deadline.isoformat()
    late_notices = Notification.objects.filter(
        category=Notification.Category.REPORT,
        title="Late final report submitted",
    )
    assert late_notices.count() == 2
    assert set(late_notices.values_list("recipient_id", flat=True)) == {
        advisor.pk,
        coordinator.pk,
    }
    for notice in late_notices:
        assert "acknowledgement" in notice.message
    assert Notification.objects.filter(
        recipient=student, category=Notification.Category.REPORT
    ).count() == 1

    ack_url = f"/api/final-reports/{report_id}/acknowledge-late/"
    for username in ("student", "advisor", "supervisor", "uil_admin"):
        response = logged_in_client(username).post(ack_url, {}, format="json")
        assert response.status_code == 403, username
    assert APIClient().post(ack_url, {}, format="json").status_code == 403
    assert logged_in_client("other_coordinator").post(ack_url, {}, format="json").status_code == 404
    assert coordinator_client.post(
        "/api/final-reports/99999/acknowledge-late/", {}, format="json"
    ).status_code == 404
    response = coordinator_client.post(ack_url, {"note": "x" * 2001}, format="json")
    assert response.status_code == 400
    assert "note" in response.json()
    assert not AuditLog.objects.filter(action="report.late_acknowledged").exists()

    response = coordinator_client.post(
        ack_url, {"note": "  Medical emergency documented.  "}, format="json"
    )
    assert response.status_code == 200, response.content
    ack_body = response.json()
    assert ack_body["late_acknowledged_by"] == coordinator.pk
    assert ack_body["late_acknowledged_by_name"] == coordinator.full_name
    assert ack_body["late_acknowledged_at"] is not None
    report = FinalReport.objects.get(pk=report_id)
    assert report.late_acknowledged_by_id == coordinator.pk
    assert report.late_acknowledged_at is not None
    ack_audit = AuditLog.objects.get(
        action="report.late_acknowledged", entity_id=str(report_id)
    )
    assert ack_audit.actor_id == coordinator.pk
    assert ack_audit.metadata["note"] == "Medical emergency documented."
    assert ack_audit.metadata["report_id"] == report_id
    assert ack_audit.metadata["placement_id"] == placement_id
    assert ack_audit.metadata["document_id"] == first_document_id
    assert ack_audit.metadata["acknowledged_by_user_id"] == coordinator.pk
    report_notices = Notification.objects.filter(category=Notification.Category.REPORT)
    student_notice = report_notices.filter(recipient=student).latest("id")
    assert student_notice.title == "Late final report acknowledged"
    assert "Medical emergency documented." in student_notice.message
    assert report_notices.filter(recipient=student).count() == 2

    response = coordinator_client.post(ack_url, {}, format="json")
    assert response.status_code == 400
    assert "late_acknowledged_at" in response.json()
    assert AuditLog.objects.filter(action="report.late_acknowledged").count() == 1

    # Resubmission supersedes the old PDF, resets acknowledgement and notifies again.
    response = upload_report(student_client, placement_id)
    assert response.status_code == 201, response.content
    resubmitted = response.json()
    assert resubmitted["id"] == report_id
    second_document_id = resubmitted["document"]["id"]
    assert second_document_id != first_document_id
    assert resubmitted["is_late"] is True
    assert resubmitted["late_acknowledged_by"] is None
    assert resubmitted["late_acknowledged_at"] is None
    report.refresh_from_db()
    assert report.document_id == second_document_id
    assert report.late_acknowledged_by_id is None
    assert report.late_acknowledged_at is None
    old_document = Document.objects.get(pk=first_document_id)
    new_document = Document.objects.get(pk=second_document_id)
    assert old_document.superseded_at is not None
    assert old_document.superseded_by_id == second_document_id
    assert old_document.is_late is True
    assert new_document.superseded_at is None
    assert new_document.is_late is True
    resubmit_audit = AuditLog.objects.filter(
        action="report.submitted", entity_id=str(report_id)
    ).latest("id")
    assert resubmit_audit.metadata["resubmission"] is True
    assert resubmit_audit.metadata["superseded_document_ids"] == [first_document_id]
    assert resubmit_audit.metadata["acknowledgement_reset"] is True
    assert resubmit_audit.metadata["previous"]["acknowledged"] is True
    assert resubmit_audit.metadata["previous"]["is_late"] is True
    assert resubmit_audit.metadata["previous"]["submitted_at"] is not None
    assert Notification.objects.filter(
        category=Notification.Category.REPORT,
        title="Late final report submitted",
    ).count() == 4
    assert report_notices.filter(recipient=student).count() == 2

    # Both the superseded and the current PDF stay downloadable under existing scoping.
    for document_id in (first_document_id, second_document_id):
        response = student_client.get(f"/api/documents/{document_id}/download/")
        assert response.status_code == 200, document_id
        assert _response_bytes(response) == PDF_BYTES

    # Acknowledgements can be recorded again after replacement.
    response = coordinator_client.post(ack_url, {}, format="json")
    assert response.status_code == 200, response.content
    assert response.json()["late_acknowledged_by"] == coordinator.pk
    assert AuditLog.objects.filter(action="report.late_acknowledged").count() == 2
    assert report_notices.filter(recipient=student).count() == 3

    # On-time report: acknowledgement rejected and filters work.
    student2, _ = make_student(
        program,
        username="ontime_report_student",
        student_number="AMU/8801/13",
    )
    created2 = make_advised_placement(
        company, student2, coordinator_client, title="On Time Intern"
    )
    placement2_id = created2["placement_id"]
    response = set_deadline(
        coordinator_client, placement2_id, today + timedelta(days=2)
    )
    assert response.status_code == 200, response.content
    response = upload_report(logged_in_client("ontime_report_student"), placement2_id)
    assert response.status_code == 201, response.content
    on_time_report_id = response.json()["id"]
    assert response.json()["is_late"] is False
    response = coordinator_client.post(
        f"/api/final-reports/{on_time_report_id}/acknowledge-late/",
        {},
        format="json",
    )
    assert response.status_code == 400
    assert "is_late" in response.json()
    assert FinalReport.objects.get(pk=on_time_report_id).late_acknowledged_at is None
    assert AuditLog.objects.filter(action="report.late_acknowledged").count() == 2

    list_url = "/api/final-reports/"

    def ids(query=""):
        response = coordinator_client.get(f"{list_url}?{query}" if query else list_url)
        assert response.status_code == 200, response.content
        return [row["id"] for row in response.json()["results"]]

    assert set(ids()) == {report_id, on_time_report_id}
    assert ids("is_late=true") == [report_id]
    assert ids("is_late=false") == [on_time_report_id]
    assert ids("acknowledged=true") == [report_id]
    assert ids("acknowledged=false") == [on_time_report_id]
    assert ids(f"placement={placement_id}") == [report_id]
    assert ids("placement=99999") == []
    for query, field in (
        ("placement=abc", "placement"),
        ("is_late=maybe", "is_late"),
        ("acknowledged=maybe", "acknowledged"),
    ):
        response = coordinator_client.get(f"{list_url}?{query}")
        assert response.status_code == 400, query
        assert field in response.json()


@pytest.mark.django_db
def test_final_report_timezone_lateness_boundary(
    student, coordinator, advisor, company
):
    coordinator_client = logged_in_client("coordinator")
    created = make_advised_placement(
        company, student, coordinator_client, advisor_user=advisor
    )
    placement_id = created["placement_id"]
    today = timezone.localdate()
    response = set_deadline(coordinator_client, placement_id, today)
    assert response.status_code == 200, response.content

    addis = ZoneInfo("Africa/Addis_Ababa")
    on_time_local = datetime.combine(today, dt_time(23, 30), tzinfo=addis)
    on_time_utc = on_time_local.astimezone(UTC)
    tomorrow = today + timedelta(days=1)
    late_local = datetime.combine(tomorrow, dt_time(0, 30), tzinfo=addis)
    late_utc = late_local.astimezone(UTC)
    assert on_time_utc.date() == today
    assert late_utc.date() == today

    client = APIClient()
    client.force_authenticate(user=student)
    with patch("django.utils.timezone.now", return_value=on_time_utc):
        response = upload_report(client, placement_id)
    assert response.status_code == 201, response.content
    first = response.json()
    assert first["is_late"] is False
    assert first["document"]["is_late"] is False
    assert first["submitted_local_date"] == today.isoformat()
    first_document_id = first["document"]["id"]
    audit = AuditLog.objects.get(action="report.submitted", entity_id=str(first["id"]))
    assert audit.metadata["is_late"] is False
    assert audit.metadata["submission_local_date"] == today.isoformat()

    with patch("django.utils.timezone.now", return_value=late_utc):
        response = upload_report(client, placement_id)
    assert response.status_code == 201, response.content
    second = response.json()
    assert second["is_late"] is True
    assert second["document"]["is_late"] is True
    assert second["submitted_local_date"] == tomorrow.isoformat()
    assert second["document"]["id"] != first_document_id
    audits = AuditLog.objects.filter(
        action="report.submitted", entity_id=str(second["id"])
    ).order_by("id")
    assert audits.count() == 2
    assert audits.last().metadata["is_late"] is True
    assert audits.last().metadata["submission_local_date"] == tomorrow.isoformat()
    old_document = Document.objects.get(pk=first_document_id)
    assert old_document.is_late is False
    assert old_document.superseded_at is not None
    assert old_document.superseded_by_id == second["document"]["id"]
    assert Notification.objects.filter(
        category=Notification.Category.REPORT,
        title="Final report submitted",
    ).count() == 2
    assert Notification.objects.filter(
        category=Notification.Category.REPORT,
        title="Late final report submitted",
    ).count() == 2


@pytest.mark.django_db
def test_final_report_visibility_filters_and_reassignment(
    student,
    other_student,
    coordinator,
    other_coordinator,
    advisor,
    other_advisor,
    supervisor,
    other_supervisor,
    uil_admin,
    company,
    second_company,
    department,
):
    coordinator_client = logged_in_client("coordinator")
    other_coordinator_client = logged_in_client("other_coordinator")
    first = make_advised_placement(
        company, student, coordinator_client, advisor_user=advisor
    )
    first_placement_id = first["placement_id"]
    today = timezone.localdate()
    response = set_deadline(
        coordinator_client, first_placement_id, today - timedelta(days=1)
    )
    assert response.status_code == 200
    response = upload_report(logged_in_client("student"), first_placement_id)
    assert response.status_code == 201, response.content
    first_report_id = response.json()["id"]
    other = make_advised_placement(
        second_company,
        other_student,
        other_coordinator_client,
        advisor_user=other_advisor,
        title="Other Report Intern",
    )
    other_placement_id = other["placement_id"]
    response = set_deadline(
        other_coordinator_client, other_placement_id, today + timedelta(days=3)
    )
    assert response.status_code == 200
    response = upload_report(
        logged_in_client("other_student"), other_placement_id
    )
    assert response.status_code == 201, response.content
    other_report_id = response.json()["id"]
    response = coordinator_client.post(
        f"/api/final-reports/{first_report_id}/acknowledge-late/",
        {"note": "Reviewed."},
        format="json",
    )
    assert response.status_code == 200, response.content

    list_url = "/api/final-reports/"

    def ids(client, query=""):
        response = client.get(f"{list_url}?{query}" if query else list_url)
        assert response.status_code == 200, response.content
        return [row["id"] for row in response.json()["results"]]

    assert ids(logged_in_client("student")) == [first_report_id]
    assert ids(logged_in_client("other_student")) == [other_report_id]
    assert ids(logged_in_client("advisor")) == [first_report_id]
    assert ids(logged_in_client("other_advisor")) == [other_report_id]
    assert ids(coordinator_client) == [first_report_id]
    assert ids(other_coordinator_client) == [other_report_id]
    assert set(ids(logged_in_client("uil_admin"))) == {
        first_report_id,
        other_report_id,
    }

    assert logged_in_client("student").get(
        f"{list_url}{other_report_id}/"
    ).status_code == 404
    assert logged_in_client("other_student").get(
        f"{list_url}{first_report_id}/"
    ).status_code == 404
    assert logged_in_client("advisor").get(
        f"{list_url}{other_report_id}/"
    ).status_code == 404
    assert logged_in_client("other_advisor").get(
        f"{list_url}{first_report_id}/"
    ).status_code == 404
    assert coordinator_client.get(f"{list_url}{other_report_id}/").status_code == 404
    assert other_coordinator_client.get(f"{list_url}{first_report_id}/").status_code == 404
    assert logged_in_client("uil_admin").get(f"{list_url}{first_report_id}/").status_code == 200
    assert logged_in_client("uil_admin").get(f"{list_url}{other_report_id}/").status_code == 200
    assert logged_in_client("uil_admin").get(f"{list_url}99999/").status_code == 404

    for username in ("supervisor", "other_supervisor"):
        client = logged_in_client(username)
        assert client.get(list_url).status_code == 403, username
        assert client.get(f"{list_url}{first_report_id}/").status_code == 403, username
    assert APIClient().get(list_url).status_code == 403
    assert APIClient().get(f"{list_url}{first_report_id}/").status_code == 403

    # Filters on UIL Admin scope.
    uil_client = logged_in_client("uil_admin")
    assert ids(uil_client, f"placement={first_placement_id}") == [first_report_id]
    assert ids(uil_client, "is_late=true") == [first_report_id]
    assert ids(uil_client, "is_late=false") == [other_report_id]
    assert ids(uil_client, "acknowledged=true") == [first_report_id]
    assert ids(uil_client, "acknowledged=false") == [other_report_id]
    assert ids(uil_client, "placement=99999") == []
    for query, field in (
        ("placement=abc", "placement"),
        ("is_late=maybe", "is_late"),
        ("acknowledged=maybe", "acknowledged"),
    ):
        response = uil_client.get(f"{list_url}?{query}")
        assert response.status_code == 400, query
        assert field in response.json()

    # Historical advisor retains read access after reassignment.
    new_advisor, _ = make_advisor(department, "report_new_advisor")
    response = assign_advisor(
        coordinator_client, first_placement_id, new_advisor, reason="Handover."
    )
    assert response.status_code == 200, response.content
    new_advisor_client = logged_in_client("report_new_advisor")
    assert ids(new_advisor_client) == [first_report_id]
    assert new_advisor_client.get(f"{list_url}{first_report_id}/").status_code == 200
    assert ids(logged_in_client("advisor")) == [first_report_id]
