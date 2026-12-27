"""Application model constraints and application workflow tests (FR-07..FR-09, C-05)."""

from datetime import date, timedelta

import pytest
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError as DRFValidationError
from rest_framework.test import APIClient

from apps.accounts.models import Student, User
from apps.applications.models import Application
from apps.applications.services import submit_application
from apps.applications.tests.helpers import (
    create_application,
    logged_in_client,
    make_position,
    make_student,
    set_eligibility,
)
from apps.audit.models import AuditLog
from apps.documents.models import Document
from apps.notifications.models import Notification
from apps.opportunities.models import Position
from apps.opportunities.selectors import reserved_slots_for
from apps.placements.models import Placement


def _results(response):
    assert response.status_code == 200, response.content
    return response.json()["results"]


def _submit(client, position):
    return client.post("/api/applications/", {"position": position.pk}, format="json")


# ---------------------------------------------------------------------------
# Model constraints
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_application_status_check_constraint(student, company):
    position = make_position(company)
    application = create_application(student, position)
    with pytest.raises(IntegrityError), transaction.atomic():
        Application.objects.filter(pk=application.pk).update(status="MAYBE")


@pytest.mark.django_db
def test_one_active_application_per_student_and_position(student, company):
    profile = student.student_profile
    position = make_position(company)
    create_application(student, position, Application.Status.PENDING)
    for status in (Application.Status.PENDING, Application.Status.APPROVED):
        with pytest.raises(IntegrityError), transaction.atomic():
            Application.objects.create(student=profile, position=position, status=status)

    # A rejected row does not block a new active row for the same position.
    Application.objects.filter(student=profile, position=position).update(
        status=Application.Status.REJECTED
    )
    Application.objects.create(
        student=profile, position=position, status=Application.Status.PENDING
    )


@pytest.mark.django_db
def test_only_one_approved_or_placed_application_per_student(student, company):
    profile = student.student_profile
    first = make_position(company)
    second = make_position(company, title="Data Intern")
    create_application(student, first, Application.Status.APPROVED)
    with pytest.raises(IntegrityError), transaction.atomic():
        Application.objects.create(
            student=profile, position=second, status=Application.Status.APPROVED
        )
    with pytest.raises(IntegrityError), transaction.atomic():
        Application.objects.create(
            student=profile, position=second, status=Application.Status.PLACED
        )

    # Multiple pending applications to different positions are allowed.
    _, other_profile = make_student(
        profile.program, username="student3", student_number="AMU/9999/13"
    )
    Application.objects.create(
        student=other_profile, position=first, status=Application.Status.PENDING
    )
    Application.objects.create(
        student=other_profile, position=second, status=Application.Status.PENDING
    )
    assert Application.objects.filter(student=other_profile).count() == 2


# ---------------------------------------------------------------------------
# Submission
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_student_submits_application_with_audit_and_notifications(
    student, coordinator, other_coordinator, company
):
    set_eligibility(student)
    position = make_position(company)
    client = logged_in_client("student")
    response = _submit(client, position)
    assert response.status_code == 201, response.content
    body = response.json()
    assert body["status"] == "PENDING"
    assert body["student"]["student_number"] == "AMU/1234/13"
    assert body["student"]["department"]["code"] == "SE"
    assert body["student"]["eligibility_status"] == "ELIGIBLE"
    assert body["position"]["id"] == position.pk
    assert body["position"]["company"]["id"] == company.pk
    assert body["request_letter_document_id"] is None
    assert body["acceptance_letter_document_id"] is None
    assert body["placement"] is None
    assert body["reviewed_by"] is None

    application = Application.objects.get(pk=body["id"])
    assert application.student_id == student.student_profile.pk
    assert application.applied_at is not None

    audit = AuditLog.objects.get(action="application.submitted", entity_id=str(application.pk))
    assert audit.actor_id == student.pk
    assert audit.metadata["position_id"] == position.pk
    assert audit.metadata["company_name"] == company.name

    student_notice = Notification.objects.get(recipient=student, title="Application submitted")
    assert student_notice.category == Notification.Category.APPLICATION
    coordinator_notice = Notification.objects.get(
        recipient=coordinator, title="New internship application"
    )
    assert coordinator_notice.category == Notification.Category.APPLICATION
    assert not Notification.objects.filter(recipient=other_coordinator).exists()


