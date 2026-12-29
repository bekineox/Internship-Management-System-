"""Final grade workflow, placement completion, certificate issuance and scoping
(FR-19, FR-20, C-07, C-08, A-03, A-08, A-43, A-44)."""

import hashlib
import re
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.test import APIClient

from apps.applications.models import Application
from apps.applications.tests.helpers import PDF_BYTES, logged_in_client, make_position, make_student
from apps.audit.models import AuditLog
from apps.common.ethiopian_date import format_ethiopian_date, format_gregorian_date
from apps.defenses.models import Defense
from apps.documents.models import CompletionCertificate, Document
from apps.documents.pdf import (
    CERTIFICATE_PLACEHOLDER_BANNER,
    build_completion_certificate_pdf,
)
from apps.documents.services import create_document, issue_completion_certificate
from apps.evaluations.models import SupervisorEvaluation
from apps.grading.models import FinalGrade
from apps.notifications.models import Notification
from apps.placements.models import AdvisorAssignment, Placement
from apps.reports.models import FinalReport

START_DATE = date(2026, 1, 5)
END_DATE = date(2026, 3, 30)
CERT_PREFIX = f"AMU-IMS-CERT-{timezone.localdate().year}-"


def _make_placement(
    company,
    program,
    coordinator,
    advisor=None,
    *,
    suffix="1",
    student_user=None,
    **placement_overrides,
):
    if student_user is None:
        student_user, student = make_student(
            program,
            username=f"grade_student_{suffix}",
            student_number=f"AMU/G{suffix}/13",
        )
    else:
        student = student_user.student_profile
    position = make_position(company, title=f"Intern {suffix}", slots=10)
    application = Application.objects.create(
        student=student,
        position=position,
        status=Application.Status.PLACED,
    )
    now = timezone.now()
    data = {
        "start_date": START_DATE,
        "end_date": END_DATE,
        "status": Placement.Status.OFFICIAL,
        "verified_by": coordinator,
        "verified_at": now,
    }
    data.update(placement_overrides)
    placement = Placement.objects.create(application=application, **data)
    if advisor is not None:
        AdvisorAssignment.objects.create(
            placement=placement,
            advisor=advisor.advisor_profile,
            assigned_by=coordinator,
            assigned_at=now,
            is_active=True,
        )
    return placement, student_user, position


def _provisional(client, placement_id, **overrides):
    payload = {
        "letter_grade": "B+",
        "numeric_score": "82.5",
        "remarks": "  Good progress  ",
        "provisional_reason": "  Evaluation missing  ",
    }
    payload.update(overrides)
    return client.post(
        f"/api/placements/{placement_id}/final-grade/provisional/",
        payload,
        format="json",
    )


def _propose(client, placement_id, **overrides):
    payload = {
        "letter_grade": "A",
        "numeric_score": "91.5",
        "remarks": "  Strong performance  ",
    }
    payload.update(overrides)
    return client.post(
        f"/api/placements/{placement_id}/final-grade/propose/",
        payload,
        format="json",
    )


def _finalize(client, placement_id):
    return client.post(
        f"/api/placements/{placement_id}/final-grade/finalize/", {}, format="json"
    )


def _submitted_evaluation(placement, supervisor, **overrides):
    now = timezone.now()
    data = {
        "placement": placement,
        "supervisor": supervisor.supervisor_profile,
        "status": SupervisorEvaluation.Status.SUBMITTED,
        "evaluation_date": timezone.localdate(),
        "submitted_at": now,
        "comments": "Good work.",
    }
    data.update(overrides)
    return SupervisorEvaluation.objects.create(**data)


def _report(placement, student_user, *, is_late=False, acknowledged=False):
    document = create_document(
        document_type=Document.DocumentType.FINAL_REPORT,
        data=PDF_BYTES,
        filename="final-report.pdf",
        content_type="application/pdf",
        uploaded_by=student_user,
        placement=placement,
    )
    now = timezone.now()
    return FinalReport.objects.create(
        placement=placement,
        document=document,
        submitted_at=now,
        is_late=is_late,
        late_acknowledged_at=now if acknowledged else None,
        late_acknowledged_by=student_user if acknowledged else None,
    )


def _defense(placement, coordinator, *, outcome="PASSED", scheduled_at=None):
    return Defense.objects.create(
        placement=placement,
        scheduled_at=scheduled_at or timezone.now(),
        venue="Block B Hall 201",
        status=Defense.Status.COMPLETED,
        outcome=outcome,
        scheduled_by=coordinator,
    )


def _ready_placement(
    company,
    program,
    coordinator,
    advisor,
    supervisor,
    *,
    suffix="1",
    report_kwargs=None,
    with_defense=True,
):
    placement, student_user, position = _make_placement(
        company, program, coordinator, advisor, suffix=suffix
    )
    if supervisor is not None:
        _submitted_evaluation(placement, supervisor)
    _report(placement, student_user, **(report_kwargs or {}))
    if with_defense:
        _defense(placement, coordinator)
    return placement, student_user, position


def _download(client, document_id):
    return client.get(f"/api/documents/{document_id}/download/")


def _response_bytes(response):
    return b"".join(response.streaming_content)


