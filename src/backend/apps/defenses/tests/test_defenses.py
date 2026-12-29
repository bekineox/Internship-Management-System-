"""Defense scheduling, outcome, cancellation, RBAC and constraints (FR-18, A-07, A-42)."""

from datetime import UTC, datetime, timedelta

import pytest
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.test import APIClient

from apps.applications.tests.helpers import logged_in_client
from apps.audit.models import AuditLog
from apps.defenses.models import Defense
from apps.logbooks.tests.helpers import (
    assign_advisor,
    make_advised_placement,
    make_advisor,
)
from apps.notifications.models import Notification
from apps.placements.models import AdvisorAssignment, Placement


def _placement_for(company, student, coordinator_client, *, advisor_user=None):
    created = make_advised_placement(
        company, student, coordinator_client, advisor_user=advisor_user
    )
    return Placement.objects.select_related(
        "application__student__user",
        "application__position__company",
    ).get(pk=created["placement_id"])


def _schedule(client, placement_id, **overrides):
    payload = {
        "scheduled_at": "2027-01-05T09:00:00+03:00",
        "venue": "Block B Hall 201",
    }
    payload.update(overrides)
    return client.post(
        f"/api/placements/{placement_id}/defenses/", payload, format="json"
    )


def _complete(client, defense_id, **payload):
    return client.post(f"/api/defenses/{defense_id}/complete/", payload, format="json")


def _cancel(client, defense_id, **payload):
    return client.post(f"/api/defenses/{defense_id}/cancel/", payload, format="json")


@pytest.mark.django_db
def test_schedule_defense_notifications_audit_and_local_time(
    company, student, coordinator, advisor
):
    coordinator_client = logged_in_client("coordinator")
    placement = _placement_for(
        company, student, coordinator_client, advisor_user=advisor
    )
    scheduled_at = datetime(2027, 1, 5, 21, 30, tzinfo=UTC)

    response = _schedule(
        coordinator_client,
        placement.pk,
        scheduled_at=scheduled_at.isoformat(),
        venue="  Block B Hall 201  ",
        notes="Bring the final report.",
    )
    assert response.status_code == 201, response.content
    body = response.json()
    defense_id = body["id"]
    assert body["placement"] == placement.pk
    assert body["placement_status"] == Placement.Status.OFFICIAL
    assert body["status"] == Defense.Status.SCHEDULED
    assert body["outcome"] is None
    assert body["venue"] == "Block B Hall 201"
    assert body["notes"] == "Bring the final report."
    assert body["student"]["student_number"] == student.student_profile.student_number
    assert body["position"]["company"]["name"] == company.name
    assert body["scheduled_by"] == coordinator.pk
    assert body["scheduled_by_name"] == coordinator.full_name
    assert body["scheduled_at"].startswith("2027-01-06T00:30:00")
    assert body["scheduled_local_at"].startswith("2027-01-06T00:30:00+03:00")

    audit = AuditLog.objects.get(action="defense.scheduled", entity_id=str(defense_id))
    assert audit.actor_id == coordinator.pk
    assert audit.metadata["placement_id"] == placement.pk
    assert datetime.fromisoformat(audit.metadata["scheduled_at"]) == scheduled_at
    assert audit.metadata["venue"] == "Block B Hall 201"

    defense_notices = Notification.objects.filter(category=Notification.Category.DEFENSE)
    assert defense_notices.count() == 2
    recipients = {notice.recipient_id for notice in defense_notices}
    assert recipients == {student.pk, advisor.pk}
    for notice in defense_notices:
        assert notice.title == "Defense scheduled"
        assert "Block B Hall 201" in notice.message
        assert "2027-01-06T00:30:00+03:00" in notice.message

    # Second open attempt is rejected while the scheduled one exists.
    response = _schedule(coordinator_client, placement.pk)
    assert response.status_code == 400
    assert "placement" in response.json()
    assert Defense.objects.filter(placement=placement).count() == 1


