"""Document storage, PDF request-letter template, download scoping and constraints (NFR-08)."""

import re
from datetime import date

import pytest
from django.db import IntegrityError, transaction
from rest_framework.test import APIClient

from apps.applications.models import Application
from apps.applications.tests.helpers import (
    PDF_BYTES,
    approved_application,
    create_application,
    logged_in_client,
    make_position,
    upload_acceptance_letter,
)
from apps.documents.models import Document, document_upload_path
from apps.documents.pdf import PLACEHOLDER_BANNER, build_request_letter_pdf
from apps.placements.models import Placement


def _download(client, document_id):
    return client.get(f"/api/documents/{document_id}/download/")


def _response_bytes(response):
    return b"".join(response.streaming_content)


def _document(**overrides):
    data = {
        "document_type": Document.DocumentType.ACCEPTANCE_LETTER,
        "original_filename": "evidence.pdf",
        "file": "documents/2027/01/evidence.pdf",
        "content_type": "application/pdf",
        "size_bytes": 10,
        "sha256": "a" * 64,
    }
    data.update(overrides)
    return Document(**data)


# ---------------------------------------------------------------------------
# Request-letter PDF template
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_request_letter_pdf_template_contains_details_and_dual_dates(
    student, company, program, department
):
    position = make_position(company)
    application = create_application(student, position, Application.Status.APPROVED)

    pdf = build_request_letter_pdf(application, generated_on=date(2026, 12, 27))
    assert pdf.startswith(b"%PDF-")
    assert pdf.rstrip().endswith(b"%%EOF")
    assert len(pdf) > 2000

    expected_tokens = [
        b"ARBA MINCH UNIVERSITY",
        b"Faculty of Computing and Software Engineering",
        PLACEHOLDER_BANNER.encode()[:30],
        b"PLACEHOLDER TEMPLATE",
        b"27 December 2026 G.C.",
        b"18 Tahsas 2019 E.C.",
        company.name.encode(),
        b"Student One",
        b"AMU/1234/13",
        b"Backend Intern",
        b"Application #",
        b"Name and signature to be completed",
        b"official letterhead",
        program.name.encode(),
        program.code.encode(),
        department.name.encode(),
        department.code.encode(),
    ]
    for token in expected_tokens:
        assert token in pdf, token

    # Markup characters in names are XML-escaped before rendering: the PDF still builds
    # cleanly and does not emit raw paragraph markup as literal tags.
    student.full_name = "A & B <Test>"
    student.save(update_fields=["full_name"])
    company.name = "X & Y <Corp>"
    company.save(update_fields=["name"])
    application = (
        Application.objects.select_related(
            "student__user",
            "student__program__department",
            "position__company",
        )
        .get(pk=application.pk)
    )
    escaped_pdf = build_request_letter_pdf(application, generated_on=date(2026, 12, 27))
    assert escaped_pdf.startswith(b"%PDF-")
    assert escaped_pdf.rstrip().endswith(b"%%EOF")
    assert len(escaped_pdf) > 2000


# ---------------------------------------------------------------------------
# Download scoping and headers
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_document_download_permissions_and_headers(
    student,
    other_student,
    coordinator,
    other_coordinator,
    uil_admin,
    advisor,
    supervisor,
    company,
):
    coordinator_client = logged_in_client("coordinator")
    _, application_id, student_client = approved_application(
        company, student, coordinator_client
    )
    request_letter = Document.objects.get(
        application_id=application_id,
        document_type=Document.DocumentType.REQUEST_LETTER,
    )
    upload = upload_acceptance_letter(student_client, application_id)
    assert upload.status_code == 201
    acceptance = Document.objects.get(pk=upload.json()["id"])

    # Owning student downloads their acceptance letter as an attachment.
    response = _download(student_client, acceptance.pk)
    assert response.status_code == 200
    assert response["Content-Type"] == "application/pdf"
    assert "attachment" in response["Content-Disposition"]
    assert "acceptance.pdf" in response["Content-Disposition"]
    assert response["X-Content-Type-Options"] == "nosniff"
    assert response["Cache-Control"] == "private, no-store"
    assert _response_bytes(response) == PDF_BYTES

    # Coordinator (own department), the owning student, and UIL can download the request
    # letter; the generated PDF bytes are served unchanged.
    with request_letter.file.open("rb") as stored:
        stored_pdf = stored.read()
    assert stored_pdf.startswith(b"%PDF-")
    for client in (coordinator_client, student_client, logged_in_client("uil_admin")):
        response = _download(client, request_letter.pk)
        assert response.status_code == 200
        assert "internship-request-letter" in response["Content-Disposition"]
        assert response["X-Content-Type-Options"] == "nosniff"
        assert _response_bytes(response) == stored_pdf

    # Out-of-scope readers get 404 for both document types.
    for document_id in (acceptance.pk, request_letter.pk):
        assert _download(logged_in_client("other_student"), document_id).status_code == 404
        assert _download(
            logged_in_client("other_coordinator"), document_id
        ).status_code == 404
        assert _download(logged_in_client("advisor"), document_id).status_code == 404
        assert _download(logged_in_client("supervisor"), document_id).status_code == 404

    # Unauthenticated callers are rejected; unknown ids are 404 for UIL.
    assert APIClient().get(f"/api/documents/{acceptance.pk}/download/").status_code == 403
    assert _download(logged_in_client("uil_admin"), 99999).status_code == 404

    # Stored documents are never exposed through a static media URL.
    stored_name = acceptance.file.name
    assert stored_name.startswith("documents/")
    assert f"/media/{stored_name}" not in (response.get("Content-Location") or "")
    media_attempt = logged_in_client("uil_admin").get(f"/media/{stored_name}")
    assert media_attempt.status_code == 404
    assert "Acceptance" not in stored_name