# ---------------------------------------------------------------------------
# Provisional grade
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_provisional_grade_workflow_audit_and_notifications(
    company, program, coordinator, advisor
):
    placement, student_user, _ = _make_placement(
        company, program, coordinator, advisor, suffix="1"
    )
    coordinator_client = logged_in_client("coordinator")
    advisor_client = logged_in_client("advisor")
    url = f"/api/placements/{placement.pk}/final-grade/provisional/"

    response = coordinator_client.post(
        url,
        {
            "letter_grade": "  B+  ",
            "numeric_score": "82.5",
            "remarks": "  Good progress  ",
            "provisional_reason": "  Evaluation missing  ",
        },
        format="json",
    )
    assert response.status_code == 200, response.content
    body = response.json()
    assert body["placement"] == placement.pk
    assert body["placement_status"] == Placement.Status.OFFICIAL
    assert body["student"]["student_number"] == student_user.student_profile.student_number
    assert body["status"] == FinalGrade.Status.PROVISIONAL
    assert body["letter_grade"] == "B+"
    assert body["numeric_score"] == "82.50"
    assert body["provisional_reason"] == "Evaluation missing"
    assert body["remarks"] == "Good progress"
    assert body["entered_by"] == coordinator.pk
    assert body["entered_by_name"] == coordinator.full_name
    assert body["finalized_by"] is None
    assert body["finalized_by_name"] is None
    assert body["finalized_at"] is None
    assert body["completion_certificate"] is None

    grade = FinalGrade.objects.get(pk=placement.pk)
    assert grade.status == FinalGrade.Status.PROVISIONAL
    assert grade.numeric_score == Decimal("82.50")
    placement.refresh_from_db()
    assert placement.status == Placement.Status.OFFICIAL
    assert not CompletionCertificate.objects.exists()
    assert not Document.objects.filter(
        document_type=Document.DocumentType.COMPLETION_CERTIFICATE
    ).exists()

    audit = AuditLog.objects.get(
        action="grade.provisional_entered", entity_id=str(placement.pk)
    )
    assert audit.actor_id == coordinator.pk
    assert audit.metadata["status_from"] is None
    assert audit.metadata["status_to"] == FinalGrade.Status.PROVISIONAL
    assert audit.metadata["provisional_reason"] == "Evaluation missing"
    assert audit.metadata["previous"] is None

    notices = Notification.objects.filter(
        category=Notification.Category.GRADE, title="Provisional grade recorded"
    )
    assert {notice.recipient_id for notice in notices} == {
        student_user.pk,
        advisor.pk,
    }
    assert all("PROVISIONAL" in notice.message for notice in notices)
    assert not AuditLog.objects.filter(action="certificate.issued").exists()

    # The active advisor may replace the provisional grade; coordinator is notified.
    response = advisor_client.post(
        url,
        {
            "letter_grade": "B",
            "numeric_score": "80",
            "remarks": "",
            "provisional_reason": "  Waiting for supervisor form  ",
        },
        format="json",
    )
    assert response.status_code == 200, response.content
    body = response.json()
    assert body["letter_grade"] == "B"
    assert body["numeric_score"] == "80.00"
    assert body["provisional_reason"] == "Waiting for supervisor form"
    assert body["entered_by"] == advisor.pk
    grade.refresh_from_db()
    assert grade.letter_grade == "B"
    audits = AuditLog.objects.filter(
        action="grade.provisional_entered", entity_id=str(placement.pk)
    ).order_by("id")
    assert audits.count() == 2
    second_audit = audits.last()
    assert second_audit.actor_id == advisor.pk
    assert second_audit.metadata["previous"]["letter_grade"] == "B+"
    assert second_audit.metadata["status_from"] == FinalGrade.Status.PROVISIONAL
    notices = Notification.objects.filter(
        category=Notification.Category.GRADE, title="Provisional grade recorded"
    ).order_by("id")
    assert notices.count() == 4
    assert {notice.recipient_id for notice in notices[2:]} == {
        student_user.pk,
        coordinator.pk,
    }
    assert placement.status == Placement.Status.OFFICIAL


@pytest.mark.django_db
def test_provisional_grade_permissions_validation_and_guards(
    company,
    program,
    coordinator,
    other_coordinator,
    advisor,
    other_advisor,
    supervisor,
    uil_admin,
):
    placement, student_user, _ = _make_placement(
        company, program, coordinator, advisor, suffix="1"
    )
    student_client = logged_in_client(student_user.username)
    coordinator_client = logged_in_client("coordinator")
    advisor_client = logged_in_client("advisor")

    url = f"/api/placements/{placement.pk}/final-grade/provisional/"
    payload = {"letter_grade": "B", "provisional_reason": "Missing form"}
    for client in (
        student_client,
        logged_in_client("supervisor"),
        logged_in_client("uil_admin"),
    ):
        assert client.post(url, payload, format="json").status_code == 403
    assert (
        logged_in_client("other_coordinator")
        .post(url, payload, format="json")
        .status_code
        == 404
    )
    assert (
        logged_in_client("other_advisor")
        .post(url, payload, format="json")
        .status_code
        == 404
    )
    assert (
        coordinator_client.post(
            "/api/placements/99999/final-grade/provisional/", payload, format="json"
        ).status_code
        == 404
    )

    base = {"letter_grade": "B+", "provisional_reason": "Missing form"}
    invalid_cases = [
        ({**base, "provisional_reason": None}, "provisional_reason"),
        ({**base, "provisional_reason": "   "}, "provisional_reason"),
        ({**base, "provisional_reason": "x" * 2001}, "provisional_reason"),
        ({**base, "letter_grade": ""}, "letter_grade"),
        ({**base, "letter_grade": "      "}, "letter_grade"),
        ({**base, "letter_grade": "ABCDEF"}, "letter_grade"),
        ({**base, "numeric_score": "100.01"}, "numeric_score"),
        ({**base, "numeric_score": "-1"}, "numeric_score"),
        ({**base, "numeric_score": "1.234"}, "numeric_score"),
        ({**base, "numeric_score": "abc"}, "numeric_score"),
        ({**base, "remarks": "x" * 2001}, "remarks"),
    ]
    for body, field in invalid_cases:
        response = coordinator_client.post(url, body, format="json")
        assert response.status_code == 400, (body, response.content)
        assert field in response.json(), (field, response.content)
    assert not FinalGrade.objects.exists()
    assert not AuditLog.objects.filter(action="grade.provisional_entered").exists()

    # Numeric boundaries are accepted.
    response = coordinator_client.post(
        url, {**base, "numeric_score": "0"}, format="json"
    )
    assert response.status_code == 200, response.content
    assert response.json()["numeric_score"] == "0.00"
    response = coordinator_client.post(
        url, {**base, "numeric_score": "100"}, format="json"
    )
    assert response.status_code == 200, response.content
    assert response.json()["numeric_score"] == "100.00"

    # Absence-failure flag forces letter F (stored uppercase).
    Placement.objects.filter(pk=placement.pk).update(absence_failure_triggered=True)
    response = coordinator_client.post(url, base, format="json")
    assert response.status_code == 400
    assert "letter_grade" in response.json()
    response = coordinator_client.post(
        url, {**base, "letter_grade": "f", "numeric_score": "40"}, format="json"
    )
    assert response.status_code == 200, response.content
    assert response.json()["letter_grade"] == "F"

    # Submitted supervisor evaluation blocks provisional grades.
    _submitted_evaluation(placement, supervisor)
    response = coordinator_client.post(url, base, format="json")
    assert response.status_code == 400
    assert "supervisor_evaluation" in response.json()

    # Non-official placement is rejected.
    Placement.objects.filter(pk=placement.pk).update(status=Placement.Status.CANCELLED)
    response = coordinator_client.post(url, base, format="json")
    assert response.status_code == 400
    assert "status" in response.json()

    # A historical-only advisor cannot write a provisional grade.
    placement2, _, _ = _make_placement(
        company, program, coordinator, advisor, suffix="2"
    )
    AdvisorAssignment.objects.filter(placement=placement2).update(
        is_active=False, ended_at=timezone.now()
    )
    response = advisor_client.post(
        f"/api/placements/{placement2.pk}/final-grade/provisional/",
        base,
        format="json",
    )
    assert response.status_code == 403