@pytest.mark.django_db
def test_submission_requires_student_role(
    student, coordinator, uil_admin, advisor, supervisor, company
):
    position = make_position(company)
    assert APIClient().post(
        "/api/applications/", {"position": position.pk}, format="json"
    ).status_code == 403
    for username in ("coordinator", "uil_admin", "advisor", "supervisor"):
        client = logged_in_client(username)
        response = client.post("/api/applications/", {"position": position.pk}, format="json")
        assert response.status_code == 403, username
    assert Application.objects.count() == 0


@pytest.mark.django_db
def test_ineligible_student_is_blocked_but_pending_eligibility_is_allowed(student, company):
    position_a = make_position(company)
    position_b = make_position(company, title="QA Intern")
    client = logged_in_client("student")

    # Default eligibility is PENDING: submission is allowed.
    response = _submit(client, position_a)
    assert response.status_code == 201

    set_eligibility(student, Student.EligibilityStatus.INELIGIBLE)
    response = _submit(client, position_b)
    assert response.status_code == 400
    assert "eligibility" in response.json()
    assert not Application.objects.filter(position=position_b).exists()


@pytest.mark.django_db
def test_inactive_account_cannot_submit_at_service_level(student, company):
    position = make_position(company)
    User.objects.filter(pk=student.pk).update(is_active=False)
    student.refresh_from_db()
    with pytest.raises(DRFValidationError) as excinfo:
        submit_application(student, position.pk)
    assert "inactive" in str(excinfo.value).lower()
    assert Application.objects.count() == 0


@pytest.mark.django_db
def test_submission_visibility_and_input_validation(student, company):
    client = logged_in_client("student")
    retired = make_position(company, status=Position.Status.RETIRED)
    assert _submit(client, retired).status_code == 404

    company.is_active = False
    company.save(update_fields=["is_active"])
    hidden = make_position(company, title="Hidden Intern")
    assert _submit(client, hidden).status_code == 404

    response = client.post("/api/applications/", {"position": 99999}, format="json")
    assert response.status_code == 404
    response = client.post("/api/applications/", {"position": "abc"}, format="json")
    assert response.status_code == 400
    assert Application.objects.count() == 0


@pytest.mark.django_db
def test_application_deadline_uses_local_calendar_day(
    student, coordinator, company, second_company
):
    today = timezone.localdate()
    client = logged_in_client("student")

    expired = make_position(
        company, title="Expired Intern", application_deadline=today - timedelta(days=1)
    )
    response = _submit(client, expired)
    assert response.status_code == 400
    assert "deadline" in response.json()["position"][0].lower()

    deadline_today = make_position(company, title="Today Intern", application_deadline=today)
    response = _submit(client, deadline_today)
    assert response.status_code == 201, response.content

    set_eligibility(student)
    application_id = response.json()["id"]
    coordinator_client = logged_in_client("coordinator")
    approve = coordinator_client.post(
        f"/api/applications/{application_id}/approve/", {}, format="json"
    )
    assert approve.status_code == 200, approve.content

    future = make_position(
        second_company, title="Future Intern", application_deadline=today + timedelta(days=1)
    )
    other_user, _ = make_student(
        student.student_profile.program, username="student4", student_number="AMU/4444/13"
    )
    other_client = logged_in_client(other_user.username)
    assert _submit(other_client, future).status_code == 201