@pytest.mark.django_db
def test_document_download_missing_stored_file_returns_404(student, coordinator, company):
    coordinator_client = logged_in_client("coordinator")
    _, application_id, _ = approved_application(company, student, coordinator_client)
    request_letter = Document.objects.get(
        application_id=application_id,
        document_type=Document.DocumentType.REQUEST_LETTER,
    )
    request_letter.file.delete(save=False)
    response = _download(coordinator_client, request_letter.pk)
    assert response.status_code == 404
    assert "missing" in response.json()["detail"].lower()


# ---------------------------------------------------------------------------
# Storage path and model constraints
# ---------------------------------------------------------------------------


def test_document_upload_path_is_randomized_and_whitelisted():
    first = document_upload_path(None, "My Report.PDF")
    second = document_upload_path(None, "My Report.PDF")
    pattern = r"^documents/\d{4}/\d{2}/[0-9a-f]{32}\.pdf$"
    assert re.match(pattern, first), first
    assert re.match(pattern, second), second
    assert first != second
    assert "My" not in first and "Report" not in first
    assert document_upload_path(None, "payload.exe").endswith(".bin")
    assert document_upload_path(None, "photo.JPG").endswith(".jpg")
    assert document_upload_path(None, "scan.jpeg").endswith(".jpeg")
    assert document_upload_path(None, "image.png").endswith(".png")


@pytest.mark.django_db
def test_document_owner_check_constraints(student, company):
    position = make_position(company)
    application = create_application(student, position, Application.Status.APPROVED)
    placement = Placement.objects.create(
        application=application,
        start_date=date(2027, 1, 4),
        end_date=date(2027, 3, 26),
    )

    # REQUEST_LETTER requires a generated application-linked document.
    with pytest.raises(IntegrityError), transaction.atomic():
        _document(document_type=Document.DocumentType.REQUEST_LETTER, is_generated=True).save()
    with pytest.raises(IntegrityError), transaction.atomic():
        _document(
            document_type=Document.DocumentType.REQUEST_LETTER,
            application=application,
            is_generated=False,
        ).save()
    with pytest.raises(IntegrityError), transaction.atomic():
        _document(
            document_type=Document.DocumentType.REQUEST_LETTER,
            application=application,
            placement=placement,
            is_generated=True,
        ).save()
    request_letter = _document(
        document_type=Document.DocumentType.REQUEST_LETTER,
        application=application,
        is_generated=True,
    )
    request_letter.save()

    # ACCEPTANCE_LETTER is application-linked only.
    with pytest.raises(IntegrityError), transaction.atomic():
        _document().save()
    with pytest.raises(IntegrityError), transaction.atomic():
        _document(application=application, placement=placement).save()
    _document(application=application).save()

    # Placement-linked types require a placement.
    for document_type in (
        Document.DocumentType.FINAL_REPORT,
        Document.DocumentType.COMPLETION_CERTIFICATE,
    ):
        with pytest.raises(IntegrityError), transaction.atomic():
            _document(document_type=document_type, application=application).save()
        with pytest.raises(IntegrityError), transaction.atomic():
            _document(document_type=document_type).save()
        _document(document_type=document_type, placement=placement).save()

    # Unknown document types are rejected by the database.
    with pytest.raises(IntegrityError), transaction.atomic():
        Document.objects.filter(pk=request_letter.pk).update(document_type="PASSPORT")