# ---------------------------------------------------------------------------
# Proposed grade and absence rule
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_propose_final_grade_workflow_and_validation(
    company,
    program,
    coordinator,
    advisor,
    other_advisor,
    supervisor,
    uil_admin,
):
    placement, student_user, _ = _make_placement(
        company, program, coordinator, advisor, suffix="1"
    )
    student_client = logged_in_client(student_user.username)
    coordinator_client = logged_in_client("coordinator")
    advisor_client = logged_in_client("advisor")
    url = f"/api/placements/{placement.pk}/final-grade/propose/"
    payload = {"letter_grade": "A", "remarks": "Proposed"}

    for client in (
        student_client,
        coordinator_client,
        logged_in_client("supervisor"),
        logged_in_client("uil_admin"),
    ):
        assert client.post(url, payload, format="json").status_code == 403
    assert (
        logged_in_client("other_advisor").post(url, payload, format="json").status_code
        == 404
    )
    assert (
        advisor_client.post(
            "/api/placements/99999/final-grade/propose/", payload, format="json"
        ).status_code
        == 404
    )

    assert _provisional(coordinator_client, placement.pk).status_code == 200
    response = advisor_client.post(url, payload, format="json")
    assert response.status_code == 400
    assert "supervisor_evaluation" in response.json()

    evaluation = _submitted_evaluation(
        placement, supervisor, status=SupervisorEvaluation.Status.DRAFT,
        submitted_at=None,
    )
    response = advisor_client.post(url, payload, format="json")
    assert response.status_code == 400
    assert "supervisor_evaluation" in response.json()
    SupervisorEvaluation.objects.filter(pk=evaluation.pk).update(
        status=SupervisorEvaluation.Status.SUBMITTED,
        submitted_at=timezone.now(),
        evaluation_date=timezone.localdate(),
    )
    response = advisor_client.post(url, payload, format="json")
    assert response.status_code == 400
    assert "final_report" in response.json()

    _report(placement, student_user)
    for body, field in (
        ({"letter_grade": ""}, "letter_grade"),
        ({"letter_grade": "      "}, "letter_grade"),
        ({"letter_grade": "ABCDEF"}, "letter_grade"),
        ({"letter_grade": "A", "numeric_score": "101"}, "numeric_score"),
        ({"letter_grade": "A", "numeric_score": "1.234"}, "numeric_score"),
        ({"letter_grade": "A", "remarks": "x" * 2001}, "remarks"),
    ):
        response = advisor_client.post(url, body, format="json")
        assert response.status_code == 400, (body, response.content)
        assert field in response.json(), (field, response.content)
    grade = FinalGrade.objects.get(pk=placement.pk)
    assert grade.status == FinalGrade.Status.PROVISIONAL
    assert grade.provisional_reason

    response = advisor_client.post(
        url,
        {
            "letter_grade": "  b+  ",
            "numeric_score": "85.5",
            "remarks": "  Solid work  ",
        },
        format="json",
    )
    assert response.status_code == 200, response.content
    body = response.json()
    assert body["status"] == FinalGrade.Status.PROPOSED
    assert body["letter_grade"] == "b+"
    assert body["numeric_score"] == "85.50"
    assert body["remarks"] == "Solid work"
    assert body["provisional_reason"] == ""
    assert body["entered_by"] == advisor.pk
    assert body["finalized_by"] is None
    assert body["finalized_at"] is None
    assert body["completion_certificate"] is None
    placement.refresh_from_db()
    assert placement.status == Placement.Status.OFFICIAL

    audits = AuditLog.objects.filter(
        action="grade.proposed", entity_id=str(placement.pk)
    ).order_by("id")
    assert audits.count() == 1
    audit = audits.first()
    assert audit.actor_id == advisor.pk
    assert audit.metadata["status_from"] == FinalGrade.Status.PROVISIONAL
    assert audit.metadata["status_to"] == FinalGrade.Status.PROPOSED
    assert audit.metadata["previous"]["letter_grade"] == "B+"
    assert audit.metadata["previous"]["provisional_reason"]

    proposed_notices = Notification.objects.filter(
        category=Notification.Category.GRADE, title="Final grade proposed"
    )
    assert proposed_notices.count() == 1
    assert proposed_notices.first().recipient_id == coordinator.pk

    # Re-proposing replaces the grade values and clears provisional fields.
    response = advisor_client.post(
        url,
        {"letter_grade": "A", "numeric_score": "95", "remarks": "Updated"},
        format="json",
    )
    assert response.status_code == 200, response.content
    body = response.json()
    assert body["letter_grade"] == "A"
    assert body["numeric_score"] == "95.00"
    assert body["remarks"] == "Updated"
    assert body["provisional_reason"] == ""
    grade.refresh_from_db()
    assert grade.status == FinalGrade.Status.PROPOSED
    audits = AuditLog.objects.filter(
        action="grade.proposed", entity_id=str(placement.pk)
    ).order_by("id")
    assert audits.count() == 2
    assert audits.last().metadata["status_from"] == FinalGrade.Status.PROPOSED
    assert audits.last().metadata["previous"]["letter_grade"] == "b+"
    assert (
        Notification.objects.filter(
            category=Notification.Category.GRADE, title="Final grade proposed"
        ).count()
        == 2
    )
    assert not AuditLog.objects.filter(action="placement.completed").exists()


