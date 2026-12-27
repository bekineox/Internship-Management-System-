"""Placement model constraints, scoping, cancellation and endorsement tests (FR-10)."""

from datetime import date

import pytest
from django.db import IntegrityError, transaction
from django.test import override_settings
from rest_framework.test import APIClient

from apps.applications.models import Application
from apps.applications.tests.helpers import (
    create_application,
    create_placement,
    logged_in_client,
    make_position,
    make_student,
    set_eligibility,
)
from apps.audit.models import AuditLog
from apps.notifications.models import Notification
from apps.opportunities.selectors import reserved_slots_for
from apps.placements.models import Placement


def _results(response):
    assert response.status_code == 200, response.content
    return response.json()["results"]


def _cancel(client, placement_id, reason):
    return client.post(
        f"/api/placements/{placement_id}/cancel/", {"reason": reason}, format="json"
    )


# ---------------------------------------------------------------------------
# Model constraints
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_placement_check_constraints(student, company):
    profile = student.student_profile
    set_eligibility(student)
    position = make_position(company)
    first_app = create_application(student, position, Application.Status.APPROVED)
    start = date(2027, 1, 4)
    end = date(2027, 3, 26)

    with pytest.raises(IntegrityError), transaction.atomic():
        Placement.objects.create(application=first_app, start_date=start, end_date=start)
    with pytest.raises(IntegrityError), transaction.atomic():
        Placement.objects.create(
            application=first_app, start_date=end, end_date=start
        )
    with pytest.raises(IntegrityError), transaction.atomic():
        Placement.objects.create(
            application=first_app,
            start_date=start,
            end_date=end,
            report_deadline=date(2026, 12, 31),
        )
    assert Placement.objects.count() == 0

    placement = Placement.objects.create(
        application=first_app, start_date=start, end_date=end, report_deadline=start
    )
    assert placement.status == Placement.Status.OFFICIAL
    with pytest.raises(IntegrityError), transaction.atomic():
        Placement.objects.filter(pk=placement.pk).update(status="BOGUS")
    with pytest.raises(IntegrityError), transaction.atomic():
        Placement.objects.create(
            application=first_app, start_date=start, end_date=end
        )

    second_user, second_profile = make_student(
        profile.program, username="student_b", student_number="AMU/2222/13"
    )
    second_app = create_application(
        second_user,
        make_position(company, title="Role B"),
        Application.Status.APPROVED,
    )
    second = Placement.objects.create(
        application=second_app, start_date=start, end_date=end
    )
    with pytest.raises(IntegrityError), transaction.atomic():
        Placement.objects.create(application=second_app, start_date=start, end_date=end)
    assert second.application_id == second_app.pk
    assert second_profile.student_number == "AMU/2222/13"


