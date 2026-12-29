"""Advisor carry-over rules on UIL approval of a company change request (A-45)."""

import pytest
from django.utils import timezone

from apps.accounts.models import User
from apps.applications.tests.helpers import (
    create_placement,
    logged_in_client,
    make_student,
)
from apps.audit.models import AuditLog
from apps.notifications.models import Notification
from apps.placements.models import AdvisorAssignment, Placement
from apps.placements.tests.change_request_helpers import (
    official_placement,
    submit_and_approve_uil,
    target_position,
)


@pytest.mark.django_db
def test_uil_approval_does_not_carry_over_inactive_advisor(
    company,
    second_company,
    student,
    coordinator,
    advisor,
    uil_admin,
):
    coordinator_client = logged_in_client("coordinator")
    student_client = logged_in_client("student")
    uil_client = logged_in_client("uil_admin")
    old_placement = official_placement(
        company, student, coordinator_client, advisor
    )
    old_assignment = AdvisorAssignment.objects.get(
        placement=old_placement, is_active=True
    )
    User.objects.filter(pk=advisor.pk).update(is_active=False)
    target = target_position(second_company, "Inactive Advisor Target")

    change_request_id, response = submit_and_approve_uil(
        student_client,
        coordinator_client,
        uil_client,
        old_placement.pk,
        target.pk,
    )
    assert response.json()["status"] == "APPROVED"
    new_placement = Placement.objects.exclude(pk=old_placement.pk).get()
    assert new_placement.status == Placement.Status.OFFICIAL
    assert not AdvisorAssignment.objects.filter(placement=new_placement).exists()
    old_assignment.refresh_from_db()
    assert old_assignment.is_active is False
    assert old_assignment.ended_at is not None

    approved_audit = AuditLog.objects.get(
        action="placement.change_request_uil_approved",
        entity_id=str(change_request_id),
    )
    assert approved_audit.metadata["carried_advisor_id"] is None
    assert approved_audit.metadata["new_advisor_assignment_id"] is None
    assert approved_audit.metadata["ended_advisor_assignment_ids"] == [
        old_assignment.pk
    ]
    assert not AuditLog.objects.filter(
        action="placement.advisor_assigned",
        entity_id=str(new_placement.pk),
    ).exists()

    coordinator_notice = Notification.objects.get(
        recipient=coordinator, title="Company change completed"
    )
    assert "No eligible advisor was carried over" in coordinator_notice.message
    assert "assign one to the new placement" in coordinator_notice.message
    student_notice = Notification.objects.get(
        recipient=student, title="Company change request approved"
    )
    assert (
        "Your department coordinator will assign an academic advisor to the "
        "new placement." in student_notice.message
    )
    assert not Notification.objects.filter(
        title="Internship advisee company changed"
    ).exists()

    detail = coordinator_client.get(f"/api/placements/{new_placement.pk}/")
    assert detail.status_code == 200
    assert detail.json()["advisor"] is None


@pytest.mark.django_db
def test_uil_approval_does_not_carry_over_advisor_from_other_department(
    company,
    second_company,
    program,
    coordinator,
    other_advisor,
    uil_admin,
):
    coordinator_client = logged_in_client("coordinator")
    uil_client = logged_in_client("uil_admin")
    new_student, new_profile = make_student(
        program,
        username="wrong_dept_advisor_student",
        student_number="AMU/G77/13",
    )
    student_client = logged_in_client(new_student.username)
    created = create_placement(
        company,
        new_student,
        coordinator_client,
        title="Second Flow Intern",
    )
    old_placement = Placement.objects.get(pk=created["placement"]["id"])
    old_assignment = AdvisorAssignment.objects.create(
        placement=old_placement,
        advisor=other_advisor.advisor_profile,
        assigned_by=coordinator,
        assigned_at=timezone.now(),
        is_active=True,
    )
    target = target_position(second_company, "Wrong Department Target")

    change_request_id, response = submit_and_approve_uil(
        student_client,
        coordinator_client,
        uil_client,
        old_placement.pk,
        target.pk,
    )
    assert response.json()["status"] == "APPROVED"
    new_placement = Placement.objects.exclude(pk=old_placement.pk).get()
    assert not AdvisorAssignment.objects.filter(placement=new_placement).exists()
    old_assignment.refresh_from_db()
    assert old_assignment.is_active is False
    assert old_assignment.ended_at is not None

    approved_audit = AuditLog.objects.get(
        action="placement.change_request_uil_approved",
        entity_id=str(change_request_id),
    )
    assert approved_audit.metadata["carried_advisor_id"] is None
    assert approved_audit.metadata["new_advisor_assignment_id"] is None
    assert not AuditLog.objects.filter(
        action="placement.advisor_assigned",
        entity_id=str(new_placement.pk),
    ).exists()

    coordinator_notice = Notification.objects.get(
        recipient=coordinator, title="Company change completed"
    )
    assert "No eligible advisor was carried over" in coordinator_notice.message
    assert not Notification.objects.filter(
        title="Internship advisee company changed"
    ).exists()
    detail = coordinator_client.get(f"/api/placements/{new_placement.pk}/")
    assert detail.json()["advisor"] is None
