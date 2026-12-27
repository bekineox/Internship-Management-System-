"""Mid-term check-in notes: workflow, permissions, scoping and reassignment (FR-14, A-36)."""

from datetime import timedelta

import pytest
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.test import APIClient

from apps.applications.tests.helpers import logged_in_client
from apps.audit.models import AuditLog
from apps.evaluations.models import MidTermEvaluation
from apps.logbooks.tests.helpers import (
    assign_advisor,
    make_advised_placement,
    make_advisor,
    placement_dates,
)
from apps.notifications.models import Notification
from apps.placements.models import Placement


def _results(response):
    assert response.status_code == 200, response.content
    return response.json()["results"]


def _create(client, placement_id, *, evaluation_date=None, comments="Progress is good."):
    value = evaluation_date if evaluation_date is not None else timezone.localdate()
    date_value = value.isoformat() if hasattr(value, "isoformat") else value
    return client.post(
        "/api/midterm-evaluations/",
        {
            "placement": placement_id,
            "evaluation_date": date_value,
            "comments": comments,
        },
        format="json",
    )


@pytest.mark.django_db
def test_midterm_model_constraint_and_ordering(student, coordinator, advisor, company):
    coordinator_client = logged_in_client("coordinator")
    created = make_advised_placement(
        company, student, coordinator_client, advisor_user=advisor
    )
    placement = Placement.objects.get(pk=created["placement_id"])
    today = timezone.localdate()

    with pytest.raises(IntegrityError), transaction.atomic():
        MidTermEvaluation.objects.create(
            placement=placement,
            advisor=advisor.advisor_profile,
            evaluation_date=today,
            comments="",
        )
    first = MidTermEvaluation.objects.create(
        placement=placement,
        advisor=advisor.advisor_profile,
        evaluation_date=today - timedelta(days=2),
        comments="First note.",
    )
    second = MidTermEvaluation.objects.create(
        placement=placement,
        advisor=advisor.advisor_profile,
        evaluation_date=today,
        comments="Second note.",
    )
    assert list(
        MidTermEvaluation.objects.filter(placement=placement).values_list("pk", flat=True)
    ) == [second.pk, first.pk]