@pytest.mark.django_db
def test_duplicate_application_and_approved_student_rules(student, coordinator, company):
    position = make_position(company)
    other_position = make_position(company, title="Data Intern")
    third_position = make_position(company, title="Cloud Intern")
    client = logged_in_client("student")

    first = _submit(client, position)
    assert first.status_code == 201
    duplicate = _submit(client, position)
    assert duplicate.status_code == 400
    assert "already have an active application" in duplicate.json()["position"][0]

    # A second pending application to a different position is allowed.
    second = _submit(client, other_position)
    assert second.status_code == 201, second.content

    # Withdrawal frees the student to re-apply (a new row; history is preserved).
    withdraw = client.post(f"/api/applications/{first.json()['id']}/withdraw/", {}, format="json")
    assert withdraw.status_code == 200
    again = _submit(client, position)
    assert again.status_code == 201, again.content
    assert again.json()["id"] != first.json()["id"]
    assert Application.objects.filter(
        student=student.student_profile, position=position
    ).count() == 2

    # Once one application is APPROVED, no new application is allowed anywhere.
    set_eligibility(student)
    coordinator_client = logged_in_client("coordinator")
    approve = coordinator_client.post(
        f"/api/applications/{second.json()['id']}/approve/", {}, format="json"
    )
    assert approve.status_code == 200, approve.content
    blocked = _submit(client, third_position)
    assert blocked.status_code == 400
    assert "approved or placed application" in blocked.json()["position"][0]

    # A second approval for the same student is blocked.
    other_approve = coordinator_client.post(
        f"/api/applications/{again.json()['id']}/approve/", {}, format="json"
    )
    assert other_approve.status_code == 400
    assert "approved or placed application" in other_approve.json()["student"][0]


@pytest.mark.django_db
def test_slots_reserved_approved_and_blocked_over_capacity(
    student, coordinator, company, uil_admin
):
    program = student.student_profile.program
    set_eligibility(student)
    position = make_position(company, slots=2)
    student_client = logged_in_client("student")
    coordinator_client = logged_in_client("coordinator")
    second_user, _ = make_student(program, username="student5", student_number="AMU/5555/13")
    set_eligibility(second_user)
    other_client = logged_in_client(second_user.username)
    third_user, _ = make_student(program, username="student6", student_number="AMU/6666/13")
    set_eligibility(third_user)
    third_client = logged_in_client(third_user.username)

    first_id = _submit(student_client, position).json()["id"]
    second_id = _submit(other_client, position).json()["id"]
    third_id = _submit(third_client, position).json()["id"]

    # Pending applications do not reserve slots, so all three are accepted.
    assert Application.objects.filter(position=position).count() == 3

    # Reserve both slots.
    assert coordinator_client.post(
        f"/api/applications/{first_id}/approve/", {}, format="json"
    ).status_code == 200
    assert coordinator_client.post(
        f"/api/applications/{second_id}/approve/", {}, format="json"
    ).status_code == 200
    assert reserved_slots_for(position) == 2

    # Position exposes the real reserved count; UIL cannot shrink slots below it.
    uil_client = logged_in_client("uil_admin")
    detail = uil_client.get(f"/api/positions/{position.pk}/").json()
    assert detail["reserved_slots"] == 2
    assert detail["available_slots"] == 0
    shrink = uil_client.patch(f"/api/positions/{position.pk}/", {"slots": 1}, format="json")
    assert shrink.status_code == 400
    assert "reserved slot" in shrink.json()["slots"][0]
    grow = uil_client.patch(f"/api/positions/{position.pk}/", {"slots": 3}, format="json")
    assert grow.status_code == 200
    assert grow.json()["available_slots"] == 1
    assert uil_client.patch(
        f"/api/positions/{position.pk}/", {"slots": 2}, format="json"
    ).status_code == 200

    # A third student cannot be approved once all slots are reserved.
    response = coordinator_client.post(
        f"/api/applications/{third_id}/approve/", {}, format="json"
    )
    assert response.status_code == 400
    assert "slot" in response.json()["position"][0].lower()
    assert Application.objects.get(pk=third_id).status == Application.Status.PENDING

    # A fourth student cannot even submit while no slots are available.
    fourth_user, _ = make_student(
        program, username="student7", student_number="AMU/7777/13"
    )
    fourth_client = logged_in_client(fourth_user.username)
    fourth = _submit(fourth_client, position)
    assert fourth.status_code == 400
    assert "slot" in fourth.json()["position"][0].lower()


