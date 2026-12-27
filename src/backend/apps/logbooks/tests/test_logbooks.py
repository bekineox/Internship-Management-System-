"""Logbook entries, advisor feedback, scoping and supervisor summary tests (FR-11/FR-13, C-03)."""

from datetime import timedelta
from decimal import Decimal

import pytest
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import Student, User
from apps.accounts.tests.helpers import patch as patch_request
from apps.applications.tests.helpers import logged_in_client
from apps.audit.models import AuditLog
from apps.logbooks.models import LogEntry, LogEntryFeedback
from apps.logbooks.tests.helpers import (
    assign_advisor,
    create_log_entry,
    make_advised_placement,
    make_advisor,
    placement_dates,
    record_log,
)
from apps.notifications.models import Notification
from apps.placements.models import Placement
from conftest import TEST_PASSWORD


def _results(response):
    assert response.status_code == 200, response.content
    return response.json()["results"]


def _edit_entry(client, entry_id, payload):
    return patch_request(client, f"/api/log-entries/{entry_id}/", payload)


def _feedback(client, entry_id, comment):
    return client.post(
        f"/api/log-entries/{entry_id}/feedback/", {"comment": comment}, format="json"
    )


# ---------------------------------------------------------------------------
# Model constraints
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_log_entry_model_constraints(student, coordinator, advisor, company):
    coordinator_client = logged_in_client("coordinator")
    created = make_advised_placement(company, student, coordinator_client)
    placement = Placement.objects.get(pk=created["placement_id"])
    today = timezone.localdate()

    with pytest.raises(IntegrityError), transaction.atomic():
        LogEntry.objects.create(
            placement=placement,
            entry_date=today,
            hours_worked=Decimal("0"),
            activities="Zero hours.",
        )
    with pytest.raises(IntegrityError), transaction.atomic():
        LogEntry.objects.create(
            placement=placement,
            entry_date=today,
            hours_worked=Decimal("-1.0"),
            activities="Negative hours.",
        )
    entry = record_log(placement, today, entry_type="WEEKLY", hours_worked=Decimal("40.0"))
    assert entry.entry_type == LogEntry.EntryType.WEEKLY
    with pytest.raises(IntegrityError), transaction.atomic():
        LogEntry.objects.filter(pk=entry.pk).update(entry_type="MONTHLY")
    # Duplicate dates are allowed (daily/weekly entries may share a date).
    second = record_log(placement, today, entry_type="DAILY")
    assert second.pk != entry.pk
    feedback = LogEntryFeedback.objects.create(
        log_entry=entry, author=advisor.advisor_profile, comment="Good."
    )
    assert feedback.log_entry_id == entry.pk


# ---------------------------------------------------------------------------
# Create / edit workflow
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_create_log_entry_workflow_notifications_and_audit(
    student,
    other_student,
    coordinator,
    other_coordinator,
    advisor,
    department,
    company,
):
    coordinator_client = logged_in_client("coordinator")
    created = make_advised_placement(
        company, student, coordinator_client, advisor_user=advisor
    )
    placement_id = created["placement_id"]
    today = timezone.localdate()
    student_client = created["student_client"]

    response = create_log_entry(student_client, placement_id, entry_date=today)
    assert response.status_code == 201, response.content
    body = response.json()
    assert body["placement"] == placement_id
    assert body["entry_type"] == "DAILY"
    assert body["hours_worked"] == "8.0"
    assert body["activities"] == "Implemented API endpoints."
    assert body["feedback"] == []
    entry = LogEntry.objects.get(pk=body["id"])
    assert entry.placement_id == placement_id
    assert entry.issues == ""

    audit = AuditLog.objects.get(action="logbook.created", entity_id=str(entry.pk))
    assert audit.actor_id == student.pk
    assert audit.metadata["placement_id"] == placement_id
    assert audit.metadata["entry_type"] == "DAILY"
    assert audit.metadata["entry_date"] == today.isoformat()
    assert audit.metadata["hours_worked"] == "8.0"

    notice = Notification.objects.get(
        recipient=advisor, category=Notification.Category.LOGBOOK
    )
    assert "Student One" in notice.message
    assert "New logbook entry" in notice.title
    assert not Notification.objects.filter(
        recipient=coordinator, category=Notification.Category.LOGBOOK
    ).exists()

    # Weekly entry allows up to 168 hours and trims fields.
    response = create_log_entry(
        student_client,
        placement_id,
        entry_date=today - timedelta(days=1),
        entry_type="WEEKLY",
        hours_worked="168.0",
        activities="  Weekly summary.  ",
        issues="  Blocked on API key.  ",
    )
    assert response.status_code == 201, response.content
    body = response.json()
    assert body["entry_type"] == "WEEKLY"
    assert body["activities"] == "Weekly summary."
    assert body["issues"] == "Blocked on API key."
    assert LogEntry.objects.count() == 2

    # Another log without an assigned advisor creates no advisor notification.
    other_created = make_advised_placement(
        company,
        other_student,
        logged_in_client("other_coordinator"),
        title="Other Intern",
    )
    response = create_log_entry(
        other_created["student_client"],
        other_created["placement_id"],
        entry_date=today,
    )
    assert response.status_code == 201, response.content