@pytest.mark.django_db
def test_create_midterm_workflow_audit_notifications_and_guards(
    student,
    coordinator,
    other_coordinator,
    advisor,
    other_advisor,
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
    today = timezone.localdate()
    start, end = placement_dates(days_before=7, duration=40)

    # Role and assignment scope.
    payload = {
        "placement": placement_id,
        "evaluation_date": today.isoformat(),
        "comments": "Mid-term review: good progress.",
    }
    assert APIClient().post(
        "/api/midterm-evaluations/", payload, format="json"
    ).status_code == 403
    for username in ("student", "coordinator", "other_coordinator", "uil_admin", "supervisor"):
        response = logged_in_client(username).post(
            "/api/midterm-evaluations/", payload, format="json"
        )
        assert response.status_code == 403, username
    response = logged_in_client("other_advisor").post(
        "/api/midterm-evaluations/", payload, format="json"
    )
    assert response.status_code == 404
    advisor_client = logged_in_client("advisor")
    assert advisor_client.post(
        "/api/midterm-evaluations/", dict(payload, placement=99999), format="json"
    ).status_code == 404

    # Field validation.
    for overrides, field in (
        ({"comments": ""}, "comments"),
        ({"comments": "   "}, "comments"),
        ({"evaluation_date": (start - timedelta(days=1)).isoformat()}, "evaluation_date"),
        ({"evaluation_date": (end + timedelta(days=1)).isoformat()}, "evaluation_date"),
        ({"evaluation_date": (today + timedelta(days=1)).isoformat()}, "evaluation_date"),
        ({"evaluation_date": "bad-date"}, "evaluation_date"),
        ({"comments": ""}, "comments"),
    ):
        invalid = dict(payload)
        invalid.update(overrides)
        response = advisor_client.post("/api/midterm-evaluations/", invalid, format="json")
        assert response.status_code == 400, (overrides, response.content)
        assert field in response.json(), (overrides, response.content)
    assert MidTermEvaluation.objects.count() == 0
    assert not AuditLog.objects.filter(action="evaluation.midterm_created").exists()

    # Valid creation trims comments, audits and notifies the student.
    response = advisor_client.post(
        "/api/midterm-evaluations/",
        dict(payload, comments="  Mid-term review: good progress.  "),
        format="json",
    )
    assert response.status_code == 201, response.content
    body = response.json()
    assert body["placement"] == placement_id
    assert body["advisor"] == advisor.advisor_profile.pk
    assert body["advisor_user_id"] == advisor.pk
    assert body["advisor_name"] == advisor.full_name
    assert body["student_number"] == student.student_profile.student_number
    assert body["evaluation_date"] == today.isoformat()
    assert body["comments"] == "Mid-term review: good progress."

    audit = AuditLog.objects.get(
        action="evaluation.midterm_created", entity_id=str(body["id"])
    )
    assert audit.actor_id == advisor.pk
    assert audit.metadata["midterm_evaluation_id"] == body["id"]
    assert audit.metadata["placement_id"] == placement_id
    assert audit.metadata["advisor_id"] == advisor.advisor_profile.pk
    assert audit.metadata["evaluation_date"] == today.isoformat()
    notice = Notification.objects.get(
        recipient=student, category=Notification.Category.EVALUATION
    )
    assert "Mid-term check-in added" == notice.title
    assert "Mid-term review: good progress." in notice.message

    # Multiple notes are allowed and ordered newest date first.
    response = _create(
        advisor_client,
        placement_id,
        evaluation_date=today - timedelta(days=2),
        comments="Earlier check-in.",
    )
    assert response.status_code == 201, response.content

    # Placement not OFFICIAL rejects creation.
    Placement.objects.filter(pk=placement_id).update(status=Placement.Status.COMPLETED)
    response = _create(advisor_client, placement_id, comments="After completion.")
    assert response.status_code == 400
    assert "placement" in response.json()
    assert MidTermEvaluation.objects.count() == 2

    # No update/delete endpoints.
    evaluation_id = body["id"]
    assert advisor_client.put(
        f"/api/midterm-evaluations/{evaluation_id}/", payload, format="json"
    ).status_code == 405
    assert advisor_client.patch(
        f"/api/midterm-evaluations/{evaluation_id}/", payload, format="json"
    ).status_code == 405
    assert advisor_client.delete(
        f"/api/midterm-evaluations/{evaluation_id}/"
    ).status_code == 405


@pytest.mark.django_db
def test_midterm_list_detail_scoping_and_filters(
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
):
    coordinator_client = logged_in_client("coordinator")
    other_coordinator_client = logged_in_client("other_coordinator")
    created = make_advised_placement(
        company, student, coordinator_client, advisor_user=advisor
    )
    other_created = make_advised_placement(
        second_company,
        other_student,
        other_coordinator_client,
        title="Other Intern",
    )
    advisor_client = logged_in_client("advisor")
    first = _create(advisor_client, created["placement_id"], comments="Note one.")
    assert first.status_code == 201, first.content
    first_id = first.json()["id"]
    second_id = _create(
        advisor_client,
        created["placement_id"],
        evaluation_date=timezone.localdate() - timedelta(days=1),
        comments="Note two.",
    ).json()["id"]
    _, cs_advisor_profile = make_advisor(
        other_coordinator.coordinator_profile.department, "cs_advisor"
    )
    response = logged_in_client("other_coordinator").post(
        f"/api/placements/{other_created['placement_id']}/advisor/",
        {"advisor": cs_advisor_profile.pk},
        format="json",
    )
    assert response.status_code == 200, response.content
    other_id = _create(
        logged_in_client("cs_advisor"), other_created["placement_id"], comments="CS note."
    ).json()["id"]

    # Student sees only own notes.
    student_client = logged_in_client("student")
    assert [row["id"] for row in _results(student_client.get("/api/midterm-evaluations/"))] == [
        first_id,
        second_id,
    ]
    assert student_client.get(f"/api/midterm-evaluations/{other_id}/").status_code == 404
    assert (
        logged_in_client("other_student").get(f"/api/midterm-evaluations/{first_id}/").status_code
        == 404
    )

    # Advisor sees only assigned placements.
    assert [row["id"] for row in _results(advisor_client.get("/api/midterm-evaluations/"))] == [
        first_id,
        second_id,
    ]
    assert advisor_client.get(f"/api/midterm-evaluations/{other_id}/").status_code == 404
    assert _results(logged_in_client("other_advisor").get("/api/midterm-evaluations/")) == []

    # Coordinator scoped to department.
    assert [
        row["id"] for row in _results(coordinator_client.get("/api/midterm-evaluations/"))
    ] == [first_id, second_id]
    assert coordinator_client.get(f"/api/midterm-evaluations/{other_id}/").status_code == 404
    assert [
        row["id"]
        for row in _results(other_coordinator_client.get("/api/midterm-evaluations/"))
    ] == [other_id]
    assert (
        other_coordinator_client.get(f"/api/midterm-evaluations/{first_id}/").status_code
        == 404
    )

    # UIL sees all; supervisor denied; unauthenticated denied.
    uil_client = logged_in_client("uil_admin")
    assert len(_results(uil_client.get("/api/midterm-evaluations/"))) == 3
    assert uil_client.get(f"/api/midterm-evaluations/{other_id}/").status_code == 200
    assert uil_client.get("/api/midterm-evaluations/99999/").status_code == 404
    for username in ("supervisor", "other_supervisor"):
        assert logged_in_client(username).get("/api/midterm-evaluations/").status_code == 403
        assert (
            logged_in_client(username)
            .get(f"/api/midterm-evaluations/{first_id}/")
            .status_code
            == 403
        )
    assert APIClient().get("/api/midterm-evaluations/").status_code == 403

    # Filters.
    base = "/api/midterm-evaluations/"
    assert [
        row["id"]
        for row in _results(student_client.get(f"{base}?placement={created['placement_id']}"))
    ] == [first_id, second_id]
    assert [
        row["id"]
        for row in _results(
            student_client.get(f"{base}?placement={other_created['placement_id']}")
        )
    ] == []
    today = timezone.localdate()
    assert [
        row["id"]
        for row in _results(student_client.get(f"{base}?date_from={today.isoformat()}"))
    ] == [first_id]
    assert [
        row["id"]
        for row in _results(
            student_client.get(
                f"{base}?date_to={(today - timedelta(days=1)).isoformat()}"
            )
        )
    ] == [second_id]
    for query in ("placement=abc", "date_from=bad", "date_to=2026-13-01"):
        response = student_client.get(f"{base}?{query}")
        assert response.status_code == 400, query


@pytest.mark.django_db
def test_reassignment_transfers_historic_midterm_view_but_not_write_access(
    student, coordinator, advisor, department, company
):
    coordinator_client = logged_in_client("coordinator")
    created = make_advised_placement(
        company, student, coordinator_client, advisor_user=advisor
    )
    placement_id = created["placement_id"]
    advisor_client = logged_in_client("advisor")
    first = _create(advisor_client, placement_id, comments="First advisor note.")
    assert first.status_code == 201
    first_id = first.json()["id"]

    second_advisor, second_profile = make_advisor(department, "second_advisor")
    response = assign_advisor(
        coordinator_client, placement_id, second_advisor, reason="Handover."
    )
    assert response.status_code == 200, response.content
    second_client = logged_in_client("second_advisor")

    # New advisor sees historic note; previous advisor retains read access.
    for client in (second_client, advisor_client):
        response = client.get(f"/api/midterm-evaluations/{first_id}/")
        assert response.status_code == 200, client
        assert client.get("/api/midterm-evaluations/").json()["results"][0]["id"] == first_id

    # Only the active advisor can add new notes.
    response = _create(advisor_client, placement_id, comments="Old advisor note.")
    assert response.status_code == 403
    assert MidTermEvaluation.objects.count() == 1
    response = _create(second_client, placement_id, comments="New advisor note.")
    assert response.status_code == 201, response.content
    assert MidTermEvaluation.objects.count() == 2
