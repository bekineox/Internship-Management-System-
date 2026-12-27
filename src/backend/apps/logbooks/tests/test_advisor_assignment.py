"""Advisor assignment/reassignment, history, scoping and cancellation (FR-11, FR-13, A-33)."""

import pytest
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import Advisor
from apps.applications.models import Application
from apps.applications.tests.helpers import logged_in_client, make_position
from apps.audit.models import AuditLog
from apps.documents.models import Document
from apps.logbooks.tests.helpers import (
    assign_advisor,
    make_advised_placement,
    make_advisor,
)
from apps.notifications.models import Notification
from apps.placements.models import AdvisorAssignment, Placement


def _assign(client, placement_id, payload):
    return client.post(
        f"/api/placements/{placement_id}/advisor/", payload, format="json"
    )


def _history(client, placement_id):
    return client.get(f"/api/placements/{placement_id}/advisor-assignments/")


# ---------------------------------------------------------------------------
# Model constraints
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_advisor_assignment_model_constraints(
    student, coordinator, advisor, department, company
):
    coordinator_client = logged_in_client("coordinator")
    created = make_advised_placement(company, student, coordinator_client)
    placement = Placement.objects.get(pk=created["placement_id"])
    profile = advisor.advisor_profile

    with pytest.raises(IntegrityError), transaction.atomic():
        AdvisorAssignment.objects.create(
            placement=placement,
            advisor=profile,
            is_active=True,
            ended_at=timezone.now(),
        )
    with pytest.raises(IntegrityError), transaction.atomic():
        AdvisorAssignment.objects.create(
            placement=placement, advisor=profile, is_active=False
        )

    closed = AdvisorAssignment.objects.create(
        placement=placement,
        advisor=profile,
        is_active=False,
        ended_at=timezone.now(),
    )
    # Only one active row per placement.
    active = AdvisorAssignment.objects.create(
        placement=placement, advisor=profile, is_active=True
    )
    with pytest.raises(IntegrityError), transaction.atomic():
        AdvisorAssignment.objects.create(
            placement=placement, advisor=profile, is_active=True
        )
    assert active.pk != closed.pk
    assert AdvisorAssignment.objects.filter(placement=placement).count() == 2


# ---------------------------------------------------------------------------
# Assign / reassign workflow
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_assign_advisor_workflow_notifications_and_audit(
    student,
    coordinator,
    other_coordinator,
    advisor,
    other_advisor,
    uil_admin,
    supervisor,
    company,
):
    coordinator_client = logged_in_client("coordinator")
    created = make_advised_placement(company, student, coordinator_client)
    placement_id = created["placement_id"]

    # Initially unassigned.
    response = coordinator_client.get(f"/api/placements/{placement_id}/")
    assert response.status_code == 200
    assert response.json()["advisor"] is None

    # Non-coordinators are forbidden; other-department coordinator gets 404.
    payload = {"advisor": advisor.advisor_profile.pk}
    assert APIClient().post(
        f"/api/placements/{placement_id}/advisor/", payload, format="json"
    ).status_code == 403
    for username in ("student", "advisor", "supervisor", "uil_admin"):
        assert _assign(logged_in_client(username), placement_id, payload).status_code == 403
    assert _assign(
        logged_in_client("other_coordinator"), placement_id, payload
    ).status_code == 404
    assert _assign(coordinator_client, 99999, payload).status_code == 404

    # Missing / invalid / other-department / inactive advisor -> field-keyed 400.
    assert _assign(coordinator_client, placement_id, {}).status_code == 400
    for advisor_id in (other_advisor.advisor_profile.pk, 99999):
        response = _assign(coordinator_client, placement_id, {"advisor": advisor_id})
        assert response.status_code == 400
        assert "advisor" in response.json()
    inactive_user, inactive_profile = make_advisor(
        coordinator.coordinator_profile.department, "inactive_advisor"
    )
    inactive_user.is_active = False
    inactive_user.save(update_fields=["is_active"])
    response = _assign(coordinator_client, placement_id, {"advisor": inactive_profile.pk})
    assert response.status_code == 400
    assert "advisor" in response.json()
    assert AdvisorAssignment.objects.count() == 0

    # Assign active same-department advisor.
    response = _assign(coordinator_client, placement_id, payload)
    assert response.status_code == 200, response.content
    body = response.json()
    assert body["advisor"]["advisor"] == advisor.advisor_profile.pk
    assert body["advisor"]["advisor_name"] == advisor.full_name
    assert body["advisor"]["is_active"] is True
    assert body["advisor"]["assigned_by"] == coordinator.pk
    assert body["advisor"]["change_reason"] == ""

    assignment = AdvisorAssignment.objects.get(placement_id=placement_id)
    assert assignment.is_active is True
    assert assignment.ended_at is None
    assert assignment.assigned_by_id == coordinator.pk

    audit = AuditLog.objects.get(action="placement.advisor_assigned")
    assert audit.actor_id == coordinator.pk
    assert audit.entity_id == str(placement_id)
    assert audit.metadata["reassigned"] is False
    assert audit.metadata["advisor_id"] == advisor.advisor_profile.pk
    assert audit.metadata["previous_advisor_id"] is None

    advisor_notice = Notification.objects.get(
        recipient=advisor, category=Notification.Category.PLACEMENT
    )
    assert "now the academic advisor" in advisor_notice.message
    student_notice = Notification.objects.get(
        recipient=student,
        category=Notification.Category.PLACEMENT,
        title="Academic advisor assigned",
    )
    assert "advisor is now" in student_notice.message
    assert not Notification.objects.filter(recipient=other_advisor).exists()

    # Assigning the same advisor again is rejected.
    again = _assign(coordinator_client, placement_id, payload)
    assert again.status_code == 400
    assert "advisor" in again.json()
    assert AdvisorAssignment.objects.count() == 1
    assert AdvisorAssignment.objects.filter(is_active=True).count() == 1