# ---------------------------------------------------------------------------
# Withdrawal
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_withdraw_application_rules(student, other_student, coordinator, company):
    position = make_position(company)
    application = create_application(student, position)
    own_client = logged_in_client("student")

    unauthenticated = APIClient().post(
        f"/api/applications/{application.pk}/withdraw/", {}, format="json"
    )
    assert unauthenticated.status_code == 403
    other_client = logged_in_client("other_student")
    assert other_client.post(
        f"/api/applications/{application.pk}/withdraw/", {}, format="json"
    ).status_code == 404
    assert logged_in_client("coordinator").post(
        f"/api/applications/{application.pk}/withdraw/", {}, format="json"
    ).status_code == 403

    response = own_client.post(
        f"/api/applications/{application.pk}/withdraw/", {}, format="json"
    )
    assert response.status_code == 200, response.content
    body = response.json()
    assert body["status"] == "CANCELLED"
    assert body["decision_note"] == "Withdrawn by student."
    audit = AuditLog.objects.get(action="application.withdrawn", entity_id=str(application.pk))
    assert audit.metadata["from"] == "PENDING"
    assert audit.metadata["to"] == "CANCELLED"
    assert audit.metadata["note"] == "Withdrawn by student."

    # Repeating the withdrawal is rejected.
    repeat = own_client.post(
        f"/api/applications/{application.pk}/withdraw/", {}, format="json"
    )
    assert repeat.status_code == 400
    assert "status" in repeat.json()

    # Approved applications cannot be withdrawn by the student.
    approved = create_application(other_student, position, Application.Status.APPROVED)
    other_response = other_client.post(
        f"/api/applications/{approved.pk}/withdraw/", {}, format="json"
    )
    assert other_response.status_code == 400
    assert Application.objects.get(pk=approved.pk).status == Application.Status.APPROVED


# ---------------------------------------------------------------------------
# Coordinator approval / rejection / cancellation
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_coordinator_approval_generates_request_letter(
    student, coordinator, other_coordinator, uil_admin, advisor, supervisor, company
):
    application = create_application(student, make_position(company))

    # Role and department scope.
    assert logged_in_client("student").post(
        f"/api/applications/{application.pk}/approve/", {}, format="json"
    ).status_code == 403
    for username in ("uil_admin", "advisor", "supervisor"):
        assert logged_in_client(username).post(
            f"/api/applications/{application.pk}/approve/", {}, format="json"
        ).status_code == 403, username
    other_response = logged_in_client("other_coordinator").post(
        f"/api/applications/{application.pk}/approve/", {}, format="json"
    )
    assert other_response.status_code == 404
    coordinator_client = logged_in_client("coordinator")
    assert coordinator_client.post(
        "/api/applications/99999/approve/", {}, format="json"
    ).status_code == 404

    # Eligibility must be ELIGIBLE.
    blocked = coordinator_client.post(
        f"/api/applications/{application.pk}/approve/", {}, format="json"
    )
    assert blocked.status_code == 400
    assert "eligib" in blocked.json()["student"][0].lower()
    assert Application.objects.get(pk=application.pk).status == Application.Status.PENDING

    set_eligibility(student)
    response = coordinator_client.post(
        f"/api/applications/{application.pk}/approve/",
        {"note": "Strong academic record."},
        format="json",
    )
    assert response.status_code == 200, response.content
    body = response.json()
    assert body["status"] == "APPROVED"
    assert body["reviewed_by"] == coordinator.pk
    assert body["reviewed_by_name"] == "Department Coordinator"
    assert body["reviewed_at"] is not None
    assert body["decision_note"] == "Strong academic record."
    assert body["acceptance_letter_document_id"] is None
    assert body["placement"] is None
    document_id = body["request_letter_document_id"]
    assert document_id is not None

    document = Document.objects.get(pk=document_id)
    assert document.document_type == Document.DocumentType.REQUEST_LETTER
    assert document.application_id == application.pk
    assert document.placement_id is None
    assert document.is_generated is True
    assert document.is_late is False
    assert document.uploaded_by_id == coordinator.pk
    assert document.content_type == "application/pdf"
    assert document.original_filename == (
        f"internship-request-letter-application-{application.pk}.pdf"
    )
    assert document.size_bytes > 1000
    assert len(document.sha256) == 64
    assert document.file.name.startswith("documents/")
    assert document.file.name.endswith(".pdf")
    assert document.file.storage.exists(document.file.name)
    with document.file.open("rb") as stored:
        assert stored.read(5) == b"%PDF-"

    approved_audit = AuditLog.objects.get(
        action="application.approved", entity_id=str(application.pk)
    )
    assert approved_audit.actor_id == coordinator.pk
    assert approved_audit.metadata["from"] == "PENDING"
    assert approved_audit.metadata["to"] == "APPROVED"
    assert approved_audit.metadata["reserved_slots"] == 1
    assert approved_audit.metadata["slots"] == 2
    assert approved_audit.metadata["request_letter_document_id"] == document.pk
    assert approved_audit.metadata["superseded_request_letter_ids"] == []

    generated_audit = AuditLog.objects.get(action="document.generated")
    assert generated_audit.entity_id == str(document.pk)
    assert generated_audit.metadata["regenerated"] is False
    assert generated_audit.metadata["superseded_document_ids"] == []
    assert generated_audit.metadata["sha256"] == document.sha256

    notice = Notification.objects.get(recipient=student, title="Application approved")
    assert "Strong academic record." in notice.message
    assert reserved_slots_for(application.position) == 1

    # Repeating approval is rejected.
    repeat = coordinator_client.post(
        f"/api/applications/{application.pk}/approve/", {}, format="json"
    )
    assert repeat.status_code == 400
    assert "status" in repeat.json()
    assert not Notification.objects.filter(recipient=other_coordinator).exists()
    assert not Notification.objects.filter(recipient=uil_admin).exists()
    assert not Notification.objects.filter(recipient=advisor).exists()
    assert not Notification.objects.filter(recipient=supervisor).exists()