# ---------------------------------------------------------------------------
# Listing and scoping
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_placement_list_detail_scoping(
    student,
    other_student,
    coordinator,
    other_coordinator,
    uil_admin,
    advisor,
    other_advisor,
    supervisor,
    other_supervisor,
    company,
    second_company,
):
    coordinator_client = logged_in_client("coordinator")
    other_coordinator_client = logged_in_client("other_coordinator")
    created_se = create_placement(company, student, coordinator_client)
    created_cs = create_placement(
        second_company,
        other_student,
        other_coordinator_client,
        title="Field Research Intern",
    )
    placement_se = created_se["placement"]
    placement_cs = created_cs["placement"]
    assert placement_se["status"] == "OFFICIAL"
    assert placement_cs["status"] == "OFFICIAL"

    assert APIClient().get("/api/placements/").status_code == 403

    uil_client = logged_in_client("uil_admin")
    uil_list = _results(uil_client.get("/api/placements/"))
    assert {row["id"] for row in uil_list} == {placement_se["id"], placement_cs["id"]}
    first_row = next(row for row in uil_list if row["id"] == placement_se["id"])
    assert first_row["student"]["student_number"] == "AMU/1234/13"
    assert first_row["student"]["department"]["code"] == "SE"
    assert first_row["position"]["company"]["id"] == company.pk
    assert first_row["verified_by_name"] == "Department Coordinator"
    assert first_row["uil_endorsed_by"] is None
    assert first_row["uil_endorsed_by_name"] is None
    assert first_row["cancellation_reason"] == ""
    assert first_row["report_deadline"] is None
    assert "created_at" in first_row and "updated_at" in first_row

    assert [row["id"] for row in _results(coordinator_client.get("/api/placements/"))] == [
        placement_se["id"]
    ]
    assert [
        row["id"] for row in _results(other_coordinator_client.get("/api/placements/"))
    ] == [placement_cs["id"]]
    assert [row["id"] for row in _results(logged_in_client("student").get("/api/placements/"))] == [
        placement_se["id"]
    ]
    assert [
        row["id"] for row in _results(logged_in_client("other_student").get("/api/placements/"))
    ] == [placement_cs["id"]]
    supervisor_list = _results(logged_in_client("supervisor").get("/api/placements/"))
    assert [row["id"] for row in supervisor_list] == [placement_se["id"]]
    assert [
        row["id"] for row in _results(logged_in_client("other_supervisor").get("/api/placements/"))
    ] == [placement_cs["id"]]
    for username in ("advisor", "other_advisor"):
        response = logged_in_client(username).get("/api/placements/")
        assert response.status_code == 200
        assert response.json()["results"] == []

    # Detail scope.
    assert uil_client.get(f"/api/placements/{placement_se['id']}/").status_code == 200
    assert uil_client.get(f"/api/placements/{placement_cs['id']}/").status_code == 200
    assert uil_client.get("/api/placements/99999/").status_code == 404
    assert coordinator_client.get(f"/api/placements/{placement_se['id']}/").status_code == 200
    assert coordinator_client.get(f"/api/placements/{placement_cs['id']}/").status_code == 404
    assert other_coordinator_client.get(
        f"/api/placements/{placement_se['id']}/"
    ).status_code == 404
    assert logged_in_client("student").get(
        f"/api/placements/{placement_cs['id']}/"
    ).status_code == 404
    assert logged_in_client("student").get(
        f"/api/placements/{placement_se['id']}/"
    ).status_code == 200
    assert logged_in_client("supervisor").get(
        f"/api/placements/{placement_cs['id']}/"
    ).status_code == 404
    assert logged_in_client("other_supervisor").get(
        f"/api/placements/{placement_cs['id']}/"
    ).status_code == 200
    assert logged_in_client("advisor").get(
        f"/api/placements/{placement_se['id']}/"
    ).status_code == 404

    # Filters (UIL sees everything).
    filtered = uil_client.get("/api/placements/", {"status": "OFFICIAL"})
    assert {row["id"] for row in _results(filtered)} == {
        placement_se["id"],
        placement_cs["id"],
    }
    cancelled_filter = uil_client.get("/api/placements/", {"status": "CANCELLED"})
    assert _results(cancelled_filter) == []
    assert [
        row["id"] for row in _results(uil_client.get("/api/placements/", {"company": company.pk}))
    ] == [placement_se["id"]]
    assert [
        row["id"]
        for row in _results(
            uil_client.get("/api/placements/", {"company": second_company.pk})
        )
    ] == [placement_cs["id"]]
    assert [
        row["id"] for row in _results(uil_client.get("/api/placements/", {"search": "AMU/5678"}))
    ] == [placement_cs["id"]]
    assert [
        row["id"] for row in _results(uil_client.get("/api/placements/", {"search": "Student One"}))
    ] == [placement_se["id"]]
    assert [
        row["id"]
        for row in _results(uil_client.get("/api/placements/", {"search": "Field Research"}))
    ] == [placement_cs["id"]]
    assert uil_client.get("/api/placements/", {"status": "BOGUS"}).status_code == 400