@pytest.mark.django_db
def test_schedule_defense_validation_and_permissions(
    company,
    student,
    other_student,
    coordinator,
    other_coordinator,
    supervisor,
    advisor,
    uil_admin,
):
    coordinator_client = logged_in_client("coordinator")
    placement = _placement_for(company, student, coordinator_client)
    url = f"/api/placements/{placement.pk}/defenses/"

    for username in ("student", "advisor", "supervisor", "uil_admin"):
        assert _schedule(logged_in_client(username), placement.pk).status_code == 403
    assert APIClient().post(url, {}, format="json").status_code == 403

    other_coordinator_client = logged_in_client("other_coordinator")
    assert _schedule(other_coordinator_client, placement.pk).status_code == 404
    assert _schedule(coordinator_client, 99999).status_code == 404

    for payload, field in (
        ({"scheduled_at": "2027-01-05T09:00:00+03:00", "venue": "   "}, "venue"),
        ({"scheduled_at": "2027-01-05T09:00:00+03:00"}, "venue"),
        ({"venue": "Hall 1"}, "scheduled_at"),
        ({"scheduled_at": "not-a-date", "venue": "Hall 1"}, "scheduled_at"),
        (
            {
                "scheduled_at": "2027-01-05T09:00:00+03:00",
                "venue": "Hall 1",
                "notes": "x" * 5001,
            },
            "notes",
        ),
    ):
        response = coordinator_client.post(url, payload, format="json")
        assert response.status_code == 400, payload
        assert field in response.json(), (field, response.content)
    assert Defense.objects.count() == 0

    # Only OFFICIAL placements can be scheduled.
    Placement.objects.filter(pk=placement.pk).update(status=Placement.Status.CANCELLED)
    response = _schedule(coordinator_client, placement.pk)
    assert response.status_code == 400
    assert "status" in response.json()

    # An inactive active-advisor user is not notified; the student still is.
    Placement.objects.filter(pk=placement.pk).update(status=Placement.Status.OFFICIAL)
    assign_advisor(coordinator_client, placement.pk, advisor)
    advisor.is_active = False
    advisor.save(update_fields=["is_active"])
    response = _schedule(coordinator_client, placement.pk)
    assert response.status_code == 201, response.content
    defense_notices = Notification.objects.filter(
        category=Notification.Category.DEFENSE, title="Defense scheduled"
    )
    assert [notice.recipient_id for notice in defense_notices] == [student.pk]


@pytest.mark.django_db
def test_complete_defense_outcome_history_and_notifications(
    company, student, coordinator, advisor
):
    coordinator_client = logged_in_client("coordinator")
    placement = _placement_for(
        company, student, coordinator_client, advisor_user=advisor
    )
    first = _schedule(
        coordinator_client, placement.pk, notes="Initial notes"
    ).json()

    response = _complete(
        coordinator_client,
        first["id"],
        outcome="PASSED",
        notes="  Strong presentation  ",
    )
    assert response.status_code == 200, response.content
    body = response.json()
    assert body["status"] == Defense.Status.COMPLETED
    assert body["outcome"] == "PASSED"
    assert body["notes"] == "Strong presentation"
    assert body["scheduled_at"] == first["scheduled_at"]

    audit = AuditLog.objects.get(action="defense.completed", entity_id=str(first["id"]))
    assert audit.metadata["outcome"] == "PASSED"
    assert audit.metadata["status_from"] == Defense.Status.SCHEDULED
    assert audit.metadata["status_to"] == Defense.Status.COMPLETED
    outcome_notices = Notification.objects.filter(
        category=Notification.Category.DEFENSE, title="Defense outcome recorded"
    )
    assert {notice.recipient_id for notice in outcome_notices} == {
        student.pk,
        advisor.pk,
    }
    assert all("PASSED" in notice.message for notice in outcome_notices)

    # Completed defenses are immutable and cannot be completed or cancelled again.
    response = _complete(coordinator_client, first["id"], outcome="FAILED")
    assert response.status_code == 400
    assert "status" in response.json()
    response = _cancel(coordinator_client, first["id"])
    assert response.status_code == 400
    assert "status" in response.json()
    assert _complete(
        coordinator_client, first["id"], outcome="MAYBE"
    ).status_code == 400

    # A new attempt can be scheduled after a completed attempt; history is preserved.
    second = _schedule(coordinator_client, placement.pk, notes="Second attempt").json()
    assert second["id"] != first["id"]
    response = _complete(coordinator_client, second["id"], outcome="FAILED")
    assert response.status_code == 200
    assert response.json()["outcome"] == "FAILED"
    # Supplying notes replaces them; omitting keeps the stored notes.
    assert response.json()["notes"] == "Second attempt"
    failed_notice = Notification.objects.filter(
        category=Notification.Category.DEFENSE,
        title="Defense outcome recorded",
        message__contains="FAILED",
    ).first()
    assert failed_notice is not None
    assert "later passing defense outcome" in failed_notice.message

    third = _schedule(coordinator_client, placement.pk).json()
    response = _complete(coordinator_client, third["id"], outcome="FAILED", notes="")
    assert response.status_code == 200
    assert response.json()["notes"] == ""
    responses = coordinator_client.get(
        f"/api/defenses/?placement={placement.pk}"
    ).json()["results"]
    assert [item["id"] for item in responses] == [
        third["id"],
        second["id"],
        first["id"],
    ]
    assert Defense.objects.filter(placement=placement).count() == 3

    # No update/delete endpoint exists.
    detail_url = f"/api/defenses/{first['id']}/"
    assert coordinator_client.put(detail_url, {}, format="json").status_code == 405
    assert coordinator_client.patch(detail_url, {}, format="json").status_code == 405
    assert coordinator_client.delete(detail_url).status_code == 405