@pytest.mark.django_db
def test_reassign_advisor_history_notifications_and_audit(
    student,
    other_student,
    coordinator,
    other_coordinator,
    advisor,
    other_advisor,
    other_supervisor,
    supervisor,
    uil_admin,
    department,
    company,
):
    coordinator_client = logged_in_client("coordinator")
    created = make_advised_placement(
        company, student, coordinator_client, advisor_user=advisor
    )
    placement_id = created["placement_id"]
    second_advisor, second_profile = make_advisor(department, "second_advisor")
    first_assignment = AdvisorAssignment.objects.get(placement_id=placement_id)

    # Reassignment requires a non-empty reason.
    for payload in (
        {"advisor": second_profile.pk},
        {"advisor": second_profile.pk, "reason": "   "},
    ):
        response = _assign(coordinator_client, placement_id, payload)
        assert response.status_code == 400
        assert "reason" in response.json()
    assert AdvisorAssignment.objects.filter(placement_id=placement_id).count() == 1
    assert AdvisorAssignment.objects.get(pk=first_assignment.pk).is_active is True

    # Reassign with reason closes the old row and inserts a new active row.
    response = _assign(
        coordinator_client,
        placement_id,
        {"advisor": second_profile.pk, "reason": "Original advisor on sabbatical."},
    )
    assert response.status_code == 200, response.content
    assert response.json()["advisor"]["advisor"] == second_profile.pk
    assert response.json()["advisor"]["change_reason"] == "Original advisor on sabbatical."

    first_assignment.refresh_from_db()
    assert first_assignment.is_active is False
    assert first_assignment.ended_at is not None
    rows = list(
        AdvisorAssignment.objects.filter(placement_id=placement_id).order_by("id")
    )
    assert len(rows) == 2
    assert rows[0].pk == first_assignment.pk
    assert rows[1].advisor_id == second_profile.pk
    assert rows[1].is_active is True

    audit = (
        AuditLog.objects.filter(action="placement.advisor_assigned")
        .order_by("id")
        .last()
    )
    assert audit.metadata["reassigned"] is True
    assert audit.metadata["previous_advisor_id"] == advisor.advisor_profile.pk
    assert audit.metadata["advisor_id"] == second_profile.pk
    assert audit.metadata["reason"] == "Original advisor on sabbatical."

    # New advisor, previous advisor (still active) and student are notified.
    assert Notification.objects.filter(
        recipient=second_advisor, title__icontains="reassigned to you"
    ).exists()
    assert Notification.objects.filter(
        recipient=advisor, title__icontains="reassigned"
    ).exists()
    assert Notification.objects.filter(
        recipient=student, title="Academic advisor changed"
    ).exists()

    # History is visible to everyone who can see the placement, ordered oldest first.
    expected_ids = [first_assignment.pk, rows[1].pk]
    for username in ("coordinator", "student", "advisor", "second_advisor", "uil_admin"):
        response = _history(logged_in_client(username), placement_id)
        assert response.status_code == 200, username
        history = response.json()["results"]
        assert [row["id"] for row in history] == expected_ids
        assert [row["is_active"] for row in history] == [False, True]
    # Supervisor at the company can also read history; other roles/companies cannot.
    assert _history(logged_in_client("supervisor"), placement_id).status_code == 200
    assert _history(logged_in_client("other_coordinator"), placement_id).status_code == 404
    assert _history(logged_in_client("other_advisor"), placement_id).status_code == 404
    assert _history(logged_in_client("other_supervisor"), placement_id).status_code == 404
    assert _history(logged_in_client("other_student"), placement_id).status_code == 404
    assert APIClient().get(
        f"/api/placements/{placement_id}/advisor-assignments/"
    ).status_code == 403
    assert _history(logged_in_client("uil_admin"), 99999).status_code == 404