@pytest.mark.django_db
def test_create_log_entry_validation_and_scope(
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
    student_client = created["student_client"]
    today = timezone.localdate()
    start, end = placement_dates(days_before=7, duration=40)

    # Role and ownership checks happen first.
    payload = {
        "placement": placement_id,
        "entry_date": today.isoformat(),
        "hours_worked": "8.0",
        "activities": "Work.",
    }
    assert APIClient().post("/api/log-entries/", payload, format="json").status_code == 403
    for username in ("coordinator", "advisor", "supervisor", "uil_admin"):
        assert (
            logged_in_client(username).post("/api/log-entries/", payload, format="json").status_code
            == 403
        ), username
    assert (
        logged_in_client("other_student")
        .post("/api/log-entries/", payload, format="json")
        .status_code
        == 404
    )
    missing = dict(payload, placement=99999)
    assert student_client.post("/api/log-entries/", missing, format="json").status_code == 404

    # Field validation.
    invalid_cases = [
        ({"hours_worked": "0"}, "hours_worked"),
        ({"hours_worked": "-2.0"}, "hours_worked"),
        ({"hours_worked": "24.1"}, "hours_worked"),
        ({"entry_type": "WEEKLY", "hours_worked": "168.1"}, "hours_worked"),
        ({"entry_type": "MONTHLY"}, "entry_type"),
        ({"activities": ""}, "activities"),
        ({"activities": "   "}, "activities"),
        ({"entry_date": (start - timedelta(days=1)).isoformat()}, "entry_date"),
        ({"entry_date": (today + timedelta(days=1)).isoformat()}, "entry_date"),
        ({"entry_date": "not-a-date"}, "entry_date"),
        ({"entry_date": ""}, "entry_date"),
        ({"hours_worked": "8.25"}, "hours_worked"),
    ]
    for overrides, field in invalid_cases:
        payload = {
            "placement": placement_id,
            "entry_date": today.isoformat(),
            "hours_worked": "8.0",
            "activities": "Implemented API endpoints.",
        }
        payload.update(overrides)
        response = student_client.post("/api/log-entries/", payload, format="json")
        assert response.status_code == 400, (overrides, response.content)
        assert field in response.json(), (overrides, response.content)
    assert LogEntry.objects.count() == 0

    # Placement outside OFFICIAL status or after end date rejects writes.
    Placement.objects.filter(pk=placement_id).update(status=Placement.Status.CANCELLED)
    response = create_log_entry(student_client, placement_id, entry_date=today)
    assert response.status_code == 400
    assert "placement" in response.json()
    Placement.objects.filter(pk=placement_id).update(status=Placement.Status.OFFICIAL)

    ended_start, ended_end = placement_dates(days_before=30, duration=20)
    ended = make_advised_placement(
        company,
        other_student,
        logged_in_client("other_coordinator"),
        title="Ended Intern",
    )
    Placement.objects.filter(pk=ended["placement_id"]).update(
        start_date=ended_start, end_date=ended_end
    )
    response = create_log_entry(
        ended["student_client"],
        ended["placement_id"],
        entry_date=ended_end.isoformat(),
    )
    assert response.status_code == 400
    assert "placement" in response.json()
    # Entry date after placement end (but <= today) is rejected on a running placement.
    response = create_log_entry(
        student_client, placement_id, entry_date=(end + timedelta(days=1)).isoformat()
    )
    assert response.status_code == 400
    assert "entry_date" in response.json()
    assert LogEntry.objects.count() == 0


@pytest.mark.django_db
def test_edit_log_entry_workflow_audit_and_guards(
    student, other_student, coordinator, advisor, supervisor, uil_admin, company
):
    coordinator_client = logged_in_client("coordinator")
    created = make_advised_placement(
        company, student, coordinator_client, advisor_user=advisor
    )
    placement_id = created["placement_id"]
    student_client = created["student_client"]
    today = timezone.localdate()
    response = create_log_entry(student_client, placement_id, entry_date=today)
    entry_id = response.json()["id"]
    original = LogEntry.objects.get(pk=entry_id)

    # Other roles cannot edit; other student gets 404.
    payload = {"hours_worked": "7.5", "activities": "Updated activities."}
    assert APIClient().patch(
        f"/api/log-entries/{entry_id}/", payload, format="json"
    ).status_code == 403
    for username in ("coordinator", "advisor", "supervisor", "uil_admin"):
        assert _edit_entry(logged_in_client(username), entry_id, payload).status_code == 403
    assert _edit_entry(logged_in_client("other_student"), entry_id, payload).status_code == 404
    assert _edit_entry(student_client, 99999, payload).status_code == 404
    assert _edit_entry(student_client, entry_id, {}).status_code == 400

    # Invalid updates leave the row unchanged.
    for overrides, field in (
        ({"hours_worked": "25.0"}, "hours_worked"),
        ({"hours_worked": "0"}, "hours_worked"),
        ({"activities": "   "}, "activities"),
        ({"entry_type": "WEEKLY", "hours_worked": "170.0"}, "hours_worked"),
        ({"entry_date": (today + timedelta(days=1)).isoformat()}, "entry_date"),
    ):
        response = _edit_entry(student_client, entry_id, overrides)
        assert response.status_code == 400, (overrides, response.content)
        assert field in response.json(), (overrides, response.content)
    original.refresh_from_db()
    assert original.hours_worked == Decimal("8.0")
    assert original.activities == "Implemented API endpoints."
    assert not AuditLog.objects.filter(action="logbook.updated").exists()

    # Valid partial update audits changed fields only.
    response = _edit_entry(student_client, entry_id, payload)
    assert response.status_code == 200, response.content
    body = response.json()
    assert body["hours_worked"] == "7.5"
    assert body["activities"] == "Updated activities."
    assert body["entry_type"] == "DAILY"
    updated = LogEntry.objects.get(pk=entry_id)
    assert updated.updated_at > original.updated_at
    audit = AuditLog.objects.get(action="logbook.updated", entity_id=str(entry_id))
    assert audit.actor_id == student.pk
    assert audit.metadata["changed_fields"] == ["activities", "hours_worked"]
    assert audit.metadata["hours_worked"] == "7.5"

    # A no-op update returns 200 without an extra audit row.
    response = _edit_entry(student_client, entry_id, {"hours_worked": "7.5"})
    assert response.status_code == 200
    assert AuditLog.objects.filter(action="logbook.updated").count() == 1

    # Switching to WEEKLY allows weekly hours.
    response = _edit_entry(
        student_client, entry_id, {"entry_type": "WEEKLY", "hours_worked": "40.0"}
    )
    assert response.status_code == 200
    assert response.json()["entry_type"] == "WEEKLY"

    # Cancelled placement blocks editing.
    coordinator_client.post(
        f"/api/placements/{placement_id}/cancel/",
        {"reason": "No longer valid."},
        format="json",
    )
    response = _edit_entry(student_client, entry_id, {"hours_worked": "6.0"})
    assert response.status_code == 400
    assert "placement" in response.json()
    assert LogEntry.objects.get(pk=entry_id).hours_worked == Decimal("40.0")


@pytest.mark.django_db
def test_edit_log_entry_blocked_after_internship_end(
    student, coordinator, advisor, company
):
    coordinator_client = logged_in_client("coordinator")
    start, end = placement_dates(days_before=30, duration=20)
    created = make_advised_placement(
        company,
        student,
        coordinator_client,
        advisor_user=advisor,
        days_before=30,
        duration=20,
    )
    placement = Placement.objects.get(pk=created["placement_id"])
    entry = record_log(placement, end)
    response = _edit_entry(
        created["student_client"], entry.pk, {"hours_worked": "6.0"}
    )
    assert response.status_code == 400
    assert "placement" in response.json()
    entry.refresh_from_db()
    assert entry.hours_worked == Decimal("8.0")


# ---------------------------------------------------------------------------
# Advisor feedback
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_advisor_feedback_append_only_and_permissions(
    student,
    coordinator,
    advisor,
    other_advisor,
    supervisor,
    uil_admin,
    department,
    company,
):
    coordinator_client = logged_in_client("coordinator")
    second_advisor, second_profile = make_advisor(department, "second_advisor")
    created = make_advised_placement(
        company, student, coordinator_client, advisor_user=advisor
    )
    placement_id = created["placement_id"]
    student_client = created["student_client"]
    today = timezone.localdate()
    entry_id = create_log_entry(student_client, placement_id, entry_date=today).json()["id"]
    entry = LogEntry.objects.get(pk=entry_id)

    # Non-advisors and unassigned advisors cannot comment.
    for username in ("student", "coordinator", "supervisor", "uil_admin"):
        response = _feedback(logged_in_client(username), entry_id, "Comment.")
        assert response.status_code == 403, username
    assert _feedback(logged_in_client("other_advisor"), entry_id, "Comment.").status_code == 404
    assert _feedback(logged_in_client("second_advisor"), entry_id, "Comment.").status_code == 404
    assert _feedback(logged_in_client("advisor"), 99999, "Comment.").status_code == 404
    assert LogEntryFeedback.objects.count() == 0

    advisor_client = logged_in_client("advisor")
    for comment in ("", "   "):
        response = _feedback(advisor_client, entry_id, comment)
        assert response.status_code == 400
        assert "comment" in response.json()

    first = _feedback(advisor_client, entry_id, "  Good progress this week.  ")
    assert first.status_code == 201, first.content
    body = first.json()
    assert body["comment"] == "Good progress this week."
    assert body["author"] == advisor.advisor_profile.pk
    assert body["author_name"] == advisor.full_name
    assert LogEntryFeedback.objects.count() == 1

    audit = AuditLog.objects.get(
        action="logbook.feedback_added", entity_id=str(body["id"])
    )
    assert audit.actor_id == advisor.pk
    assert audit.metadata["log_entry_id"] == entry_id
    assert audit.metadata["advisor_id"] == advisor.advisor_profile.pk
    notice = Notification.objects.get(
        recipient=student, category=Notification.Category.LOGBOOK
    )
    assert "Good progress this week." in notice.message

    # Comments are append-only: no update/delete endpoints; multiple rows ordered.
    second = _feedback(advisor_client, entry_id, "Keep documenting blockers.")
    assert second.status_code == 201
    assert LogEntryFeedback.objects.filter(log_entry=entry).count() == 2
    response = APIClient().delete(f"/api/log-entries/{entry_id}/feedback/")
    assert response.status_code in (403, 405)

    response = advisor_client.get(f"/api/log-entries/{entry_id}/")
    assert response.status_code == 200
    feedback = response.json()["feedback"]
    assert [row["comment"] for row in feedback] == [
        "Good progress this week.",
        "Keep documenting blockers.",
    ]

    # Reassignment: previous advisor keeps read access but loses write access.
    response = assign_advisor(
        coordinator_client, placement_id, second_advisor, reason="Handover."
    )
    assert response.status_code == 200, response.content
    second_client = logged_in_client("second_advisor")

    response = _feedback(advisor_client, entry_id, "Should be rejected.")
    assert response.status_code == 403
    assert LogEntryFeedback.objects.count() == 2
    assert advisor_client.get(f"/api/log-entries/{entry_id}/").status_code == 200

    response = _feedback(second_client, entry_id, "New advisor comment.")
    assert response.status_code == 201, response.content
    assert LogEntryFeedback.objects.filter(log_entry=entry).count() == 3

    # Cancelled placement: active assignment closed -> advisor loses write access.
    coordinator_client.post(
        f"/api/placements/{placement_id}/cancel/",
        {"reason": "Cancelled."},
        format="json",
    )
    response = _feedback(second_client, entry_id, "After cancellation.")
    assert response.status_code == 403
    assert LogEntryFeedback.objects.filter(log_entry=entry).count() == 3


# ---------------------------------------------------------------------------
# List/detail scoping and filters
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_log_entry_list_detail_scoping_and_filters(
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
    today = timezone.localdate()
    entry_id = create_log_entry(
        created["student_client"], created["placement_id"], entry_date=today
    ).json()["id"]
    weekly_id = create_log_entry(
        created["student_client"],
        created["placement_id"],
        entry_date=(today - timedelta(days=2)).isoformat(),
        entry_type="WEEKLY",
        hours_worked="40.0",
    ).json()["id"]
    other_entry_id = create_log_entry(
        other_created["student_client"], other_created["placement_id"], entry_date=today
    ).json()["id"]

    # Student sees only own entries.
    student_rows = _results(logged_in_client("student").get("/api/log-entries/"))
    assert [row["id"] for row in student_rows] == [entry_id, weekly_id]
    assert logged_in_client("student").get(f"/api/log-entries/{other_entry_id}/").status_code == 404
    assert (
        logged_in_client("other_student").get(f"/api/log-entries/{entry_id}/").status_code
        == 404
    )

    # Advisor sees assigned placement entries only.
    advisor_client = logged_in_client("advisor")
    assert [row["id"] for row in _results(advisor_client.get("/api/log-entries/"))] == [
        entry_id,
        weekly_id,
    ]
    assert advisor_client.get(f"/api/log-entries/{other_entry_id}/").status_code == 404
    assert _results(logged_in_client("other_advisor").get("/api/log-entries/")) == []

    # Coordinator sees own department only.
    assert [row["id"] for row in _results(coordinator_client.get("/api/log-entries/"))] == [
        entry_id,
        weekly_id,
    ]
    assert coordinator_client.get(f"/api/log-entries/{other_entry_id}/").status_code == 404
    assert [
        row["id"] for row in _results(other_coordinator_client.get("/api/log-entries/"))
    ] == [other_entry_id]
    assert other_coordinator_client.get(f"/api/log-entries/{entry_id}/").status_code == 404

    # UIL sees all; supervisor is denied; unauthenticated is denied.
    uil_client = logged_in_client("uil_admin")
    assert len(_results(uil_client.get("/api/log-entries/"))) == 3
    assert uil_client.get(f"/api/log-entries/{other_entry_id}/").status_code == 200
    assert uil_client.get("/api/log-entries/99999/").status_code == 404
    for username in ("supervisor", "other_supervisor"):
        assert logged_in_client(username).get("/api/log-entries/").status_code == 403
        assert (
            logged_in_client(username).get(f"/api/log-entries/{entry_id}/").status_code
            == 403
        )
    assert APIClient().get("/api/log-entries/").status_code == 403

    # Filters (within caller's scope).
    base = "/api/log-entries/"
    assert [
        row["id"]
        for row in _results(
            created["student_client"].get(
                f"{base}?placement={created['placement_id']}"
            )
        )
    ] == [entry_id, weekly_id]
    assert [
        row["id"]
        for row in _results(
            created["student_client"].get(f"{base}?entry_type=WEEKLY")
        )
    ] == [weekly_id]
    assert [
        row["id"]
        for row in _results(
            created["student_client"].get(f"{base}?date_from={today.isoformat()}")
        )
    ] == [entry_id]
    assert [
        row["id"]
        for row in _results(
            created["student_client"].get(
                f"{base}?date_to={(today - timedelta(days=2)).isoformat()}"
            )
        )
    ] == [weekly_id]
    assert [
        row["id"]
        for row in _results(
            created["student_client"].get(
                f"{base}?date_from={(today - timedelta(days=2)).isoformat()}"
                f"&date_to={today.isoformat()}&entry_type=WEEKLY"
            )
        )
    ] == [weekly_id]
    for query in ("entry_type=MONTHLY", "placement=abc", "date_from=bad", "date_to=2026-13-01"):
        response = created["student_client"].get(f"{base}?{query}")
        assert response.status_code == 400, query

    # No delete endpoint for log entries.
    response = APIClient().delete(f"/api/log-entries/{entry_id}/")
    assert response.status_code in (403, 405)
    assert LogEntry.objects.filter(pk=entry_id).exists()
    assert LogEntry.objects.count() == 3


# ---------------------------------------------------------------------------
# Supervisor read-only log summary (C-03)
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_supervisor_log_summary_is_read_only_and_company_scoped(
    student,
    other_student,
    coordinator,
    other_coordinator,
    advisor,
    supervisor,
    other_supervisor,
    uil_admin,
    company,
    second_company,
    program,
):
    coordinator_client = logged_in_client("coordinator")
    other_coordinator_client = logged_in_client("other_coordinator")
    created = make_advised_placement(
        company, student, coordinator_client, advisor_user=advisor
    )
    other_created = make_advised_placement(
        second_company, other_student, other_coordinator_client, title="Other Intern"
    )
    today = timezone.localdate()
    entry_id = create_log_entry(
        created["student_client"],
        created["placement_id"],
        entry_date=today,
        hours_worked="7.5",
    ).json()["id"]
    create_log_entry(
        created["student_client"],
        created["placement_id"],
        entry_date=(today - timedelta(days=1)).isoformat(),
        hours_worked="8.0",
        activities="Second day.",
        issues="Blocked.",
    )
    # Feedback exists but must not appear in the supervisor summary.
    assert (
        logged_in_client("advisor")
        .post(
            f"/api/log-entries/{entry_id}/feedback/",
            {"comment": "Private advisor feedback."},
            format="json",
        )
        .status_code
        == 201
    )
    create_log_entry(
        other_created["student_client"],
        other_created["placement_id"],
        entry_date=today,
        hours_worked="6.0",
    )

    # Only supervisors may call the summary endpoint.
    summary_url = "/api/supervisor/log-summary/"
    assert APIClient().get(summary_url).status_code == 403
    for username in ("student", "coordinator", "advisor", "uil_admin"):
        assert logged_in_client(username).get(summary_url).status_code == 403, username

    supervisor_client = logged_in_client("supervisor")
    response = supervisor_client.get(summary_url)
    assert response.status_code == 200, response.content
    results = response.json()["results"]
    assert [row["id"] for row in results] == [created["placement_id"]]
    row = results[0]
    assert set(row.keys()) == {
        "id",
        "status",
        "start_date",
        "end_date",
        "student",
        "position",
        "log_entry_count",
        "total_hours",
        "latest_entry_date",
        "entries",
    }
    assert row["status"] == "OFFICIAL"
    assert row["student"]["student_number"] == student.student_profile.student_number
    assert row["student"]["full_name"] == student.full_name
    assert row["position"]["title"] == "Backend Intern"
    assert row["log_entry_count"] == 2
    assert Decimal(str(row["total_hours"])) == Decimal("15.5")
    assert row["latest_entry_date"] == today.isoformat()
    assert [entry["entry_date"] for entry in row["entries"]] == [
        today.isoformat(),
        (today - timedelta(days=1)).isoformat(),
    ]
    assert set(row["entries"][0].keys()) == {
        "id",
        "entry_date",
        "entry_type",
        "hours_worked",
        "activities",
        "issues",
        "created_at",
        "updated_at",
    }
    assert "Private advisor feedback" not in response.content.decode()
    assert "attendance" not in response.content.decode().lower()

    # Query filters are parameterized and company-scoped.
    response = supervisor_client.get(f"{summary_url}?placement={created['placement_id']}")
    assert [row_id["id"] for row_id in _results(response)] == [created["placement_id"]]
    response = supervisor_client.get(f"{summary_url}?placement={other_created['placement_id']}")
    assert _results(response) == []
    assert supervisor_client.get(f"{summary_url}?placement=abc").status_code == 400

    # Other supervisor sees only own company's placement.
    other_results = _results(logged_in_client("other_supervisor").get(summary_url))
    assert [row["id"] for row in other_results] == [other_created["placement_id"]]
    assert Decimal(str(other_results[0]["total_hours"])) == Decimal("6.0")

    # Placements without entries show zero totals; cancelled ones are excluded.
    empty = make_advised_placement(
        second_company,
        make_new_student(program),
        coordinator_client,
        title="Empty Log Intern",
    )
    other_results = _results(logged_in_client("other_supervisor").get(summary_url))
    empty_row = next(row for row in other_results if row["id"] == empty["placement_id"])
    assert empty_row["log_entry_count"] == 0
    assert Decimal(str(empty_row["total_hours"])) == Decimal("0.0")
    assert empty_row["latest_entry_date"] is None
    assert empty_row["entries"] == []

    coordinator_client.post(
        f"/api/placements/{empty['placement_id']}/cancel/",
        {"reason": "Cancelled."},
        format="json",
    )
    other_results = _results(logged_in_client("other_supervisor").get(summary_url))
    assert empty["placement_id"] not in [row["id"] for row in other_results]

    # Summary is read-only (no POST/PATCH/DELETE).
    assert supervisor_client.post(summary_url, {}, format="json").status_code == 405
    assert supervisor_client.patch(summary_url, {}, format="json").status_code == 405


def make_new_student(program):
    """Create an eligible SE-department student distinct from fixture students."""
    user = User.objects.create_user(
        username="summary_student",
        email="summary_student@amu.edu.et",
        password=TEST_PASSWORD,
        full_name="Summary Student",
        role=User.Role.STUDENT,
        must_change_password=False,
    )
    Student.objects.create(
        user=user,
        program=program,
        student_number="AMU/9999/13",
        academic_year="2019 E.C.",
    )
    return user
