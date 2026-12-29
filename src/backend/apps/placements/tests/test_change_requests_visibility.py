"""Read scoping, filters and database constraints for company change requests (A-45)."""

import pytest
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.test import APIClient

from apps.applications.tests.helpers import logged_in_client
from apps.documents.models import Document
from apps.logbooks.tests.helpers import make_advised_placement
from apps.placements.models import AdvisorAssignment, PlacementChangeRequest
from apps.placements.tests.change_request_helpers import (
    official_placement,
    submit_change_request,
    target_position,
)


def _results(response):
    assert response.status_code == 200, response.content
    return response.json()["results"]


@pytest.mark.django_db
def test_change_request_list_and_detail_scoping_filters_and_supervisor_forbidden(
    company,
    second_company,
    student,
    other_student,
    coordinator,
    other_coordinator,
    advisor,
    other_advisor,
    uil_admin,
    supervisor,
    other_supervisor,
):
    coordinator_client = logged_in_client("coordinator")
    other_coordinator_client = logged_in_client("other_coordinator")
    student_client = logged_in_client("student")
    other_student_client = logged_in_client("other_student")
    uil_client = logged_in_client("uil_admin")

    placement = official_placement(company, student, coordinator_client, advisor)
    other_created = make_advised_placement(
        second_company,
        other_student,
        other_coordinator_client,
        advisor_user=other_advisor,
        title="NGO Field Intern",
    )
    other_placement_id = other_created["placement_id"]
    target_for_first = target_position(second_company, "First Target")
    target_for_second = target_position(company, "Second Target")

    response = submit_change_request(
        student_client, placement.pk, target_for_first.pk, reason="First reason"
    )
    assert response.status_code == 201, response.content
    first_id = response.json()["id"]

    response = submit_change_request(
        other_student_client,
        other_placement_id,
        target_for_second.pk,
        reason="Second reason",
    )
    assert response.status_code == 201, response.content
    second_id = response.json()["id"]

    # UIL sees every request; list is ordered newest first.
    all_rows = _results(uil_client.get("/api/change-requests/"))
    assert [row["id"] for row in all_rows] == [second_id, first_id]
    assert all_rows[0]["placement"] == other_placement_id
    assert all_rows[0]["placement_status"] == "OFFICIAL"
    assert all_rows[0]["student"]["student_number"] == "AMU/5678/13"
    assert all_rows[0]["current_position"]["title"] == "NGO Field Intern"
    assert all_rows[0]["requested_position"]["title"] == "Second Target"
    assert all_rows[0]["appeal_document"]["document_type"] == "APPEAL_DOCUMENT"
    assert all_rows[0]["appeal_document"]["change_request"] == second_id
    assert all_rows[1]["placement"] == placement.pk
    assert all_rows[1]["student"]["student_number"] == "AMU/1234/13"
    assert all_rows[1]["appeal_document"]["original_filename"] == "appeal.pdf"
    assert uil_client.get(f"/api/change-requests/{first_id}/").status_code == 200
    assert uil_client.get(f"/api/change-requests/{second_id}/").status_code == 200
    assert uil_client.get("/api/change-requests/99999/").status_code == 404

    # Students see only their own requests.
    assert [row["id"] for row in _results(student_client.get("/api/change-requests/"))] == [
        first_id
    ]
    assert [
        row["id"] for row in _results(other_student_client.get("/api/change-requests/"))
    ] == [second_id]
    assert student_client.get(f"/api/change-requests/{first_id}/").status_code == 200
    assert student_client.get(f"/api/change-requests/{second_id}/").status_code == 404
    assert (
        other_student_client.get(f"/api/change-requests/{first_id}/").status_code == 404
    )

    # Coordinators see only requests for students in their own department.
    assert [
        row["id"] for row in _results(coordinator_client.get("/api/change-requests/"))
    ] == [first_id]
    assert [
        row["id"]
        for row in _results(other_coordinator_client.get("/api/change-requests/"))
    ] == [second_id]
    assert coordinator_client.get(f"/api/change-requests/{first_id}/").status_code == 200
    assert coordinator_client.get(f"/api/change-requests/{second_id}/").status_code == 404
    assert (
        other_coordinator_client.get(f"/api/change-requests/{first_id}/").status_code
        == 404
    )

    # Advisors see placements with an assignment row, including historical rows.
    assert [row["id"] for row in _results(logged_in_client("advisor").get(
        "/api/change-requests/"
    ))] == [first_id]
    assert [
        row["id"] for row in _results(logged_in_client("other_advisor").get(
            "/api/change-requests/"
        ))
    ] == [second_id]
    assert logged_in_client("advisor").get(
        f"/api/change-requests/{first_id}/"
    ).status_code == 200
    assert logged_in_client("advisor").get(
        f"/api/change-requests/{second_id}/"
    ).status_code == 404
    assert logged_in_client("other_advisor").get(
        f"/api/change-requests/{first_id}/"
    ).status_code == 404

    AdvisorAssignment.objects.filter(
        placement=placement, advisor=advisor.advisor_profile, is_active=True
    ).update(is_active=False, ended_at=timezone.now())
    assert [row["id"] for row in _results(logged_in_client("advisor").get(
        "/api/change-requests/"
    ))] == [first_id]
    assert logged_in_client("advisor").get(
        f"/api/change-requests/{first_id}/"
    ).status_code == 200
    assert logged_in_client("advisor").get(f"/api/change-requests/{second_id}/").status_code == 404
    assert logged_in_client("advisor").get("/api/change-requests/99999/").status_code == 404

    # Supervisors are forbidden from all change-request reads, including scoped ids.
    for username in ("supervisor", "other_supervisor"):
        client = logged_in_client(username)
        assert client.get("/api/change-requests/").status_code == 403
        assert client.get(f"/api/change-requests/{first_id}/").status_code == 403
    assert APIClient().get("/api/change-requests/").status_code == 403
    assert APIClient().get(f"/api/change-requests/{first_id}/").status_code == 403

    # Filters apply within the caller's scope.
    assert [
        row["id"]
        for row in _results(uil_client.get("/api/change-requests/", {"placement": placement.pk}))
    ] == [first_id]
    assert [
        row["id"]
        for row in _results(
            uil_client.get("/api/change-requests/", {"status": "PENDING"})
        )
    ] == [second_id, first_id]
    assert (
        uil_client.get("/api/change-requests/", {"status": "APPROVED"}).json()["results"]
        == []
    )
    assert (
        uil_client.get("/api/change-requests/", {"status": "BOGUS"}).status_code == 400
    )
    assert uil_client.get("/api/change-requests/", {"placement": "abc"}).status_code == 400
    assert [
        row["id"]
        for row in _results(
            coordinator_client.get("/api/change-requests/", {"placement": other_placement_id})
        )
    ] == []
    assert [
        row["id"]
        for row in _results(
            student_client.get("/api/change-requests/", {"status": "PENDING"})
        )
    ] == [first_id]
    assert not Document.objects.filter(
        document_type=Document.DocumentType.APPEAL_DOCUMENT
    ).exclude(change_request__in=[first_id, second_id]).exists()