@pytest.mark.django_db
def test_absence_failure_forces_f_in_provisional_propose_and_finalization(
    company, program, coordinator, advisor, supervisor
):
    placement, student_user, _ = _make_placement(
        company, program, coordinator, advisor, suffix="1"
    )
    Placement.objects.filter(pk=placement.pk).update(absence_failure_triggered=True)
    coordinator_client = logged_in_client("coordinator")
    advisor_client = logged_in_client("advisor")

    response = _provisional(coordinator_client, placement.pk, letter_grade="C")
    assert response.status_code == 400
    assert "letter_grade" in response.json()
    response = _provisional(coordinator_client, placement.pk, letter_grade="f")
    assert response.status_code == 200, response.content
    assert response.json()["letter_grade"] == "F"

    _submitted_evaluation(placement, supervisor)
    _report(placement, student_user)
    _defense(placement, coordinator)
    response = _propose(advisor_client, placement.pk, letter_grade="B")
    assert response.status_code == 400
    assert "letter_grade" in response.json()
    response = _propose(advisor_client, placement.pk, letter_grade="f", numeric_score="45")
    assert response.status_code == 200, response.content
    assert response.json()["letter_grade"] == "F"
    assert response.json()["status"] == FinalGrade.Status.PROPOSED

    response = _finalize(coordinator_client, placement.pk)
    assert response.status_code == 200, response.content
    body = response.json()
    assert body["status"] == FinalGrade.Status.FINALIZED
    assert body["letter_grade"] == "F"
    placement.refresh_from_db()
    assert placement.status == Placement.Status.COMPLETED
    certificate = CompletionCertificate.objects.get(placement=placement)
    assert certificate.certificate_number.startswith(CERT_PREFIX)


