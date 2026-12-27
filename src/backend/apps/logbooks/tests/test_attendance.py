"""Attendance recording, absence classification and threshold monitoring tests (FR-12/FR-15)."""

from datetime import timedelta
from decimal import Decimal

import pytest
from django.db import IntegrityError, transaction
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.tests.helpers import patch as patch_request
from apps.applications.tests.helpers import logged_in_client
from apps.audit.models import AuditLog
from apps.logbooks.models import Attendance
from apps.logbooks.tests.helpers import (
    create_attendance,
    make_advised_placement,
    make_advisor,
    make_coordinator,
    placement_dates,
    record_absence,
)
from apps.notifications.models import Notification
from apps.placements.models import AdvisorAssignment, Placement


def _results(response):
    assert response.status_code == 200, response.content
    return response.json()["results"]


def _edit_attendance(client, attendance_id, payload):
    return patch_request(client, f"/api/attendance/{attendance_id}/", payload)


def _classify(client, attendance_id, payload):
    return client.post(
        f"/api/attendance/{attendance_id}/classify/", payload, format="json"
    )


# ---------------------------------------------------------------------------
# Model constraints
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_attendance_model_constraints(student, coordinator, company):
    coordinator_client = logged_in_client("coordinator")
    created = make_advised_placement(company, student, coordinator_client)
    placement = Placement.objects.get(pk=created["placement_id"])
    today = timezone.localdate()

    with pytest.raises(IntegrityError), transaction.atomic():
        Attendance.objects.create(
            placement=placement,
            attendance_date=today,
            status="ABSENT_EXCUSED",
            hours_worked=Decimal("8.0"),
        )
    with pytest.raises(IntegrityError), transaction.atomic():
        Attendance.objects.create(
            placement=placement,
            attendance_date=today,
            status="PRESENT",
            hours_worked=None,
        )
    with pytest.raises(IntegrityError), transaction.atomic():
        Attendance.objects.create(
            placement=placement,
            attendance_date=today,
            status="PRESENT",
            hours_worked=Decimal("25.0"),
        )
    with pytest.raises(IntegrityError), transaction.atomic():
        Attendance.objects.create(
            placement=placement,
            attendance_date=today,
            status="PRESENT",
            hours_worked=Decimal("0"),
        )
    with pytest.raises(IntegrityError), transaction.atomic():
        Attendance.objects.create(
            placement=placement,
            attendance_date=today,
            status="LATE",
            hours_worked=Decimal("8.0"),
        )

    present = Attendance.objects.create(
        placement=placement,
        attendance_date=today,
        status="PRESENT",
        hours_worked=Decimal("8.0"),
    )
    with pytest.raises(IntegrityError), transaction.atomic():
        Attendance.objects.create(
            placement=placement,
            attendance_date=today,
            status="ABSENT_UNEXCUSED",
            hours_worked=None,
        )
    record_absence(placement, today - timedelta(days=1))
    assert Attendance.objects.filter(placement=placement).count() == 2
    assert present.hours_worked == Decimal("8.0")