@pytest.mark.django_db
def test_complete_and_cancel_defense_guards_and_scope(
    company,
    student,
    coordinator,
    other_coordinator,
    advisor,
    supervisor,
    uil_admin,
):
    coordinator_client = logged_in_client("coordinator")
    placement = _placement_for(company, student, coordinator_client)
    defense = _schedule(coordinator_client, placement.pk).json()

    for username in ("student", "advisor", "supervisor", "uil_admin"):
        client = logged_in_client(username)
        assert _complete(client, defense["id"], outcome="PASSED").status_code == 403
        assert _cancel(client, defense["id"]).status_code == 403

    other_coordinator_client = logged_in_client("other_coordinator")
    assert (
        _complete(
            other_coordinator_client, defense["id"], outcome="PASSED"
        ).status_code
        == 404
    )
    assert _cancel(other_coordinator_client, defense["id"]).status_code == 404
    assert _complete(coordinator_client, 99999, outcome="PASSED").status_code == 404
    assert _cancel(coordinator_client, 99999).status_code == 404
    assert (
        _complete(coordinator_client, defense["id"], outcome="").status_code == 400
    )
    assert _complete(coordinator_client, defense["id"]).status_code == 400

    # Cancel preserves notes and records the optional reason in audit/notification.
    response = _cancel(coordinator_client, defense["id"], reason="  Examiner sick  ")
    assert response.status_code == 200, response.content
    body = response.json()
    assert body["status"] == Defense.Status.CANCELLED
    assert body["outcome"] is None
    assert body["notes"] == ""
    audit = AuditLog.objects.get(action="defense.cancelled", entity_id=str(defense["id"]))
    assert audit.metadata["reason"] == "Examiner sick"
    assert audit.metadata["status_to"] == Defense.Status.CANCELLED
    notifications = Notification.objects.filter(
        category=Notification.Category.DEFENSE, title="Defense cancelled"
    )
    assert {notice.recipient_id for notice in notifications} == {student.pk}
    assert all("Examiner sick" in notice.message for notice in notifications)
    assert _cancel(coordinator_client, defense["id"]).status_code == 400
    assert (
        _complete(coordinator_client, defense["id"], outcome="PASSED").status_code
        == 400
    )

    # A cancelled defense frees the partial unique slot for a new attempt.
    response = _schedule(coordinator_client, placement.pk)
    assert response.status_code == 201
    assert Defense.objects.filter(placement=placement).count() == 2

    # Completion requires an OFFICIAL placement.
    second_id = response.json()["id"]
    Placement.objects.filter(pk=placement.pk).update(status=Placement.Status.CANCELLED)
    response = _complete(coordinator_client, second_id, outcome="PASSED")
    assert response.status_code == 400
    assert "status" in response.json()