@pytest.mark.django_db
def test_assign_advisor_only_for_official_placement(
    student, coordinator, advisor, company
):
    coordinator_client = logged_in_client("coordinator")
    created = make_advised_placement(company, student, coordinator_client)
    placement = Placement.objects.get(pk=created["placement_id"])
    for status in (
        Placement.Status.PENDING_ENDORSEMENT,
        Placement.Status.COMPLETED,
        Placement.Status.CANCELLED,
    ):
        Placement.objects.filter(pk=placement.pk).update(status=status)
        response = _assign(
            coordinator_client,
            placement.pk,
            {"advisor": advisor.advisor_profile.pk},
        )
        assert response.status_code == 400, status
        assert "status" in response.json()
    assert AdvisorAssignment.objects.count() == 0


@pytest.mark.django_db
def test_cancel_placement_closes_active_assignment(
    student, coordinator, advisor, company
):
    coordinator_client = logged_in_client("coordinator")
    created = make_advised_placement(
        company, student, coordinator_client, advisor_user=advisor
    )
    placement_id = created["placement_id"]
    assignment = AdvisorAssignment.objects.get(placement_id=placement_id, is_active=True)

    response = coordinator_client.post(
        f"/api/placements/{placement_id}/cancel/",
        {"reason": "Company withdrew the offer."},
        format="json",
    )
    assert response.status_code == 200, response.content
    assert response.json()["advisor"] is None
    assignment.refresh_from_db()
    assert assignment.is_active is False
    assert assignment.ended_at is not None

    audit = AuditLog.objects.get(
        action="placement.cancelled", entity_id=str(placement_id)
    )
    assert audit.metadata["ended_advisor_assignment_ids"] == [assignment.pk]

    # Advisor still has historical read access to the cancelled placement.
    response = logged_in_client("advisor").get(f"/api/placements/{placement_id}/")
    assert response.status_code == 200
    assert response.json()["status"] == "CANCELLED"


# ---------------------------------------------------------------------------
# Advisor-scoped placements / applications / documents
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_advisor_scoped_placement_application_and_document_access(
    student, coordinator, advisor, other_advisor, supervisor, department, company
):
    coordinator_client = logged_in_client("coordinator")
    created = make_advised_placement(
        company, student, coordinator_client, advisor_user=advisor
    )
    placement_id = created["placement_id"]
    application_id = created["application_id"]
    request_letter = Document.objects.get(
        application_id=application_id,
        document_type=Document.DocumentType.REQUEST_LETTER,
    )
    other_advisor_client = logged_in_client("other_advisor")
    advisor_client = logged_in_client("advisor")

    # Assigned advisor sees the placement, its application and its documents.
    response = advisor_client.get("/api/placements/")
    assert response.status_code == 200
    assert [row["id"] for row in response.json()["results"]] == [placement_id]
    assert advisor_client.get(f"/api/placements/{placement_id}/").status_code == 200
    assert advisor_client.get("/api/applications/").status_code == 200
    assert [
        row["id"] for row in advisor_client.get("/api/applications/").json()["results"]
    ] == [application_id]
    assert advisor_client.get(f"/api/applications/{application_id}/").status_code == 200
    assert (
        advisor_client.get(f"/api/documents/{request_letter.pk}/download/").status_code
        == 200
    )

    # Unassigned advisor sees nothing.
    assert other_advisor_client.get("/api/placements/").json()["results"] == []
    assert other_advisor_client.get(f"/api/placements/{placement_id}/").status_code == 404
    assert other_advisor_client.get("/api/applications/").json()["results"] == []
    assert (
        other_advisor_client.get(f"/api/applications/{application_id}/").status_code
        == 404
    )
    assert (
        other_advisor_client.get(
            f"/api/documents/{request_letter.pk}/download/"
        ).status_code
        == 404
    )

    # Reassignment preserves historical read access for the previous advisor.
    second_advisor, second_profile = make_advisor(department, "second_advisor")
    response = assign_advisor(
        coordinator_client,
        placement_id,
        second_advisor,
        reason="Workload rebalance.",
    )
    assert response.status_code == 200, response.content
    second_client = logged_in_client("second_advisor")

    for client in (advisor_client, second_client):
        assert client.get(f"/api/placements/{placement_id}/").status_code == 200
        assert client.get(f"/api/applications/{application_id}/").status_code == 200
        assert (
            client.get(f"/api/documents/{request_letter.pk}/download/").status_code == 200
        )

    # Other-department advisor still sees nothing; supervisor sees placement but no docs.
    assert (
        other_advisor_client.get(f"/api/placements/{placement_id}/").status_code == 404
    )
    supervisor_client = logged_in_client("supervisor")
    assert supervisor_client.get(f"/api/placements/{placement_id}/").status_code == 200
    assert (
        supervisor_client.get(f"/api/documents/{request_letter.pk}/download/").status_code
        == 404
    )


@pytest.mark.django_db
def test_related_application_manager_unchanged(
    student, coordinator, company, advisor
):
    """Sanity check helper: application relationship still resolves the placement."""
    coordinator_client = logged_in_client("coordinator")
    created = make_advised_placement(company, student, coordinator_client)
    application = Application.objects.get(pk=created["application_id"])
    assert application.status == Application.Status.PLACED
    assert application.placement.pk == created["placement_id"]
    assert Advisor.objects.filter(user=advisor).exists()
    assert make_position(company).slots == 2