# ---------------------------------------------------------------------------
# Finalization, placement completion and certificate
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_finalize_completes_placement_issues_certificate_and_download_is_scoped(
    company,
    program,
    coordinator,
    other_coordinator,
    advisor,
    other_advisor,
    supervisor,
    other_student,
    uil_admin,
):
    placement, student_user, _ = _make_placement(
        company, program, coordinator, advisor, suffix="1"
    )
    other_student_user, _ = make_student(
        program, username="other_grade_student", student_number="AMU/G99/13"
    )
    coordinator_client = logged_in_client("coordinator")
    advisor_client = logged_in_client("advisor")
    assert _provisional(coordinator_client, placement.pk).status_code == 200
    _submitted_evaluation(placement, supervisor)
    _report(placement, student_user)
    _defense(placement, coordinator)
    assert _propose(advisor_client, placement.pk).status_code == 200
    audit_count_before = AuditLog.objects.count()

    response = _finalize(coordinator_client, placement.pk)
    assert response.status_code == 200, response.content
    body = response.json()
    assert body["status"] == FinalGrade.Status.FINALIZED
    assert body["placement_status"] == Placement.Status.COMPLETED
    assert body["letter_grade"] == "A"
    assert body["numeric_score"] == "91.50"
    assert body["finalized_by"] == coordinator.pk
    assert body["finalized_by_name"] == coordinator.full_name
    assert body["finalized_at"] is not None
    assert body["provisional_reason"] == ""
    certificate_data = body["completion_certificate"]
    assert certificate_data is not None
    certificate_number = certificate_data["certificate_number"]
    assert re.match(r"^AMU-IMS-CERT-\d{4}-000001$", certificate_number)
    assert certificate_data["certificate_number"].startswith(CERT_PREFIX)
    assert certificate_data["placement"] == placement.pk
    assert certificate_data["issued_by"] == coordinator.pk
    assert certificate_data["issued_by_name"] == coordinator.full_name
    document_data = certificate_data["document"]
    assert document_data["document_type"] == Document.DocumentType.COMPLETION_CERTIFICATE
    assert document_data["placement"] == placement.pk
    assert document_data["application"] is None
    assert document_data["change_request"] is None
    assert document_data["is_generated"] is True
    assert document_data["uploaded_by"] == coordinator.pk
    assert document_data["content_type"] == "application/pdf"
    assert document_data["original_filename"] == (
        f"completion-certificate-{certificate_number}.pdf"
    )
    assert document_data["download_url"] == (
        f"/api/documents/{document_data['id']}/download/"
    )

    placement.refresh_from_db()
    assert placement.status == Placement.Status.COMPLETED
    assert placement.completed_at is not None
    grade = FinalGrade.objects.get(pk=placement.pk)
    assert grade.status == FinalGrade.Status.FINALIZED
    assert grade.finalized_by_id == coordinator.pk
    assert grade.provisional_reason == ""
    certificate = CompletionCertificate.objects.get(placement=placement)
    certificate.document.refresh_from_db()
    assert certificate.document.is_generated is True
    assert certificate.document.placement_id == placement.pk
    stored_path = certificate.document.file.name
    assert stored_path.startswith("documents/")
    assert "completion-certificate" not in stored_path
    with certificate.document.file.open("rb") as stored:
        stored_bytes = stored.read()
    assert stored_bytes.startswith(b"%PDF-")
    assert stored_bytes.rstrip().endswith(b"%%EOF")
    assert len(stored_bytes) > 2000
    assert certificate.document.size_bytes == len(stored_bytes)
    assert certificate.document.sha256 == hashlib.sha256(stored_bytes).hexdigest()

    expected_tokens = [
        b"ARBA MINCH UNIVERSITY",
        b"Faculty of Computing and Software Engineering",
        b"INTERNSHIP COMPLETION CERTIFICATE",
        b"PLACEHOLDER TEMPLATE",
        CERTIFICATE_PLACEHOLDER_BANNER.encode()[:40],
        certificate_number.encode(),
        student_user.full_name.encode(),
        student_user.student_profile.student_number.encode(),
        program.name.encode(),
        program.code.encode(),
        program.department.name.encode(),
        program.department.code.encode(),
        b"Intern 1",
        company.name.encode(),
        b"Final grade",
        b"91.50",
        format_gregorian_date(START_DATE).encode(),
        format_ethiopian_date(START_DATE).encode(),
        format_gregorian_date(END_DATE).encode(),
        format_ethiopian_date(END_DATE).encode(),
        format_gregorian_date(timezone.localtime(certificate.issued_at).date()).encode(),
        b"Name and signature to be completed",
        b"Registrar",
        b"System-generated",
    ]
    for token in expected_tokens:
        assert token in stored_bytes, token

    expected_actions = {
        "document.generated",
        "certificate.issued",
        "grade.finalized",
        "placement.completed",
    }
    new_audits = AuditLog.objects.order_by("id")[audit_count_before:]
    assert expected_actions <= {audit.action for audit in new_audits}
    completed_audit = AuditLog.objects.get(
        action="placement.completed", entity_id=str(placement.pk)
    )
    assert completed_audit.actor_id == coordinator.pk
    assert completed_audit.metadata["status_from"] == Placement.Status.OFFICIAL
    assert completed_audit.metadata["status_to"] == Placement.Status.COMPLETED
    assert completed_audit.metadata["certificate_number"] == certificate_number
    issued_audit = AuditLog.objects.get(
        action="certificate.issued", entity_id=str(certificate.pk)
    )
    assert issued_audit.metadata["certificate_number"] == certificate_number
    assert issued_audit.metadata["student_number"] == (
        student_user.student_profile.student_number
    )
    generated_audit = AuditLog.objects.get(
        action="document.generated", entity_id=str(certificate.document_id)
    )
    assert generated_audit.metadata["sha256"] == certificate.document.sha256
    finalized_audit = AuditLog.objects.get(
        action="grade.finalized", entity_id=str(placement.pk)
    )
    assert finalized_audit.metadata["status_to"] == FinalGrade.Status.FINALIZED
    assert finalized_audit.metadata["certificate_number"] == certificate_number

    grade_notices = Notification.objects.filter(
        category=Notification.Category.GRADE, title="Final grade finalized"
    )
    assert {notice.recipient_id for notice in grade_notices} == {
        student_user.pk,
        advisor.pk,
    }
    cert_notices = Notification.objects.filter(
        category=Notification.Category.CERTIFICATE,
        title="Completion certificate issued",
    )
    assert [notice.recipient_id for notice in cert_notices] == [student_user.pk]
    assert certificate_number in cert_notices.first().message

    # Certificate download is scoped to the existing document roles.
    allowed = [
        logged_in_client(student_user.username),
        coordinator_client,
        advisor_client,
        logged_in_client("uil_admin"),
    ]
    for client in allowed:
        response = _download(client, certificate.document_id)
        assert response.status_code == 200
        assert response["X-Content-Type-Options"] == "nosniff"
        assert response["Cache-Control"] == "private, no-store"
        assert (
            f"completion-certificate-{certificate_number}.pdf"
            in response["Content-Disposition"]
        )
        assert _response_bytes(response) == stored_bytes
    out_of_scope = [
        logged_in_client("other_student"),
        logged_in_client("other_coordinator"),
        logged_in_client("other_advisor"),
        logged_in_client("supervisor"),
        logged_in_client(other_student_user.username),
    ]
    for client in out_of_scope:
        assert _download(client, certificate.document_id).status_code == 404
    assert APIClient().get(
        f"/api/documents/{certificate.document_id}/download/"
    ).status_code == 403
    assert _download(logged_in_client("uil_admin"), 99999).status_code == 404

    # Finalized grades/certificates are immutable in Milestone 7.
    response = _finalize(coordinator_client, placement.pk)
    assert response.status_code == 400
    assert "status" in response.json()
    assert (
        _provisional(coordinator_client, placement.pk, letter_grade="A").status_code
        == 400
    )
    assert (
        _propose(advisor_client, placement.pk, letter_grade="A").status_code == 400
    )
    assert CompletionCertificate.objects.count() == 1
    assert Document.objects.filter(
        document_type=Document.DocumentType.COMPLETION_CERTIFICATE
    ).count() == 1
    detail_url = f"/api/final-grades/{placement.pk}/"
    for method in ("put", "patch", "delete"):
        assert getattr(coordinator_client, method)(detail_url).status_code == 405