@pytest.mark.django_db
def test_approval_blocked_by_inactive_account_position_or_company(
    student, coordinator, company
):
    coordinator_client = logged_in_client("coordinator")

    # Inactive student account.
    set_eligibility(student)
    inactive_app = create_application(student, make_position(company, title="Role A"))
    User.objects.filter(pk=student.pk).update(is_active=False)
    response = coordinator_client.post(
        f"/api/applications/{inactive_app.pk}/approve/", {}, format="json"
    )
    assert response.status_code == 400
    assert "inactive" in response.json()["student"][0].lower()
    User.objects.filter(pk=student.pk).update(is_active=True)

    # Retired position and inactive company (same-department student).
    second_user, _ = make_student(
        student.student_profile.program, username="student8", student_number="AMU/8888/13"
    )
    set_eligibility(second_user)
    position = make_position(company, title="Role B")
    application = create_application(second_user, position)
    Position.objects.filter(pk=position.pk).update(status=Position.Status.RETIRED)
    response = coordinator_client.post(
        f"/api/applications/{application.pk}/approve/", {}, format="json"
    )
    assert response.status_code == 400
    assert "no longer active" in response.json()["position"][0].lower()
    Position.objects.filter(pk=position.pk).update(status=Position.Status.ACTIVE)

    company.is_active = False
    company.save(update_fields=["is_active"])
    response = coordinator_client.post(
        f"/api/applications/{application.pk}/approve/", {}, format="json"
    )
    assert response.status_code == 400
    assert "inactive" in response.json()["position"][0].lower()
    assert Application.objects.get(pk=application.pk).status == Application.Status.PENDING