# ---------------------------------------------------------------------------
# Record / edit attendance
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_record_attendance_workflow_and_validation(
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

    response = create_attendance(student_client, placement_id, attendance_date=today)
    assert response.status_code == 201, response.content
    body = response.json()
    assert body["status"] == "PRESENT"
    assert body["hours_worked"] == "8.0"
    assert body["recorded_by"] == student.pk
    assert body["recorded_by_name"] == student.full_name
    assert body["classified_by"] is None
    assert body["classified_at"] is None
    audit = AuditLog.objects.get(action="attendance.recorded", entity_id=str(body["id"]))
    assert audit.actor_id == student.pk
    assert audit.metadata["status"] == "PRESENT"
    assert audit.metadata["hours_worked"] == "8.0"

    absence = create_attendance(
        student_client,
        placement_id,
        attendance_date=today - timedelta(days=1),
        status="ABSENT_UNEXCUSED",
        remarks="  Family emergency.  ",
    )
    assert absence.status_code == 201, absence.content
    assert absence.json()["hours_worked"] is None
    assert absence.json()["remarks"] == "Family emergency."

    # Duplicate date rejected.
    duplicate = create_attendance(student_client, placement_id, attendance_date=today)
    assert duplicate.status_code == 400
    assert "attendance_date" in duplicate.json()
    assert Attendance.objects.count() == 2

    # Role and scope.
    payload = {
        "placement": placement_id,
        "attendance_date": (today - timedelta(days=2)).isoformat(),
        "status": "PRESENT",
        "hours_worked": "8.0",
    }
    assert APIClient().post("/api/attendance/", payload, format="json").status_code == 403
    for username in ("coordinator", "advisor", "supervisor", "uil_admin"):
        response = logged_in_client(username).post("/api/attendance/", payload, format="json")
        assert response.status_code == 403, username
    assert (
        logged_in_client("other_student")
        .post("/api/attendance/", payload, format="json")
        .status_code
        == 404
    )
    assert (
        student_client.post(
            "/api/attendance/", dict(payload, placement=99999), format="json"
        ).status_code
        == 404
    )

    # Field validation.
    start, end = placement_dates(days_before=7, duration=40)
    invalid_cases = [
        ({"status": "ABSENT_EXCUSED"}, "status"),
        ({"status": "PRESENT", "hours_worked": None}, "hours_worked"),
        ({"status": "PRESENT", "hours_worked": "0"}, "hours_worked"),
        ({"status": "PRESENT", "hours_worked": "24.5"}, "hours_worked"),
        ({"status": "ABSENT_UNEXCUSED", "hours_worked": "8.0"}, "hours_worked"),
        ({"status": "PRESENT", "hours_worked": "8.25"}, "hours_worked"),
        (
            {"attendance_date": (start - timedelta(days=1)).isoformat()},
            "attendance_date",
        ),
        (
            {"attendance_date": (today + timedelta(days=1)).isoformat()},
            "attendance_date",
        ),
        (
            {"attendance_date": (end + timedelta(days=1)).isoformat()},
            "attendance_date",
        ),
        ({"attendance_date": "bad-date"}, "attendance_date"),
    ]
    base_date = today - timedelta(days=3)
    for overrides, field in invalid_cases:
        payload = {
            "placement": placement_id,
            "attendance_date": base_date.isoformat(),
            "status": "PRESENT",
            "hours_worked": "8.0",
        }
        payload.update(overrides)
        response = student_client.post("/api/attendance/", payload, format="json")
        assert response.status_code == 400, (overrides, response.content)
        assert field in response.json(), (overrides, response.content)
    assert Attendance.objects.count() == 2

    # Cancelled placement rejects new records.
    Placement.objects.filter(pk=placement_id).update(status=Placement.Status.CANCELLED)
    response = create_attendance(student_client, placement_id, attendance_date=base_date)
    assert response.status_code == 400
    assert "placement" in response.json()
    Placement.objects.filter(pk=placement_id).update(status=Placement.Status.OFFICIAL)

    # After internship end rejects new records.
    ended = make_advised_placement(
        company,
        other_student,
        logged_in_client("other_coordinator"),
        title="Ended Intern",
        days_before=30,
        duration=20,
    )
    _, ended_end = placement_dates(days_before=30, duration=20)
    response = create_attendance(
        ended["student_client"], ended["placement_id"], attendance_date=ended_end
    )
    assert response.status_code == 400
    assert "placement" in response.json()


@pytest.mark.django_db
def test_edit_attendance_guards_and_audit(
    student, other_student, coordinator, advisor, supervisor, uil_admin, company
):
    coordinator_client = logged_in_client("coordinator")
    created = make_advised_placement(
        company, student, coordinator_client, advisor_user=advisor
    )
    placement_id = created["placement_id"]
    student_client = created["student_client"]
    today = timezone.localdate()
    present_id = create_attendance(student_client, placement_id, attendance_date=today).json()[
        "id"
    ]
    absent_id = create_attendance(
        student_client,
        placement_id,
        attendance_date=today - timedelta(days=1),
        status="ABSENT_UNEXCUSED",
        remarks="Sick.",
    ).json()["id"]

    # Roles and ownership.
    assert APIClient().patch(
        f"/api/attendance/{present_id}/", {"hours_worked": "7.0"}, format="json"
    ).status_code == 403
    for username in ("coordinator", "advisor", "supervisor", "uil_admin"):
        assert (
            _edit_attendance(logged_in_client(username), present_id, {"hours_worked": "7.0"})
            .status_code
            == 403
        ), username
    assert (
        _edit_attendance(logged_in_client("other_student"), present_id, {"hours_worked": "7.0"})
        .status_code
        == 404
    )
    assert _edit_attendance(student_client, 99999, {"hours_worked": "7.0"}).status_code == 404
    assert _edit_attendance(student_client, present_id, {}).status_code == 400

    # Invalid edits leave rows unchanged.
    for attendance_id, overrides, field in (
        (present_id, {"hours_worked": "25.0"}, "hours_worked"),
        (present_id, {"status": "ABSENT_EXCUSED"}, "status"),
        (present_id, {"status": "PRESENT", "hours_worked": None}, "hours_worked"),
        (absent_id, {"status": "ABSENT_UNEXCUSED", "hours_worked": "8.0"}, "hours_worked"),
        (
            absent_id,
            {"attendance_date": today.isoformat()},
            "attendance_date",
        ),
    ):
        response = _edit_attendance(student_client, attendance_id, overrides)
        assert response.status_code == 400, (overrides, response.content)
        assert field in response.json(), (overrides, response.content)
    assert Attendance.objects.get(pk=present_id).hours_worked == Decimal("8.0")

    # Valid partial edit audits changed fields.
    response = _edit_attendance(
        student_client, present_id, {"hours_worked": "7.5", "remarks": "Left early."}
    )
    assert response.status_code == 200, response.content
    body = response.json()
    assert body["hours_worked"] == "7.5"
    assert body["remarks"] == "Left early."
    audit = AuditLog.objects.get(action="attendance.updated", entity_id=str(present_id))
    assert audit.metadata["changed_fields"] == ["hours_worked", "remarks"]
    assert audit.metadata["status"] == "PRESENT"

    # No-op edit returns 200 without an extra audit.
    response = _edit_attendance(student_client, present_id, {"hours_worked": "7.5"})
    assert response.status_code == 200
    assert AuditLog.objects.filter(action="attendance.updated").count() == 1

    # Student can change own unclassified absence into PRESENT with hours.
    response = _edit_attendance(
        student_client,
        absent_id,
        {"status": "PRESENT", "hours_worked": "8.0", "remarks": ""},
    )
    assert response.status_code == 200
    assert response.json()["status"] == "PRESENT"
    assert response.json()["hours_worked"] == "8.0"

    # Once staff classify an absence, the student can no longer edit it.
    other_absence = create_attendance(
        student_client,
        placement_id,
        attendance_date=today - timedelta(days=2),
        status="ABSENT_UNEXCUSED",
    ).json()["id"]
    response = _classify(
        logged_in_client("advisor"), other_absence, {"status": "ABSENT_EXCUSED"}
    )
    assert response.status_code == 200, response.content
    response = _edit_attendance(student_client, other_absence, {"remarks": "Changed."})
    assert response.status_code == 400
    assert "status" in response.json()
    assert Attendance.objects.get(pk=other_absence).remarks == ""

    # Directly seeded excused rows are also locked for students.
    excused = record_absence(
        Placement.objects.get(pk=placement_id),
        today - timedelta(days=3),
        status=Attendance.Status.ABSENT_EXCUSED,
    )
    response = _edit_attendance(student_client, excused.pk, {"remarks": "Changed."})
    assert response.status_code == 400

    # Cancelled placement blocks editing.
    coordinator_client.post(
        f"/api/placements/{placement_id}/cancel/",
        {"reason": "Company withdrew."},
        format="json",
    )
    response = _edit_attendance(student_client, present_id, {"hours_worked": "6.0"})
    assert response.status_code == 400
    assert "placement" in response.json()
    assert Attendance.objects.get(pk=present_id).hours_worked == Decimal("7.5")


@pytest.mark.django_db
def test_edit_attendance_blocked_after_internship_end(student, coordinator, company):
    coordinator_client = logged_in_client("coordinator")
    created = make_advised_placement(
        company,
        student,
        coordinator_client,
        days_before=30,
        duration=20,
    )
    placement = Placement.objects.get(pk=created["placement_id"])
    _, ended_end = placement_dates(days_before=30, duration=20)
    attendance = Attendance.objects.create(
        placement=placement,
        attendance_date=ended_end,
        status=Attendance.Status.PRESENT,
        hours_worked=Decimal("8.0"),
    )
    response = _edit_attendance(
        created["student_client"], attendance.pk, {"hours_worked": "6.0"}
    )
    assert response.status_code == 400
    assert "placement" in response.json()


# ---------------------------------------------------------------------------
# Absence classification
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_classify_absence_permissions_status_and_notifications(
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
    student_client = created["student_client"]
    today = timezone.localdate()
    attendance_id = create_attendance(
        student_client,
        placement_id,
        attendance_date=today,
        status="ABSENT_UNEXCUSED",
        remarks="No notice.",
    ).json()["id"]
    present_id = create_attendance(
        student_client,
        placement_id,
        attendance_date=today - timedelta(days=1),
    ).json()["id"]

    # Only active assigned advisor or department coordinator may classify.
    assert APIClient().post(
        f"/api/attendance/{attendance_id}/classify/",
        {"status": "ABSENT_EXCUSED"},
        format="json",
    ).status_code == 403
    for username in ("student", "uil_admin", "supervisor"):
        assert (
            _classify(
                logged_in_client(username), attendance_id, {"status": "ABSENT_EXCUSED"}
            ).status_code
            == 403
        ), username
    assert (
        _classify(
            logged_in_client("other_advisor"), attendance_id, {"status": "ABSENT_EXCUSED"}
        ).status_code
        == 404
    )
    assert (
        _classify(
            logged_in_client("other_coordinator"), attendance_id, {"status": "ABSENT_EXCUSED"}
        ).status_code
        == 404
    )
    assert (
        _classify(
            logged_in_client("advisor"), 99999, {"status": "ABSENT_EXCUSED"}
        ).status_code
        == 404
    )

    advisor_client = logged_in_client("advisor")
    # Target validation and status guards.
    for payload, field in (
        ({"status": "PRESENT"}, "status"),
        ({"status": "BOGUS"}, "status"),
        ({"status": "ABSENT_UNEXCUSED"}, "status"),
        ({}, "status"),
    ):
        response = _classify(advisor_client, attendance_id, payload)
        assert response.status_code == 400, (payload, response.content)
        assert field in response.json(), (payload, response.content)
    response = _classify(advisor_client, present_id, {"status": "ABSENT_EXCUSED"})
    assert response.status_code == 400
    assert "status" in response.json()
    assert Attendance.objects.get(pk=attendance_id).status == "ABSENT_UNEXCUSED"
    assert not AuditLog.objects.filter(action="attendance.classified").exists()

    # Advisor classifies to excused; remarks replaced when supplied; audit + notify.
    response = _classify(
        advisor_client,
        attendance_id,
        {"status": "ABSENT_EXCUSED", "remarks": "  Medical note provided.  "},
    )
    assert response.status_code == 200, response.content
    body = response.json()
    assert body["status"] == "ABSENT_EXCUSED"
    assert body["remarks"] == "Medical note provided."
    assert body["classified_by"] == advisor.pk
    assert body["classified_by_name"] == advisor.full_name
    assert body["classified_at"] is not None
    audit = AuditLog.objects.get(
        action="attendance.classified", entity_id=str(attendance_id)
    )
    assert audit.actor_id == advisor.pk
    assert audit.metadata["from_status"] == "ABSENT_UNEXCUSED"
    assert audit.metadata["to_status"] == "ABSENT_EXCUSED"
    assert audit.metadata["remarks"] == "Medical note provided."
    notice = Notification.objects.get(
        recipient=student, category=Notification.Category.ATTENDANCE
    )
    assert "classified as excused" in notice.message
    assert "Medical note provided." in notice.message

    # Coordinator can reclassify back to unexcused; omitted remarks preserved.
    response = _classify(
        coordinator_client, attendance_id, {"status": "ABSENT_UNEXCUSED"}
    )
    assert response.status_code == 200, response.content
    body = response.json()
    assert body["status"] == "ABSENT_UNEXCUSED"
    assert body["remarks"] == "Medical note provided."
    assert body["classified_by"] == coordinator.pk
    assert AuditLog.objects.filter(action="attendance.classified").count() == 2
    latest_notice = Notification.objects.filter(
        recipient=student, category=Notification.Category.ATTENDANCE
    ).latest("id")
    assert "classified as unexcused" in latest_notice.message

    # Reassignment: old advisor loses write access, new advisor gains it.
    second_advisor, second_profile = make_advisor(department, "second_advisor")
    response = coordinator_client.post(
        f"/api/placements/{placement_id}/advisor/",
        {"advisor": second_profile.pk, "reason": "Handover."},
        format="json",
    )
    assert response.status_code == 200
    response = _classify(advisor_client, attendance_id, {"status": "ABSENT_EXCUSED"})
    assert response.status_code == 403
    assert Attendance.objects.get(pk=attendance_id).status == "ABSENT_UNEXCUSED"
    response = _classify(
        logged_in_client("second_advisor"), attendance_id, {"status": "ABSENT_EXCUSED"}
    )
    assert response.status_code == 200
    assert (
        AdvisorAssignment.objects.filter(
            placement_id=placement_id, is_active=True
        ).count()
        == 1
    )


@pytest.mark.django_db
def test_classify_absence_blocked_when_placement_not_official(
    student, coordinator, advisor, company
):
    coordinator_client = logged_in_client("coordinator")
    created = make_advised_placement(
        company, student, coordinator_client, advisor_user=advisor
    )
    placement_id = created["placement_id"]
    today = timezone.localdate()
    attendance_id = create_attendance(
        created["student_client"],
        placement_id,
        attendance_date=today,
        status="ABSENT_UNEXCUSED",
    ).json()["id"]
    coordinator_client.post(
        f"/api/placements/{placement_id}/cancel/",
        {"reason": "Cancelled."},
        format="json",
    )
    # Coordinator still sees the placement but it is no longer official.
    response = _classify(
        coordinator_client, attendance_id, {"status": "ABSENT_EXCUSED"}
    )
    assert response.status_code == 400
    assert "placement" in response.json()
    # Advisor assignment is closed on cancellation -> historical advisor forbidden.
    response = _classify(
        logged_in_client("advisor"), attendance_id, {"status": "ABSENT_EXCUSED"}
    )
    assert response.status_code == 403
    assert Attendance.objects.get(pk=attendance_id).status == "ABSENT_UNEXCUSED"


# ---------------------------------------------------------------------------
# Threshold monitoring and notifications (FR-15)
# ---------------------------------------------------------------------------


@pytest.mark.django_db
@override_settings(UNEXCUSED_ABSENCE_LIMIT=3)
def test_absence_threshold_trigger_clear_and_generation(
    student, coordinator, other_coordinator, advisor, department, company
):
    coordinator_client = logged_in_client("coordinator")
    second_coordinator = make_coordinator(department, "second_coordinator")
    inactive_coordinator = make_coordinator(department, "inactive_coordinator")
    inactive_coordinator.is_active = False
    inactive_coordinator.save(update_fields=["is_active"])

    created = make_advised_placement(
        company, student, coordinator_client, advisor_user=advisor
    )
    placement_id = created["placement_id"]
    placement = Placement.objects.get(pk=placement_id)
    student_client = created["student_client"]
    today = timezone.localdate()

    # Two absences below the threshold: no flag, audit or notification.
    first_id = create_attendance(
        student_client,
        placement_id,
        attendance_date=today - timedelta(days=5),
        status="ABSENT_UNEXCUSED",
    ).json()["id"]
    create_attendance(
        student_client,
        placement_id,
        attendance_date=today - timedelta(days=4),
        status="ABSENT_UNEXCUSED",
    )
    placement.refresh_from_db()
    assert placement.absence_failure_triggered is False
    assert not AuditLog.objects.filter(
        action__startswith="placement.absence_threshold"
    ).exists()
    assert not Notification.objects.filter(
        category=Notification.Category.ATTENDANCE
    ).exists()

    # Third unexcused absence crosses the threshold.
    third_id = create_attendance(
        student_client,
        placement_id,
        attendance_date=today - timedelta(days=3),
        status="ABSENT_UNEXCUSED",
    ).json()["id"]
    placement.refresh_from_db()
    assert placement.absence_failure_triggered is True

    trigger = AuditLog.objects.get(action="placement.absence_threshold_triggered")
    assert trigger.actor_id == student.pk
    assert trigger.entity_id == str(placement_id)
    assert trigger.metadata["unexcused_absent_days"] == 3
    assert trigger.metadata["threshold"] == 3
    assert trigger.metadata["generation"] == 1

    dedupe_key = f"absence-threshold-p{placement_id}-g1"
    recipients = (advisor, coordinator, second_coordinator)
    for recipient in recipients:
        notice = Notification.objects.get(
            recipient=recipient, dedupe_key=dedupe_key
        )
        assert notice.category == Notification.Category.ATTENDANCE
        assert notice.title == "Absence limit exceeded"
        assert "3 unexcused absence days" in notice.message
        assert "policy limit of 3" in notice.message
    assert not Notification.objects.filter(recipient=other_coordinator).exists()
    assert not Notification.objects.filter(recipient=inactive_coordinator).exists()
    assert Notification.objects.filter(dedupe_key=dedupe_key).count() == 3
    # Absence recording itself does not notify the student.
    assert not Notification.objects.filter(
        recipient=student, category=Notification.Category.ATTENDANCE
    ).exists()

    # Additional absences while flagged do not re-trigger.
    create_attendance(
        student_client,
        placement_id,
        attendance_date=today - timedelta(days=2),
        status="ABSENT_UNEXCUSED",
    )
    placement.refresh_from_db()
    assert placement.absence_failure_triggered is True
    assert AuditLog.objects.filter(
        action="placement.absence_threshold_triggered"
    ).count() == 1
    assert Notification.objects.filter(dedupe_key=dedupe_key).count() == 3

    # Coordinator classifies one absence as excused -> count drops to 3? No: 4 total,
    # reclassifying one leaves 3 so flag stays set. Reclassify another to drop to 2.
    response = _classify(
        logged_in_client("advisor"), first_id, {"status": "ABSENT_EXCUSED"}
    )
    assert response.status_code == 200, response.content
    placement.refresh_from_db()
    assert placement.absence_failure_triggered is True
    assert not AuditLog.objects.filter(
        action="placement.absence_threshold_cleared"
    ).exists()

    response = _classify(
        coordinator_client, third_id, {"status": "ABSENT_EXCUSED"}
    )
    assert response.status_code == 200, response.content
    placement.refresh_from_db()
    assert placement.absence_failure_triggered is False
    cleared = AuditLog.objects.get(action="placement.absence_threshold_cleared")
    assert cleared.metadata["unexcused_absent_days"] == 2
    assert cleared.metadata["threshold"] == 3
    assert cleared.actor_id == coordinator.pk
    # Clearing does not send an extra threshold notification (only classification notices).
    assert not Notification.objects.filter(dedupe_key__contains="absence-threshold-p").exclude(
        dedupe_key=dedupe_key
    ).exists()

    # Crossing again produces generation 2 and a new dedupe key.
    create_attendance(
        student_client,
        placement_id,
        attendance_date=today - timedelta(days=1),
        status="ABSENT_UNEXCUSED",
    )
    placement.refresh_from_db()
    assert placement.absence_failure_triggered is True
    triggers = AuditLog.objects.filter(
        action="placement.absence_threshold_triggered"
    ).order_by("id")
    assert [row.metadata["generation"] for row in triggers] == [1, 2]
    new_key = f"absence-threshold-p{placement_id}-g2"
    assert Notification.objects.filter(dedupe_key=new_key).count() == 3
    assert Notification.objects.filter(dedupe_key=dedupe_key).count() == 3

    # Reclassifying an excused absence back to unexcused also recomputes the flag
    # (count rises from 3 to 4 while already flagged -> no new trigger).
    response = _classify(
        coordinator_client, first_id, {"status": "ABSENT_UNEXCUSED"}
    )
    assert response.status_code == 200, response.content
    placement.refresh_from_db()
    assert placement.absence_failure_triggered is True
    assert AuditLog.objects.filter(
        action="placement.absence_threshold_triggered"
    ).count() == 2

    # Student editing unclassified absences to PRESENT recomputes and eventually clears.
    latest = Attendance.objects.get(
        placement=placement, attendance_date=today - timedelta(days=1)
    )
    response = _edit_attendance(
        student_client,
        latest.pk,
        {"status": "PRESENT", "hours_worked": "8.0"},
    )
    assert response.status_code == 200, response.content
    placement.refresh_from_db()
    assert placement.absence_failure_triggered is True  # 4 - 1 = 3 >= 3

    second_latest = Attendance.objects.get(
        placement=placement, attendance_date=today - timedelta(days=2)
    )
    response = _edit_attendance(
        student_client,
        second_latest.pk,
        {"status": "PRESENT", "hours_worked": "8.0"},
    )
    assert response.status_code == 200, response.content
    placement.refresh_from_db()
    assert placement.absence_failure_triggered is False
    assert AuditLog.objects.filter(
        action="placement.absence_threshold_cleared"
    ).count() == 2


@pytest.mark.django_db
def test_absence_threshold_uses_default_limit_of_ten(student, coordinator, company):
    coordinator_client = logged_in_client("coordinator")
    created = make_advised_placement(
        company, student, coordinator_client, days_before=30, duration=40
    )
    placement = Placement.objects.get(pk=created["placement_id"])
    today = timezone.localdate()
    for offset in range(9):
        response = create_attendance(
            created["student_client"],
            created["placement_id"],
            attendance_date=today - timedelta(days=offset + 1),
            status="ABSENT_UNEXCUSED",
        )
        assert response.status_code == 201, response.content
    placement.refresh_from_db()
    assert placement.absence_failure_triggered is False
    response = create_attendance(
        created["student_client"],
        created["placement_id"],
        attendance_date=today - timedelta(days=15),
        status="ABSENT_UNEXCUSED",
    )
    assert response.status_code == 201, response.content
    placement.refresh_from_db()
    assert placement.absence_failure_triggered is True
    trigger = AuditLog.objects.get(action="placement.absence_threshold_triggered")
    assert trigger.metadata["unexcused_absent_days"] == 10
    assert trigger.metadata["threshold"] == 10


# ---------------------------------------------------------------------------
# List/detail scoping and filters
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_attendance_list_detail_scoping_and_filters(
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
    present_id = create_attendance(
        created["student_client"], created["placement_id"], attendance_date=today
    ).json()["id"]
    absent_id = create_attendance(
        created["student_client"],
        created["placement_id"],
        attendance_date=today - timedelta(days=2),
        status="ABSENT_UNEXCUSED",
    ).json()["id"]
    other_id = create_attendance(
        other_created["student_client"],
        other_created["placement_id"],
        attendance_date=today,
    ).json()["id"]

    # Student scoping.
    student_client = logged_in_client("student")
    assert [row["id"] for row in _results(student_client.get("/api/attendance/"))] == [
        present_id,
        absent_id,
    ]
    assert student_client.get(f"/api/attendance/{other_id}/").status_code == 404
    assert (
        logged_in_client("other_student").get(f"/api/attendance/{present_id}/").status_code
        == 404
    )

    # Advisor scoping.
    advisor_client = logged_in_client("advisor")
    assert [row["id"] for row in _results(advisor_client.get("/api/attendance/"))] == [
        present_id,
        absent_id,
    ]
    assert advisor_client.get(f"/api/attendance/{other_id}/").status_code == 404
    assert _results(logged_in_client("other_advisor").get("/api/attendance/")) == []

    # Coordinator scoping.
    assert [row["id"] for row in _results(coordinator_client.get("/api/attendance/"))] == [
        present_id,
        absent_id,
    ]
    assert coordinator_client.get(f"/api/attendance/{other_id}/").status_code == 404
    assert [
        row["id"] for row in _results(other_coordinator_client.get("/api/attendance/"))
    ] == [other_id]

    # UIL sees all; supervisor denied; unauthenticated denied.
    uil_client = logged_in_client("uil_admin")
    assert len(_results(uil_client.get("/api/attendance/"))) == 3
    assert uil_client.get(f"/api/attendance/{other_id}/").status_code == 200
    assert uil_client.get("/api/attendance/99999/").status_code == 404
    for username in ("supervisor", "other_supervisor"):
        assert logged_in_client(username).get("/api/attendance/").status_code == 403
        assert (
            logged_in_client(username).get(f"/api/attendance/{present_id}/").status_code
            == 403
        )
    assert APIClient().get("/api/attendance/").status_code == 403

    # Filters.
    base = "/api/attendance/"
    assert [
        row["id"]
        for row in _results(
            student_client.get(f"{base}?placement={created['placement_id']}")
        )
    ] == [present_id, absent_id]
    assert [
        row["id"]
        for row in _results(student_client.get(f"{base}?placement={other_created['placement_id']}"))
    ] == []
    assert [
        row["id"]
        for row in _results(student_client.get(f"{base}?status=PRESENT"))
    ] == [present_id]
    assert [
        row["id"]
        for row in _results(student_client.get(f"{base}?status=ABSENT_UNEXCUSED"))
    ] == [absent_id]
    assert [
        row["id"]
        for row in _results(
            student_client.get(f"{base}?date_from={today.isoformat()}")
        )
    ] == [present_id]
    assert [
        row["id"]
        for row in _results(
            student_client.get(
                f"{base}?date_to={(today - timedelta(days=2)).isoformat()}"
            )
        )
    ] == [absent_id]
    for query in ("status=LATE", "placement=abc", "date_from=bad", "date_to=2026-13-01"):
        response = student_client.get(f"{base}?{query}")
        assert response.status_code == 400, query