@pytest.mark.django_db
def test_finalize_permissions_and_grade_status_guards(
    company, program, coordinator, other_coordinator, advisor, supervisor, uil_admin
):
    placement, student_user, _ = _make_placement(
        company, program, coordinator, advisor, suffix="1"
    )
    student_client = logged_in_client(student_user.username)
    coordinator_client = logged_in_client("coordinator")
    url = f"/api/placements/{placement.pk}/final-grade/finalize/"

    for client in (
        student_client,
        logged_in_client("advisor"),
        logged_in_client("supervisor"),
        logged_in_client("uil_admin"),
    ):
        assert client.post(url, {}, format="json").status_code == 403
    assert (
        logged_in_client("other_coordinator")
        .post(url, {}, format="json")
        .status_code
        == 404
    )
    assert (
        coordinator_client.post(
            "/api/placements/99999/final-grade/finalize/", {}, format="json"
        ).status_code
        == 404
    )

    response = _finalize(coordinator_client, placement.pk)
    assert response.status_code == 400
    assert "grade" in response.json()
    assert _provisional(coordinator_client, placement.pk).status_code == 200
    response = _finalize(coordinator_client, placement.pk)
    assert response.status_code == 400
    assert "status" in response.json()
    placement.refresh_from_db()
    assert placement.status == Placement.Status.OFFICIAL
    assert not CompletionCertificate.objects.exists()
    assert not AuditLog.objects.filter(action="certificate.issued").exists()


@pytest.mark.django_db
def test_finalize_rechecks_evaluation_report_late_ack_defense_and_placement(
    company, program, coordinator, advisor, supervisor
):
    coordinator_client = logged_in_client("coordinator")
    advisor_client = logged_in_client("advisor")

    # Missing submitted supervisor evaluation after proposal.
    p1, _, _ = _ready_placement(
        company, program, coordinator, advisor, supervisor, suffix="1"
    )
    assert _propose(advisor_client, p1.pk).status_code == 200
    SupervisorEvaluation.objects.filter(placement=p1).update(
        status=SupervisorEvaluation.Status.DRAFT,
        submitted_at=None,
        evaluation_date=None,
    )
    response = _finalize(coordinator_client, p1.pk)
    assert response.status_code == 400
    assert "supervisor_evaluation" in response.json()
    p1.refresh_from_db()
    assert p1.status == Placement.Status.OFFICIAL

    # Missing final report after proposal.
    p2, _, _ = _ready_placement(
        company, program, coordinator, advisor, supervisor, suffix="2"
    )
    assert _propose(advisor_client, p2.pk).status_code == 200
    FinalReport.objects.filter(placement=p2).delete()
    response = _finalize(coordinator_client, p2.pk)
    assert response.status_code == 400
    assert "final_report" in response.json()

    # Late report must be acknowledged before finalization.
    p3, _, _ = _ready_placement(
        company,
        program,
        coordinator,
        advisor,
        supervisor,
        suffix="3",
        report_kwargs={"is_late": True},
    )
    assert _propose(advisor_client, p3.pk).status_code == 200
    response = _finalize(coordinator_client, p3.pk)
    assert response.status_code == 400
    assert "late_acknowledged_at" in response.json()
    FinalReport.objects.filter(placement=p3).update(
        late_acknowledged_at=timezone.now(), late_acknowledged_by=advisor
    )
    assert _finalize(coordinator_client, p3.pk).status_code == 200

    # Latest completed defense must be PASSED (earlier PASSED does not override FAILED).
    p4, _, _ = _ready_placement(
        company, program, coordinator, advisor, supervisor, suffix="4",
        with_defense=False,
    )
    assert _propose(advisor_client, p4.pk).status_code == 200
    response = _finalize(coordinator_client, p4.pk)
    assert response.status_code == 400
    assert "defense" in response.json()
    now = timezone.now()
    _defense(p4, coordinator, outcome="PASSED", scheduled_at=now - timedelta(days=3))
    _defense(p4, coordinator, outcome="FAILED", scheduled_at=now - timedelta(days=1))
    response = _finalize(coordinator_client, p4.pk)
    assert response.status_code == 400
    assert "defense" in response.json()
    Defense.objects.create(
        placement=p4,
        scheduled_at=now,
        venue="Block B Hall 201",
        status=Defense.Status.SCHEDULED,
        scheduled_by=coordinator,
    )
    scheduled = Defense.objects.get(placement=p4, status=Defense.Status.SCHEDULED)
    assert (
        coordinator_client.post(
            f"/api/defenses/{scheduled.pk}/complete/",
            {"outcome": "PASSED"},
            format="json",
        ).status_code
        == 200
    )
    assert _finalize(coordinator_client, p4.pk).status_code == 200

    # Placement must remain OFFICIAL at finalization time.
    p5, _, _ = _ready_placement(
        company, program, coordinator, advisor, supervisor, suffix="5"
    )
    assert _propose(advisor_client, p5.pk).status_code == 200
    Placement.objects.filter(pk=p5.pk).update(status=Placement.Status.CANCELLED)
    response = _finalize(coordinator_client, p5.pk)
    assert response.status_code == 400
    assert "status" in response.json()
    assert not CompletionCertificate.objects.filter(placement=p5).exists()


