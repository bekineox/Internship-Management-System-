"""Shared helpers for Milestone 5 advisor, logbook, attendance and mid-term tests."""

from datetime import timedelta

from django.utils import timezone

from apps.accounts.models import Advisor, Coordinator, User
from apps.applications.tests.helpers import create_placement
from apps.logbooks.models import Attendance, LogEntry
from conftest import TEST_PASSWORD


def make_advisor(department, username):
    user = User.objects.create_user(
        username=username,
        email=f"{username}@amu.edu.et",
        password=TEST_PASSWORD,
        full_name=f"Advisor {username}",
        role=User.Role.ADVISOR,
        must_change_password=False,
    )
    profile = Advisor.objects.create(user=user, department=department)
    return user, profile


def make_coordinator(department, username):
    user = User.objects.create_user(
        username=username,
        email=f"{username}@amu.edu.et",
        password=TEST_PASSWORD,
        full_name=f"Coordinator {username}",
        role=User.Role.COORDINATOR,
        must_change_password=False,
    )
    Coordinator.objects.create(user=user, department=department)
    return user


def placement_dates(*, days_before=7, duration=40):
    today = timezone.localdate()
    start = today - timedelta(days=days_before)
    end = start + timedelta(days=duration)
    return start, end


def make_advised_placement(
    company,
    student,
    coordinator_client,
    advisor_user=None,
    *,
    title="Backend Intern",
    days_before=7,
    duration=40,
):
    start, end = placement_dates(days_before=days_before, duration=duration)
    created = create_placement(
        company,
        student,
        coordinator_client,
        start_date=start.isoformat(),
        end_date=end.isoformat(),
        title=title,
    )
    placement_id = created["placement"]["id"]
    if advisor_user is not None:
        response = coordinator_client.post(
            f"/api/placements/{placement_id}/advisor/",
            {"advisor": advisor_user.advisor_profile.pk},
            format="json",
        )
        assert response.status_code == 200, response.content
    created["placement_id"] = placement_id
    return created


def assign_advisor(coordinator_client, placement_id, advisor_user, reason=""):
    payload = {"advisor": advisor_user.advisor_profile.pk}
    if reason:
        payload["reason"] = reason
    return coordinator_client.post(
        f"/api/placements/{placement_id}/advisor/", payload, format="json"
    )


def create_log_entry(client, placement_id, *, entry_date, **overrides):
    payload = {
        "placement": placement_id,
        "entry_date": entry_date.isoformat() if hasattr(entry_date, "isoformat") else entry_date,
        "hours_worked": "8.0",
        "activities": "Implemented API endpoints.",
        "issues": "",
    }
    payload.update(overrides)
    return client.post("/api/log-entries/", payload, format="json")


def create_attendance(client, placement_id, *, attendance_date, status="PRESENT", **overrides):
    payload = {
        "placement": placement_id,
        "attendance_date": (
            attendance_date.isoformat()
            if hasattr(attendance_date, "isoformat")
            else attendance_date
        ),
        "status": status,
    }
    if status == "PRESENT":
        payload.setdefault("hours_worked", "8.0")
    payload.update(overrides)
    return client.post("/api/attendance/", payload, format="json")


def record_absence(placement, attendance_date, status=Attendance.Status.ABSENT_UNEXCUSED):
    return Attendance.objects.create(
        placement=placement,
        attendance_date=attendance_date,
        status=status,
    )


def record_log(placement, entry_date, **overrides):
    data = {
        "placement": placement,
        "entry_date": entry_date,
        "hours_worked": "8.0",
        "activities": "Worked on assigned tasks.",
    }
    data.update(overrides)
    return LogEntry.objects.create(**data)