@pytest.mark.django_db
def test_reject_application_rules(
    student,
    coordinator,
    other_coordinator,
    uil_admin,
    advisor,
    supervisor,
    company,
):
    position = make_position(company)
    pending = create_application(student, position)
    coordinator_client = logged_in_client("coordinator")

    for username in ("student", "uil_admin", "advisor", "supervisor"):
        assert logged_in_client(username).post(
            f"/api/applications/{pending.pk}/reject/", {"note": "No."}, format="json"
        ).status_code == 403, username
    assert logged_in_client("other_coordinator").post(
        f"/api/applications/{pending.pk}/reject/", {"note": "No."}, format="json"
    ).status_code == 404

    empty = coordinator_client.post(
        f"/api/applications/{pending.pk}/reject/", {}, format="json"
    )
    assert empty.status_code == 400
    assert "note" in empty.json()
    blank = coordinator_client.post(
        f"/api/applications/{pending.pk}/reject/", {"note": "   "}, format="json"
    )
    assert blank.status_code == 400
    assert "note" in blank.json()

    response = coordinator_client.post(
        f"/api/applications/{pending.pk}/reject/",
        {"note": "Prerequisite courses not completed."},
        format="json",
    )
    assert response.status_code == 200, response.content
    body = response.json()
    assert body["status"] == "REJECTED"
    assert body["reviewed_by"] == coordinator.pk
    assert body["reviewed_at"] is not None
    assert body["decision_note"] == "Prerequisite courses not completed."
    assert body["request_letter_document_id"] is None

    audit = AuditLog.objects.get(action="application.rejected", entity_id=str(pending.pk))
    assert audit.metadata["from"] == "PENDING"
    assert audit.metadata["to"] == "REJECTED"
    assert audit.metadata["note"] == "Prerequisite courses not completed."
    notice = Notification.objects.get(recipient=student, title="Application rejected")
    assert "Prerequisite courses not completed." in notice.message

    # Rejecting again or approving a rejected application is rejected.
    assert coordinator_client.post(
        f"/api/applications/{pending.pk}/reject/", {"note": "Again."}, format="json"
    ).status_code == 400
    assert coordinator_client.post(
        f"/api/applications/{pending.pk}/approve/", {}, format="json"
    ).status_code == 400
    assert not Notification.objects.filter(recipient=other_coordinator).exists()


@pytest.mark.django_db
def test_cancel_approved_application_releases_slot_and_allows_reapply(
    student, coordinator, other_coordinator, company
):
    set_eligibility(student)
    position = make_position(company)
    application = create_application(student, position, Application.Status.APPROVED)
    coordinator_client = logged_in_client("coordinator")
    assert reserved_slots_for(position) == 1

    assert logged_in_client("student").post(
        f"/api/applications/{application.pk}/cancel/", {"note": "No."}, format="json"
    ).status_code == 403
    assert logged_in_client("other_coordinator").post(
        f"/api/applications/{application.pk}/cancel/", {"note": "No."}, format="json"
    ).status_code == 404
    missing_note = coordinator_client.post(
        f"/api/applications/{application.pk}/cancel/", {}, format="json"
    )
    assert missing_note.status_code == 400

    response = coordinator_client.post(
        f"/api/applications/{application.pk}/cancel/",
        {"note": "Company rescinded the offer."},
        format="json",
    )
    assert response.status_code == 200, response.content
    body = response.json()
    assert body["status"] == "CANCELLED"
    assert body["decision_note"] == "Company rescinded the offer."
    assert body["reviewed_by"] == coordinator.pk
    assert reserved_slots_for(position) == 0

    audit = AuditLog.objects.get(action="application.cancelled", entity_id=str(application.pk))
    assert audit.metadata["from"] == "APPROVED"
    assert audit.metadata["to"] == "CANCELLED"
    assert audit.metadata["auto_cancelled"] is False
    assert audit.metadata["released_reserved_slots"] == 0
    notice = Notification.objects.get(recipient=student, title="Application cancelled")
    assert "Company rescinded the offer." in notice.message

    # The student can re-apply to the same position.
    reapplied = _submit(logged_in_client("student"), position)
    assert reapplied.status_code == 201, reapplied.content
    assert not Notification.objects.filter(recipient=other_coordinator).exists()

    # Cancelling non-approved applications is rejected.
    placed_user, _ = make_student(
        student.student_profile.program, username="student9", student_number="AMU/9990/13"
    )
    rejected = create_application(
        placed_user, make_position(company, title="Role B"), Application.Status.REJECTED
    )
    assert coordinator_client.post(
        f"/api/applications/{rejected.pk}/cancel/", {"note": "No."}, format="json"
    ).status_code == 400
    placed = create_application(
        placed_user, make_position(company, title="Role C"), Application.Status.PLACED
    )
    assert coordinator_client.post(
        f"/api/applications/{placed.pk}/cancel/", {"note": "No."}, format="json"
    ).status_code == 400

    # Once a placement record exists, cancel the placement instead.
    placement_user, _ = make_student(
        student.student_profile.program, username="student10", student_number="AMU/9010/13"
    )
    with_placement = create_application(
        placement_user, make_position(company, title="Role D"), Application.Status.APPROVED
    )
    Placement.objects.create(
        application=with_placement,
        start_date=date(2027, 1, 4),
        end_date=date(2027, 3, 26),
        status=Placement.Status.PENDING_ENDORSEMENT,
    )
    blocked = coordinator_client.post(
        f"/api/applications/{with_placement.pk}/cancel/", {"note": "No."}, format="json"
    )
    assert blocked.status_code == 400
    assert "placement" in blocked.json()["detail"][0].lower()
    assert Application.objects.get(pk=with_placement.pk).status == Application.Status.APPROVED