@pytest.mark.django_db
def test_finalize_rechecks_absence_rule_and_requires_new_proposal(
    company, program, coordinator, advisor, supervisor
):
    placement, student_user, _ = _ready_placement(
        company, program, coordinator, advisor, supervisor, suffix="1"
    )
    coordinator_client = logged_in_client("coordinator")
    advisor_client = logged_in_client("advisor")
    assert _propose(advisor_client, placement.pk, letter_grade="B").status_code == 200
    Placement.objects.filter(pk=placement.pk).update(absence_failure_triggered=True)
    response = _finalize(coordinator_client, placement.pk)
    assert response.status_code == 400
    assert "letter_grade" in response.json()
    placement.refresh_from_db()
    assert placement.status == Placement.Status.OFFICIAL
    assert not CompletionCertificate.objects.exists()

    assert (
        _propose(advisor_client, placement.pk, letter_grade="F", numeric_score="40")
        .status_code
        == 200
    )
    assert _finalize(coordinator_client, placement.pk).status_code == 200
    assert FinalGrade.objects.get(pk=placement.pk).letter_grade == "F"
    assert CompletionCertificate.objects.filter(placement=placement).exists()


@pytest.mark.django_db
def test_final_grade_visibility_filters_and_historical_advisor_scope(
    company,
    program,
    coordinator,
    other_coordinator,
    advisor,
    other_advisor,
    supervisor,
    uil_admin,
):
    p1, s1, _ = _ready_placement(
        company, program, coordinator, advisor, supervisor, suffix="1"
    )
    p2, s2, _ = _make_placement(
        company, program, coordinator, advisor, suffix="2"
    )
    coordinator_client = logged_in_client("coordinator")
    advisor_client = logged_in_client("advisor")
    assert _propose(advisor_client, p1.pk).status_code == 200
    assert _finalize(coordinator_client, p1.pk).status_code == 200
    assert _provisional(coordinator_client, p2.pk).status_code == 200

    s1_client = logged_in_client(s1.username)
    s2_client = logged_in_client(s2.username)
    other_advisor_client = logged_in_client("other_advisor")
    uil_client = logged_in_client("uil_admin")

    def ids(client, query=""):
        response = client.get(f"/api/final-grades/{query}")
        assert response.status_code == 200, (client, response.content)
        return [item["placement"] for item in response.json()["results"]]

    assert ids(s1_client) == [p1.pk]
    assert ids(s2_client) == [p2.pk]
    assert set(ids(coordinator_client)) == {p1.pk, p2.pk}
    assert set(ids(advisor_client)) == {p1.pk, p2.pk}
    assert ids(uil_client) == ids(coordinator_client)
    assert ids(logged_in_client("other_coordinator")) == []
    assert ids(other_advisor_client) == []
    assert ids(coordinator_client, "?status=FINALIZED") == [p1.pk]
    assert ids(coordinator_client, "?status=PROVISIONAL") == [p2.pk]
    assert ids(coordinator_client, f"?placement={p2.pk}") == [p2.pk]
    invalid_filter = coordinator_client.get("/api/final-grades/?status=UNKNOWN")
    assert invalid_filter.status_code == 400
    assert "status" in invalid_filter.json()

    supervisor_client = logged_in_client("supervisor")
    for client in (supervisor_client, APIClient()):
        assert client.get("/api/final-grades/").status_code == 403
        assert client.get(f"/api/final-grades/{p1.pk}/").status_code == 403
    hidden_cases = (
        (s1_client, p2.pk),
        (s2_client, p1.pk),
        (other_advisor_client, p1.pk),
        (logged_in_client("other_coordinator"), p1.pk),
    )
    for client, hidden_pk in hidden_cases:
        assert client.get(f"/api/final-grades/{hidden_pk}/").status_code == 404
    assert uil_client.get("/api/final-grades/99999/").status_code == 404

    detail = s1_client.get(f"/api/final-grades/{p1.pk}/")
    assert detail.status_code == 200, detail.content
    body = detail.json()
    assert body["placement_status"] == Placement.Status.COMPLETED
    assert body["completion_certificate"] is not None
    assert body["completion_certificate"]["certificate_number"].startswith(CERT_PREFIX)
    provisional_detail = coordinator_client.get(f"/api/final-grades/{p2.pk}/").json()
    assert provisional_detail["status"] == FinalGrade.Status.PROVISIONAL
    assert provisional_detail["completion_certificate"] is None

    # A historical-only advisor still reads the grade but cannot propose again.
    AdvisorAssignment.objects.filter(placement=p1, advisor=advisor.advisor_profile).update(
        is_active=False, ended_at=timezone.now()
    )
    assert advisor_client.get(f"/api/final-grades/{p1.pk}/").status_code == 200
    assert (
        advisor_client.post(
            f"/api/placements/{p1.pk}/final-grade/propose/",
            {"letter_grade": "A"},
            format="json",
        ).status_code
        == 403
    )