@pytest.mark.django_db
def test_change_request_check_constraints(
    company, second_company, student, coordinator, advisor
):
    coordinator_client = logged_in_client("coordinator")
    placement = official_placement(company, student, coordinator_client, advisor)
    target = target_position(second_company, "Constraint Target")
    now = timezone.now()

    pending = PlacementChangeRequest.objects.create(
        placement=placement,
        requested_position=target,
        reason="Valid pending",
    )
    assert pending.status == PlacementChangeRequest.Status.PENDING
    assert pending.coordinator_decision == PlacementChangeRequest.Decision.PENDING
    assert pending.uil_decision == PlacementChangeRequest.Decision.PENDING
    assert str(pending).startswith(f"ChangeRequest #{pending.pk}")

    # At most one open request per placement.
    with pytest.raises(IntegrityError), transaction.atomic():
        PlacementChangeRequest.objects.create(
            placement=placement,
            requested_position=target,
            reason="Duplicate open",
        )
    with pytest.raises(IntegrityError), transaction.atomic():
        PlacementChangeRequest.objects.create(
            placement=placement,
            requested_position=target,
            reason="Duplicate awaiting",
            status=PlacementChangeRequest.Status.AWAITING_UIL,
            coordinator_decision=PlacementChangeRequest.Decision.APPROVED,
            coordinator_decided_by=coordinator,
            coordinator_decided_at=now,
        )

    # State fields must match the status.
    invalid_rows = [
        {
            "status": "AWAITING_UIL",
            "coordinator_decision": "APPROVED",
        },
        {
            "status": "AWAITING_UIL",
            "coordinator_decision": "APPROVED",
            "coordinator_decided_by": coordinator,
        },
        {
            "status": "PENDING",
            "coordinator_decision": "APPROVED",
            "coordinator_decided_by": coordinator,
            "coordinator_decided_at": now,
        },
        {
            "status": "APPROVED",
            "coordinator_decision": "APPROVED",
            "coordinator_decided_by": coordinator,
            "coordinator_decided_at": now,
            "uil_decision": "APPROVED",
        },
        {
            "status": "REJECTED",
            "coordinator_decision": "REJECTED",
        },
        {
            "status": "REJECTED",
            "coordinator_decision": "PENDING",
        },
        {
            "status": "REJECTED",
            "coordinator_decision": "APPROVED",
            "coordinator_decided_by": coordinator,
            "coordinator_decided_at": now,
            "uil_decision": "PENDING",
        },
    ]
    for overrides in invalid_rows:
        with pytest.raises(IntegrityError), transaction.atomic():
            PlacementChangeRequest.objects.create(
                placement=placement,
                requested_position=target,
                reason="Invalid state",
                **overrides,
            )
    with pytest.raises(IntegrityError), transaction.atomic():
        PlacementChangeRequest.objects.filter(pk=pending.pk).update(status="BOGUS")
    with pytest.raises(IntegrityError), transaction.atomic():
        PlacementChangeRequest.objects.filter(pk=pending.pk).update(
            coordinator_decision="MAYBE"
        )
    with pytest.raises(IntegrityError), transaction.atomic():
        PlacementChangeRequest.objects.filter(pk=pending.pk).update(uil_decision="MAYBE")

    # Closed rows release the open-request slot and remain valid.
    PlacementChangeRequest.objects.filter(pk=pending.pk).update(
        status=PlacementChangeRequest.Status.WITHDRAWN
    )
    coordinator_rejected = PlacementChangeRequest.objects.create(
        placement=placement,
        requested_position=target,
        reason="Coordinator rejected",
        status=PlacementChangeRequest.Status.REJECTED,
        coordinator_decision=PlacementChangeRequest.Decision.REJECTED,
        coordinator_decided_by=coordinator,
        coordinator_decided_at=now,
    )
    assert coordinator_rejected.status == PlacementChangeRequest.Status.REJECTED
    awaiting = PlacementChangeRequest.objects.create(
        placement=placement,
        requested_position=target,
        reason="Awaiting UIL",
        status=PlacementChangeRequest.Status.AWAITING_UIL,
        coordinator_decision=PlacementChangeRequest.Decision.APPROVED,
        coordinator_decided_by=coordinator,
        coordinator_decided_at=now,
    )
    assert awaiting.status == PlacementChangeRequest.Status.AWAITING_UIL