@pytest.mark.django_db
def test_regenerate_request_letter_supersedes_previous_document(
    student, coordinator, other_coordinator, company
):
    set_eligibility(student)
    position = make_position(company)
    application = create_application(student, position)
    coordinator_client = logged_in_client("coordinator")
    first = coordinator_client.post(
        f"/api/applications/{application.pk}/approve/", {}, format="json"
    )
    assert first.status_code == 200
    first_document_id = first.json()["request_letter_document_id"]

    assert logged_in_client("student").post(
        f"/api/applications/{application.pk}/request-letter/", {}, format="json"
    ).status_code == 403
    assert logged_in_client("other_coordinator").post(
        f"/api/applications/{application.pk}/request-letter/", {}, format="json"
    ).status_code == 404

    regenerated = coordinator_client.post(
        f"/api/applications/{application.pk}/request-letter/", {}, format="json"
    )
    assert regenerated.status_code == 201, regenerated.content
    body = regenerated.json()
    second_document_id = body["id"]
    assert second_document_id != first_document_id
    assert body["document_type"] == "REQUEST_LETTER"
    assert body["is_generated"] is True
    assert body["superseded_at"] is None
    assert body["download_url"] == f"/api/documents/{second_document_id}/download/"
    assert body["uploaded_by_name"] == "Department Coordinator"

    first_document = Document.objects.get(pk=first_document_id)
    assert first_document.superseded_at is not None
    assert first_document.superseded_by_id == second_document_id
    second_document = Document.objects.get(pk=second_document_id)
    assert second_document.superseded_at is None
    assert second_document.superseded_by_id is None

    detail = coordinator_client.get(f"/api/applications/{application.pk}/").json()
    assert detail["request_letter_document_id"] == second_document_id

    audits = AuditLog.objects.filter(action="document.generated").order_by("id")
    assert audits.count() == 2
    assert audits[1].metadata["regenerated"] is True
    assert audits[1].metadata["superseded_document_ids"] == [first_document_id]

    # Pending applications have no request letter to regenerate.
    pending = create_application(
        student, make_position(company, title="Role B"), Application.Status.PENDING
    )
    assert coordinator_client.post(
        f"/api/applications/{pending.pk}/request-letter/", {}, format="json"
    ).status_code == 400

    # Placed applications may regenerate (e.g., after placement is confirmed).
    placed_user, _ = make_student(
        student.student_profile.program, username="student11", student_number="AMU/9011/13"
    )
    placed = create_application(
        placed_user, make_position(company, title="Role C"), Application.Status.PLACED
    )
    assert coordinator_client.post(
        f"/api/applications/{placed.pk}/request-letter/", {}, format="json"
    ).status_code == 201


