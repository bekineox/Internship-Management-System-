"""UIL approval revalidates the placement, application and target transactionally (A-45)."""

import pytest

from apps.applications.models import Application
from apps.applications.tests.helpers import logged_in_client, make_student
from apps.audit.models import AuditLog
from apps.companies.models import Company
from apps.notifications.models import Notification
from apps.opportunities.models import Position
from apps.opportunities.selectors import reserved_slots_for
from apps.placements.models import AdvisorAssignment, Placement
from apps.placements.tests.change_request_helpers import (
    official_placement,
    submit_and_coordinator_approve,
    target_position,
    uil_decision,
)


@pytest.mark.django_db
def test_uil_approval_revalidates_and_rolls_back_on_failures(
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
    old_application = Application.objects.get(pk=old_placement.application_id)
    old_assignment = AdvisorAssignment.objects.get(
        placement=old_placement, is_active=True
    )
    target = target_position(second_company, "Revalidation Target", slots=1)
    change_request_id = submit_and_coordinator_approve(
        student_client,
        coordinator_client,
        old_placement.pk,
        target.pk,
    )
    audit_count = AuditLog.objects.count()
    notification_count = Notification.objects.count()

    def assert_no_approval_effects(*, expected_target_reserved=0):
        from apps.placements.models import PlacementChangeRequest

        change_request = PlacementChangeRequest.objects.get(pk=change_request_id)
        assert change_request.status == PlacementChangeRequest.Status.AWAITING_UIL
        assert change_request.uil_decision == "PENDING"
        assert change_request.uil_decided_by_id is None
        assert change_request.uil_decided_at is None
        assert change_request.uil_note == ""
        assert AuditLog.objects.count() == audit_count
        assert Notification.objects.count() == notification_count
        assert Placement.objects.count() == 1
        assert Application.objects.filter(position=target, status="PLACED").count() == 0
        assert reserved_slots_for(target) == expected_target_reserved
        old_assignment.refresh_from_db()
        assert old_assignment.is_active is True
        assert old_assignment.ended_at is None
        assert not AuditLog.objects.filter(
            action="placement.change_request_uil_approved"
        ).exists()

    def approve():
        return uil_decision(uil_client, change_request_id, "APPROVED", note="Try")

    # 1. Target position retired.
    Position.objects.filter(pk=target.pk).update(status=Position.Status.RETIRED)
    response = approve()
    assert response.status_code == 400
    assert "requested_position" in response.json()
    assert_no_approval_effects()
    Position.objects.filter(pk=target.pk).update(status=Position.Status.ACTIVE)

    # 2. Target company inactive.
    Company.objects.filter(pk=second_company.pk).update(is_active=False)
    response = approve()
    assert response.status_code == 400
    assert "requested_position" in response.json()
    assert_no_approval_effects()
    Company.objects.filter(pk=second_company.pk).update(is_active=True)

    # 3. Target position has no free slot.
    blocker_user, blocker_profile = make_student(
        student.student_profile.program,
        username="revalidation_blocker",
        student_number="AMU/G88/13",
    )
    blocker_application = Application.objects.create(
        student=blocker_profile,
        position=target,
        status=Application.Status.APPROVED,
    )
    response = approve()
    assert response.status_code == 400
    assert "requested_position" in response.json()
    assert_no_approval_effects(expected_target_reserved=1)
    blocker_application.status = Application.Status.CANCELLED
    blocker_application.save(update_fields=["status"])

    # 4. Target position moved to the same company as the current placement.
    Position.objects.filter(pk=target.pk).update(company=company)
    response = approve()
    assert response.status_code == 400
    assert "requested_position" in response.json()
    assert_no_approval_effects()
    Position.objects.filter(pk=target.pk).update(company=second_company)

    # 5. Student has an active application for the target position.
    pending_application = Application.objects.create(
        student=student.student_profile,
        position=target,
        status=Application.Status.PENDING,
    )
    response = approve()
    assert response.status_code == 400
    assert "requested_position" in response.json()
    assert_no_approval_effects()
    pending_application.status = Application.Status.CANCELLED
    pending_application.save(update_fields=["status"])

    # 6. Old placement is no longer OFFICIAL.
    Placement.objects.filter(pk=old_placement.pk).update(
        status=Placement.Status.CANCELLED
    )
    response = approve()
    assert response.status_code == 400
    assert "status" in response.json()
    assert_no_approval_effects()
    Placement.objects.filter(pk=old_placement.pk).update(
        status=Placement.Status.OFFICIAL
    )

    # 7. Old application is no longer PLACED.
    Application.objects.filter(pk=old_application.pk).update(
        status=Application.Status.CANCELLED
    )
    response = approve()
    assert response.status_code == 400
    assert "status" in response.json()
    assert_no_approval_effects()
    Application.objects.filter(pk=old_application.pk).update(
        status=Application.Status.PLACED
    )

    # Once all conditions hold, approval executes the full change.
    response = approve()
    assert response.status_code == 200, response.content
    assert response.json()["status"] == "APPROVED"
    assert Placement.objects.count() == 2
    new_placement = Placement.objects.exclude(pk=old_placement.pk).get()
    assert new_placement.status == Placement.Status.OFFICIAL
    assert Application.objects.filter(position=target, status="PLACED").count() == 1
    assert AuditLog.objects.filter(
        action="placement.change_request_uil_approved"
    ).count() == 1