# ---------------------------------------------------------------------------
# Model constraints, numbering, PDF escaping
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_final_grade_and_certificate_model_constraints(
    company, program, coordinator, advisor
):
    placement, student_user, _ = _make_placement(
        company, program, coordinator, advisor, suffix="1"
    )
    now = timezone.now()
    valid = {
        "placement": placement,
        "status": FinalGrade.Status.PROPOSED,
        "letter_grade": "A",
        "numeric_score": Decimal("90.00"),
        "provisional_reason": "",
        "remarks": "",
        "entered_by": coordinator,
        "entered_at": now,
    }
    invalid = [
        {**valid, "status": "DRAFT"},
        {**valid, "letter_grade": ""},
        {**valid, "numeric_score": Decimal("100.01")},
        {**valid, "numeric_score": Decimal("-0.01")},
        {
            **valid,
            "status": FinalGrade.Status.PROVISIONAL,
            "provisional_reason": "",
        },
        {
            **valid,
            "status": FinalGrade.Status.PROVISIONAL,
            "provisional_reason": "Missing",
            "finalized_at": now,
        },
        {
            **valid,
            "status": FinalGrade.Status.PROPOSED,
            "finalized_by": coordinator,
            "finalized_at": now,
        },
        {
            **valid,
            "status": FinalGrade.Status.FINALIZED,
            "finalized_at": now,
        },
        {
            **valid,
            "status": FinalGrade.Status.FINALIZED,
            "finalized_by": coordinator,
        },
    ]
    for data in invalid:
        with pytest.raises(IntegrityError), transaction.atomic():
            FinalGrade.objects.create(**data)
    assert not FinalGrade.objects.exists()

    grade = FinalGrade.objects.create(**valid)
    with pytest.raises(IntegrityError), transaction.atomic():
        FinalGrade.objects.create(**{**valid, "letter_grade": "B"})
    assert FinalGrade.objects.get(pk=placement.pk).pk == grade.pk

    document = create_document(
        document_type=Document.DocumentType.COMPLETION_CERTIFICATE,
        data=b"%PDF-1.4 test",
        filename="cert.pdf",
        content_type="application/pdf",
        uploaded_by=coordinator,
        placement=placement,
        is_generated=True,
    )
    certificate = CompletionCertificate.objects.create(
        placement=placement,
        document=document,
        certificate_number="AMU-IMS-CERT-2026-000001",
        issued_by=coordinator,
        issued_at=now,
    )
    assert certificate.document_id == document.pk

    # One certificate per placement.
    with pytest.raises(IntegrityError), transaction.atomic():
        CompletionCertificate.objects.create(
            placement=placement,
            document=document,
            certificate_number="AMU-IMS-CERT-2026-000002",
            issued_by=coordinator,
            issued_at=now,
        )

    # Certificate numbers are globally unique across placements.
    placement2, _, _ = _make_placement(
        company, program, coordinator, advisor, suffix="2"
    )
    document2 = create_document(
        document_type=Document.DocumentType.COMPLETION_CERTIFICATE,
        data=b"%PDF-1.4 test 2",
        filename="cert2.pdf",
        content_type="application/pdf",
        uploaded_by=coordinator,
        placement=placement2,
        is_generated=True,
    )
    with pytest.raises(IntegrityError), transaction.atomic():
        CompletionCertificate.objects.create(
            placement=placement2,
            document=document2,
            certificate_number="AMU-IMS-CERT-2026-000001",
            issued_by=coordinator,
            issued_at=now,
        )
    assert CompletionCertificate.objects.count() == 1


@pytest.mark.django_db
def test_certificate_number_sequence_uses_local_issue_year_and_stores_pdf(
    company, program, coordinator, advisor
):
    p1, _, _ = _make_placement(company, program, coordinator, advisor, suffix="1")
    p2, _, _ = _make_placement(company, program, coordinator, advisor, suffix="2")
    now = timezone.now()
    grade1 = FinalGrade.objects.create(
        placement=p1,
        status=FinalGrade.Status.PROPOSED,
        letter_grade="A",
        entered_by=coordinator,
        entered_at=now,
    )
    grade2 = FinalGrade.objects.create(
        placement=p2,
        status=FinalGrade.Status.PROPOSED,
        letter_grade="B",
        entered_by=coordinator,
        entered_at=now,
    )
    first_issued_at = datetime(2026, 12, 31, 22, 0, tzinfo=UTC)
    second_issued_at = datetime(2027, 1, 2, 9, 0, tzinfo=UTC)
    first = issue_completion_certificate(
        placement=p1,
        final_grade=grade1,
        issued_by=coordinator,
        issued_at=first_issued_at,
    )
    second = issue_completion_certificate(
        placement=p2,
        final_grade=grade2,
        issued_by=coordinator,
        issued_at=second_issued_at,
    )
    assert first.certificate_number == "AMU-IMS-CERT-2027-000001"
    assert second.certificate_number == "AMU-IMS-CERT-2027-000002"
    assert first.issued_at == first_issued_at
    assert first.issued_by_id == coordinator.pk
    first.document.refresh_from_db()
    with first.document.file.open("rb") as stored:
        pdf = stored.read()
    assert pdf.startswith(b"%PDF-")
    assert first.document.size_bytes == len(pdf)
    assert first.document.sha256 == hashlib.sha256(pdf).hexdigest()
    assert b"AMU-IMS-CERT-2027-000001" in pdf
    assert b"AMU-IMS-CERT-2027-000002" in second.document.file.read()
    # 31 Dec 2026 22:00 UTC is 1 Jan 2027 in Africa/Addis_Ababa.
    local_issue_date = timezone.localtime(first_issued_at).date()
    assert local_issue_date == date(2027, 1, 1)
    assert format_gregorian_date(local_issue_date).encode() in pdf
    assert format_ethiopian_date(local_issue_date).encode() in pdf


@pytest.mark.django_db
def test_completion_certificate_pdf_escapes_markup(
    company, program, coordinator, advisor
):
    placement, student_user, _ = _make_placement(
        company, program, coordinator, advisor, suffix="1"
    )
    student_user.full_name = "A & B <Test>"
    student_user.save(update_fields=["full_name"])
    company.name = "X & Y <Corp>"
    company.save(update_fields=["name"])
    grade = FinalGrade.objects.create(
        placement=placement,
        status=FinalGrade.Status.PROPOSED,
        letter_grade="A",
        numeric_score=Decimal("91.50"),
        entered_by=coordinator,
        entered_at=timezone.now(),
    )
    pdf = build_completion_certificate_pdf(
        placement,
        grade,
        certificate_number="AMU-IMS-CERT-2026-000099",
        issued_on=date(2026, 12, 27),
    )
    assert pdf.startswith(b"%PDF-")
    assert pdf.rstrip().endswith(b"%%EOF")
    assert len(pdf) > 2000
    assert b"AMU-IMS-CERT-2026-000099" in pdf
    assert b"27 December 2026 G.C." in pdf