@pytest.mark.django_db
def test_defense_model_constraints(company, student, coordinator):
    coordinator_client = logged_in_client("coordinator")
    placement = _placement_for(company, student, coordinator_client)
    now = timezone.now()
    scheduled = Defense.objects.create(
        placement=placement,
        scheduled_at=now,
        venue="Hall 1",
        status=Defense.Status.SCHEDULED,
        scheduled_by=coordinator,
    )

    with pytest.raises(IntegrityError), transaction.atomic():
        Defense.objects.create(
            placement=placement,
            scheduled_at=now + timedelta(days=1),
            venue="Hall 2",
            status=Defense.Status.SCHEDULED,
        )
    with pytest.raises(IntegrityError), transaction.atomic():
        Defense.objects.filter(pk=scheduled.pk).update(outcome="PASSED")
    with pytest.raises(IntegrityError), transaction.atomic():
        Defense.objects.create(
            placement=placement,
            scheduled_at=now,
            venue="Hall 2",
            status=Defense.Status.COMPLETED,
            outcome=None,
        )
    with pytest.raises(IntegrityError), transaction.atomic():
        Defense.objects.create(
            placement=placement,
            scheduled_at=now,
            venue="Hall 2",
            status=Defense.Status.CANCELLED,
            outcome="PASSED",
        )
    with pytest.raises(IntegrityError), transaction.atomic():
        Defense.objects.create(
            placement=placement,
            scheduled_at=now,
            venue="Hall 2",
            status=Defense.Status.COMPLETED,
            outcome="MAYBE",
        )
    with pytest.raises(IntegrityError), transaction.atomic():
        Defense.objects.filter(pk=scheduled.pk).update(status="POSTPONED")

    # Cancelled history rows do not collide with the scheduled-only unique constraint.
    Defense.objects.create(
        placement=placement,
        scheduled_at=now - timedelta(days=1),
        venue="Hall 1",
        status=Defense.Status.CANCELLED,
    )
    Defense.objects.create(
        placement=placement,
        scheduled_at=now - timedelta(days=2),
        venue="Hall 1",
        status=Defense.Status.CANCELLED,
    )
    completed = Defense.objects.create(
        placement=placement,
        scheduled_at=now - timedelta(days=3),
        venue="Hall 1",
        status=Defense.Status.COMPLETED,
        outcome="PASSED",
    )
    assert completed.outcome == Defense.Outcome.PASSED


@pytest.mark.django_db
def test_defense_visibility_scoping_filters_and_history(
    company,
    student,
    other_student,
    coordinator,
    other_coordinator,
    advisor,
    other_advisor,
    uil_admin,
    supervisor,
    department,
):
    coordinator_client = logged_in_client("coordinator")
    advisor2, _ = make_advisor(department, "advisor2")
    placement = _placement_for(
        company, student, coordinator_client, advisor_user=advisor
    )
    defense = _schedule(coordinator_client, placement.pk).json()
    # Create a second historical attempt to test ordering and historical advisor scope.
    Defense.objects.create(
        placement=placement,
        scheduled_at=timezone.now() - timedelta(days=5),
        venue="Old Hall",
        status=Defense.Status.COMPLETED,
        outcome="PASSED",
        scheduled_by=coordinator,
    )

    # Reassign to advisor2; advisor still sees the placement via historical assignment.
    response = assign_advisor(
        coordinator_client, placement.pk, advisor2, reason="Workload balance"
    )
    assert response.status_code == 200, response.content
    assert AdvisorAssignment.objects.filter(
        placement=placement, advisor=advisor.advisor_profile, is_active=False
    ).exists()

    student_client = logged_in_client("student")
    advisor_client = logged_in_client("advisor")
    advisor2_client = logged_in_client("advisor2")
    uil_client = logged_in_client("uil_admin")
    for client in (student_client, advisor_client, advisor2_client, uil_client):
        listing = client.get("/api/defenses/")
        assert listing.status_code == 200, (client, listing.content)
        ids = [item["id"] for item in listing.json()["results"]]
        assert defense["id"] in ids

    # Out-of-scope readers get an empty list and 404 on detail.
    for username in (
        "other_student",
        "other_coordinator",
        "other_advisor",
    ):
        client = logged_in_client(username)
        listing = client.get("/api/defenses/")
        assert listing.status_code == 200
        assert listing.json()["results"] == []
        assert client.get(f"/api/defenses/{defense['id']}/").status_code == 404
    assert logged_in_client("uil_admin").get("/api/defenses/99999/").status_code == 404

    supervisor_client = logged_in_client("supervisor")
    assert supervisor_client.get("/api/defenses/").status_code == 403
    assert (
        supervisor_client.get(f"/api/defenses/{defense['id']}/").status_code == 403
    )
    assert APIClient().get("/api/defenses/").status_code == 403
    assert APIClient().get(f"/api/defenses/{defense['id']}/").status_code == 403

    filtered = uil_client.get(
        f"/api/defenses/?placement={placement.pk}&status=SCHEDULED"
    ).json()["results"]
    assert [item["id"] for item in filtered] == [defense["id"]]
    invalid = coordinator_client.get("/api/defenses/?status=UNKNOWN")
    assert invalid.status_code == 400
    assert "status" in invalid.json()
    all_defenses = uil_client.get("/api/defenses/").json()["results"]
    assert len(all_defenses) == 2
    assert [item["id"] for item in all_defenses][0] == defense["id"]