# ---------------------------------------------------------------------------
# Listing, detail scoping and filters
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_application_list_detail_scoping(
    student,
    other_student,
    coordinator,
    other_coordinator,
    uil_admin,
    advisor,
    supervisor,
    company,
    second_company,
):
    first_position = make_position(company, title="Backend Intern")
    other_position = make_position(second_company, title="Field Research Intern")
    app_se = create_application(student, first_position)
    app_cs = create_application(other_student, other_position)

    assert APIClient().get("/api/applications/").status_code == 403

    uil_client = logged_in_client("uil_admin")
    assert {row["id"] for row in _results(uil_client.get("/api/applications/"))} == {
        app_se.pk,
        app_cs.pk,
    }
    coordinator_client = logged_in_client("coordinator")
    assert [row["id"] for row in _results(coordinator_client.get("/api/applications/"))] == [
        app_se.pk
    ]
    other_coordinator_client = logged_in_client("other_coordinator")
    assert [
        row["id"] for row in _results(other_coordinator_client.get("/api/applications/"))
    ] == [app_cs.pk]
    student_client = logged_in_client("student")
    assert [row["id"] for row in _results(student_client.get("/api/applications/"))] == [
        app_se.pk
    ]
    assert [
        row["id"] for row in _results(logged_in_client("other_student").get("/api/applications/"))
    ] == [app_cs.pk]
    # Advisors see an empty list until assignments exist (Milestone 5); Supervisors have no
    # application access at all.
    advisor_response = logged_in_client("advisor").get("/api/applications/")
    assert advisor_response.status_code == 200
    assert advisor_response.json()["results"] == []
    assert logged_in_client("supervisor").get("/api/applications/").status_code == 403

    # Detail scope.
    assert student_client.get(f"/api/applications/{app_se.pk}/").status_code == 200
    assert student_client.get(f"/api/applications/{app_cs.pk}/").status_code == 404
    assert coordinator_client.get(f"/api/applications/{app_se.pk}/").status_code == 200
    assert coordinator_client.get(f"/api/applications/{app_cs.pk}/").status_code == 404
    assert other_coordinator_client.get(f"/api/applications/{app_se.pk}/").status_code == 404
    assert uil_client.get(f"/api/applications/{app_cs.pk}/").status_code == 200
    assert uil_client.get("/api/applications/99999/").status_code == 404
    assert logged_in_client("advisor").get(
        f"/api/applications/{app_se.pk}/"
    ).status_code == 404
    assert logged_in_client("supervisor").get(
        f"/api/applications/{app_se.pk}/"
    ).status_code == 403


@pytest.mark.django_db
def test_application_list_filters(student, other_student, uil_admin, company, second_company):
    first_position = make_position(company, title="Backend Intern")
    other_position = make_position(second_company, title="Field Research Intern")
    pending = create_application(student, first_position, Application.Status.PENDING)
    rejected = create_application(student, other_position, Application.Status.REJECTED)
    approved = create_application(other_student, other_position, Application.Status.APPROVED)
    client = logged_in_client("uil_admin")

    def ids(**params):
        response = client.get("/api/applications/", params)
        assert response.status_code == 200, response.content
        return {row["id"] for row in response.json()["results"]}

    assert ids() == {pending.pk, rejected.pk, approved.pk}
    assert ids(status="PENDING") == {pending.pk}
    assert ids(status="REJECTED") == {rejected.pk}
    assert ids(position=other_position.pk) == {rejected.pk, approved.pk}
    assert ids(company=company.pk) == {pending.pk}
    assert ids(company=second_company.pk) == {rejected.pk, approved.pk}
    assert ids(search="AMU/5678") == {approved.pk}
    assert ids(search="Student One") == {pending.pk, rejected.pk}
    assert ids(search="Field Research") == {rejected.pk, approved.pk}
    assert ids(search=second_company.name) == {rejected.pk, approved.pk}
    assert client.get("/api/applications/", {"status": "BOGUS"}).status_code == 400