# ---------------------------------------------------------------------------
# Cancellation
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_cancel_official_placement_releases_slot_and_allows_reapply(
    student, coordinator, other_coordinator, uil_admin, advisor, supervisor, company
):
    coordinator_client = logged_in_client("coordinator")
    created = create_placement(company, student, coordinator_client)
    placement_id = created["placement"]["id"]
    application_id = created["application_id"]
    position = created["position"]
    assert reserved_slots_for(position) == 1

    # Role and scope checks.
    unauthenticated = APIClient().post(
        f"/api/placements/{placement_id}/cancel/", {"reason": "No."}, format="json"
    )
    assert unauthenticated.status_code == 403
    for username in ("student", "uil_admin", "advisor", "supervisor"):
        response = _cancel(logged_in_client(username), placement_id, "No.")
        assert response.status_code == 403, username
    assert _cancel(logged_in_client("other_coordinator"), placement_id, "No.").status_code == 404
    assert _cancel(coordinator_client, 99999, "No.").status_code == 404

    # Reason validation.
    assert coordinator_client.post(
        f"/api/placements/{placement_id}/cancel/", {}, format="json"
    ).status_code == 400
    assert _cancel(coordinator_client, placement_id, "   ").status_code == 400
    assert Placement.objects.get(pk=placement_id).status == Placement.Status.OFFICIAL

    reason = "Company withdrew the offer."
    response = _cancel(coordinator_client, placement_id, reason)
    assert response.status_code == 200, response.content
    body = response.json()
    assert body["status"] == "CANCELLED"
    assert body["cancelled_at"] is not None
    assert body["cancellation_reason"] == reason
    assert body["application"] == application_id
    assert body["verified_by"] == coordinator.pk

    placement = Placement.objects.get(pk=placement_id)
    assert placement.status == Placement.Status.CANCELLED
    application = Application.objects.get(pk=application_id)
    assert application.status == Application.Status.CANCELLED
    assert application.decision_note == reason
    assert application.reviewed_by_id == coordinator.pk
    assert application.reviewed_at is not None
    assert reserved_slots_for(position) == 0

    audit = AuditLog.objects.get(action="placement.cancelled", entity_id=str(placement_id))
    assert audit.actor_id == coordinator.pk
    assert audit.metadata["placement_from"] == "OFFICIAL"
    assert audit.metadata["placement_to"] == "CANCELLED"
    assert audit.metadata["application_from"] == "PLACED"
    assert audit.metadata["application_to"] == "CANCELLED"
    assert audit.metadata["reason"] == reason
    assert audit.metadata["reserved_slots_before"] == 1
    assert audit.metadata["reserved_slots_after"] == 0
    assert audit.metadata["slots"] == 2

    notice = Notification.objects.get(recipient=student, title="Placement cancelled")
    assert notice.category == Notification.Category.PLACEMENT
    assert reason in notice.message
    assert "apply to other positions" in notice.message

    # The released slot lets the student apply to the same position again (new row).
    student_client = created["student_client"]
    reapply = student_client.post(
        "/api/applications/", {"position": position.pk}, format="json"
    )
    assert reapply.status_code == 201, reapply.content
    assert reapply.json()["id"] != application_id
    assert reapply.json()["status"] == "PENDING"

    # Cancelling again or endorsing a cancelled placement is rejected.
    repeat = _cancel(coordinator_client, placement_id, "Again.")
    assert repeat.status_code == 400
    assert "status" in repeat.json()
    endorse = logged_in_client("uil_admin").post(
        f"/api/placements/{placement_id}/endorse/", {}, format="json"
    )
    assert endorse.status_code == 400
    assert "status" in endorse.json()


@pytest.mark.django_db
@override_settings(REQUIRE_UIL_PLACEMENT_ENDORSEMENT=True)
def test_cancel_pending_endorsement_placement(student, coordinator, company):
    coordinator_client = logged_in_client("coordinator")
    created = create_placement(company, student, coordinator_client)
    placement_id = created["placement"]["id"]
    application_id = created["application_id"]
    position = created["position"]
    assert created["placement"]["status"] == "PENDING_ENDORSEMENT"
    assert Application.objects.get(pk=application_id).status == Application.Status.APPROVED
    assert reserved_slots_for(position) == 1

    reason = "Student declined the offer."
    response = _cancel(coordinator_client, placement_id, reason)
    assert response.status_code == 200, response.content
    assert response.json()["status"] == "CANCELLED"
    assert Application.objects.get(pk=application_id).status == Application.Status.CANCELLED
    assert reserved_slots_for(position) == 0

    audit = AuditLog.objects.get(action="placement.cancelled", entity_id=str(placement_id))
    assert audit.metadata["placement_from"] == "PENDING_ENDORSEMENT"
    assert audit.metadata["application_from"] == "APPROVED"
    assert audit.metadata["reserved_slots_before"] == 1
    assert audit.metadata["reserved_slots_after"] == 0
    assert Notification.objects.filter(recipient=student, title="Placement cancelled").exists()

    # Student can apply again after cancellation.
    reapply = created["student_client"].post(
        "/api/applications/", {"position": position.pk}, format="json"
    )
    assert reapply.status_code == 201, reapply.content


@pytest.mark.django_db
def test_completed_placement_cannot_be_cancelled(student, coordinator, company):
    coordinator_client = logged_in_client("coordinator")
    created = create_placement(company, student, coordinator_client)
    placement_id = created["placement"]["id"]
    Placement.objects.filter(pk=placement_id).update(status=Placement.Status.COMPLETED)

    response = _cancel(coordinator_client, placement_id, "Trying to cancel completed.")
    assert response.status_code == 400
    assert "status" in response.json()
    placement = Placement.objects.get(pk=placement_id)
    assert placement.status == Placement.Status.COMPLETED
    application = Application.objects.get(pk=created["application_id"])
    assert application.status == Application.Status.PLACED
    assert reserved_slots_for(created["position"]) == 1