@pytest.mark.django_db
def test_appeal_document_owner_check_constraint(
    company, second_company, student, coordinator, advisor
):
    coordinator_client = logged_in_client("coordinator")
    placement = official_placement(company, student, coordinator_client, advisor)
    target = target_position(second_company, "Document Target")
    change_request = PlacementChangeRequest.objects.create(
        placement=placement,
        requested_position=target,
        reason="Document owner test",
    )
    base = {
        "document_type": Document.DocumentType.APPEAL_DOCUMENT,
        "original_filename": "appeal.pdf",
        "file": "documents/test-appeal.pdf",
        "content_type": "application/pdf",
        "size_bytes": 10,
        "sha256": "a" * 64,
    }

    # APPEAL_DOCUMENT must link a change request and no application/placement.
    with pytest.raises(IntegrityError), transaction.atomic():
        Document.objects.create(**base)
    with pytest.raises(IntegrityError), transaction.atomic():
        Document.objects.create(
            **base,
            change_request=change_request,
            application_id=placement.application_id,
        )
    with pytest.raises(IntegrityError), transaction.atomic():
        Document.objects.create(
            **base,
            change_request=change_request,
            placement=placement,
        )
    valid = Document.objects.create(**base, change_request=change_request)
    assert valid.change_request_id == change_request.pk
    assert valid.application_id is None
    assert valid.placement_id is None
