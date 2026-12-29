"""Coordinator and UIL rejection decisions for company change requests (A-45)."""

from datetime import datetime

import pytest
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.applications.models import Application
from apps.applications.tests.helpers import logged_in_client
from apps.audit.models import AuditLog
from apps.notifications.models import Notification
from apps.opportunities.selectors import reserved_slots_for
from apps.placements.models import AdvisorAssignment, Placement, PlacementChangeRequest
from apps.placements.tests.change_request_helpers import (
    coordinator_decision,
    official_placement,
    submit_change_request,
    target_position,
    uil_decision,
)


def _inactive_uil(department):
    user = User.objects.create_user(
        username="inactive_uil",
        email="inactive_uil@amu.edu.et",
        password="Unused!2026",
        full_name="Inactive UIL",
        role=User.Role.UIL_ADMIN,
        must_change_password=False,
    )
    User.objects.filter(pk=user.pk).update(is_active=False)
    return user


@pytest.mark.django_db
def test_coordinator_decision_permissions_validation_effects_and_notifications(
    company,
    second_company,
    student,
    coordinator,
    other_coordinator,
    advisor,
    uil_admin,
    supervisor,
    department,
):
    coordinator_client = logged_in_client("coordinator")
    student_client = logged_in_client("student")
    placement = official_placement(company, student, coordinator_client, advisor)
    target = target_position(second_company, "Target Role")
    response = submit_change_request(student_client, placement.pk, target.pk)
    assert response.status_code == 201, response.content
    cr1 = response.json()["id"]

    submit_audit = AuditLog.objects.get(
        action="placement.change_requested", entity_id=str(cr1)
    )
    submit_notice_count = Notification.objects.filter(
        title="Placement change request submitted"
    ).count()

    for client in (
        student_client,
        logged_in_client("advisor"),
        logged_in_client("uil_admin"),
        logged_in_client("supervisor"),
        APIClient(),
    ):
        assert (
            coordinator_decision(client, cr1, "APPROVED").status_code == 403
        )
    other_coordinator_client = logged_in_client("other_coordinator")
    assert (
        coordinator_decision(other_coordinator_client, cr1, "APPROVED").status_code
        == 404
    )
    assert (
        coordinator_decision(coordinator_client, 99999, "APPROVED").status_code
        == 404
    )

    invalid_payloads = [
        ({}, "decision"),
        ({"decision": "MAYBE"}, "decision"),
        ({"decision": "REJECTED"}, "note"),
        ({"decision": "REJECTED", "note": "   "}, "note"),
        ({"decision": "REJECTED", "note": "x" * 2001}, "note"),
        ({"decision": "APPROVED", "note": "x" * 2001}, "note"),
    ]
    for payload, field in invalid_payloads:
        response = coordinator_client.post(
            f"/api/change-requests/{cr1}/coordinator-decision/",
            payload,
            format="json",
        )
        assert response.status_code == 400, (payload, response.content)
        assert field in response.json(), (payload, response.content)
    cr = PlacementChangeRequest.objects.get(pk=cr1)
    assert cr.status == PlacementChangeRequest.Status.PENDING
    assert cr.coordinator_decision == PlacementChangeRequest.Decision.PENDING
    assert AuditLog.objects.filter(
        action__startswith="placement.change_request_coordinator"
    ).count() == 0
    assert Notification.objects.filter(
        title__startswith="Placement change request"
    ).count() == submit_notice_count

    response = coordinator_decision(
        coordinator_client, cr1, "REJECTED", note="  Not eligible yet  "
    )
    assert response.status_code == 200, response.content
    body = response.json()
    assert body["status"] == PlacementChangeRequest.Status.REJECTED
    assert body["coordinator_decision"] == PlacementChangeRequest.Decision.REJECTED
    assert body["coordinator_decided_by"] == coordinator.pk
    assert body["coordinator_decided_by_name"] == coordinator.full_name
    assert body["coordinator_decided_at"] is not None
    assert body["coordinator_note"] == "Not eligible yet"
    assert body["uil_decision"] == PlacementChangeRequest.Decision.PENDING
    assert body["uil_decided_by"] is None
    assert body["uil_decided_at"] is None
    assert body["uil_note"] == ""
    assert body["placement_status"] == Placement.Status.OFFICIAL

    cr.refresh_from_db()
    assert cr.status == PlacementChangeRequest.Status.REJECTED
    assert cr.coordinator_note == "Not eligible yet"
    assert cr.coordinator_decided_at is not None
    placement.refresh_from_db()
    assert placement.status == Placement.Status.OFFICIAL
    old_application = Application.objects.get(pk=placement.application_id)
    assert old_application.status == Application.Status.PLACED
    assert Application.objects.count() == 1
    assert Placement.objects.count() == 1
    assert reserved_slots_for(target) == 0
    assert AdvisorAssignment.objects.filter(
        placement=placement, is_active=True
    ).count() == 1

    audit = AuditLog.objects.get(
        action="placement.change_request_coordinator_rejected",
        entity_id=str(cr1),
    )
    assert audit.actor_id == coordinator.pk
    assert audit.actor_role == User.Role.COORDINATOR
    assert audit.metadata["decision"] == "REJECTED"
    assert audit.metadata["note"] == "Not eligible yet"
    assert audit.metadata["status_from"] == PlacementChangeRequest.Status.PENDING
    assert audit.metadata["status_to"] == PlacementChangeRequest.Status.REJECTED
    assert audit.metadata["decided_by_user_id"] == coordinator.pk
    assert audit.metadata["decided_at"] != submit_audit.metadata.get("created_at")
    datetime.fromisoformat(audit.metadata["decided_at"])
    assert audit.metadata["change_request_id"] == cr1
    assert audit.metadata["placement_id"] == placement.pk
    assert audit.metadata["current_company_id"] == company.pk
    assert audit.metadata["requested_company_id"] == second_company.pk

    reject_notices = Notification.objects.filter(
        category=Notification.Category.PLACEMENT,
        title="Placement change request rejected",
    )
    assert [notice.recipient_id for notice in reject_notices] == [student.pk]
    message = reject_notices.first().message
    assert "rejected by the department coordinator" in message
    assert "Not eligible yet" in message
    assert "Your original placement remains in force" in message
    assert not Notification.objects.filter(
        title="Placement change request awaiting UIL approval"
    ).exists()

    # Decided requests cannot be decided again.
    response = coordinator_decision(coordinator_client, cr1, "APPROVED")
    assert response.status_code == 400
    assert "status" in response.json()

    # A new request can be submitted once the previous one is closed.
    response = submit_change_request(
        student_client, placement.pk, target.pk, reason="Second attempt"
    )
    assert response.status_code == 201, response.content
    cr2 = response.json()["id"]

    inactive_uil = _inactive_uil(department)
    response = coordinator_decision(
        coordinator_client, cr2, "APPROVED", note="  Forwarded to UIL  "
    )
    assert response.status_code == 200, response.content
    body = response.json()
    assert body["status"] == PlacementChangeRequest.Status.AWAITING_UIL
    assert body["coordinator_decision"] == PlacementChangeRequest.Decision.APPROVED
    assert body["coordinator_decided_by"] == coordinator.pk
    assert body["coordinator_note"] == "Forwarded to UIL"
    assert body["uil_decision"] == PlacementChangeRequest.Decision.PENDING
    assert body["uil_decided_by"] is None
    assert body["placement_status"] == Placement.Status.OFFICIAL

    cr2_obj = PlacementChangeRequest.objects.get(pk=cr2)
    assert cr2_obj.status == PlacementChangeRequest.Status.AWAITING_UIL
    placement.refresh_from_db()
    assert placement.status == Placement.Status.OFFICIAL
    old_application.refresh_from_db()
    assert old_application.status == Application.Status.PLACED
    assert Application.objects.count() == 1
    assert Placement.objects.count() == 1

    approved_audit = AuditLog.objects.get(
        action="placement.change_request_coordinator_approved",
        entity_id=str(cr2),
    )
    assert approved_audit.actor_id == coordinator.pk
    assert approved_audit.metadata["decision"] == "APPROVED"
    assert approved_audit.metadata["note"] == "Forwarded to UIL"
    assert approved_audit.metadata["status_from"] == PlacementChangeRequest.Status.PENDING
    assert approved_audit.metadata["status_to"] == PlacementChangeRequest.Status.AWAITING_UIL

    approved_notices = Notification.objects.filter(
        title="Placement change request approved by department"
    )
    assert [notice.recipient_id for notice in approved_notices] == [student.pk]
    student_message = approved_notices.first().message
    assert company.name in student_message
    assert second_company.name in student_message
    assert "Forwarded to UIL" in student_message
    assert "Your original placement remains in force" in student_message

    awaiting_notices = Notification.objects.filter(
        title="Placement change request awaiting UIL approval"
    )
    assert [notice.recipient_id for notice in awaiting_notices] == [uil_admin.pk]
    assert inactive_uil.pk not in {
        notice.recipient_id for notice in awaiting_notices
    }
    uil_message = awaiting_notices.first().message
    assert f"Change request #{cr2}" in uil_message
    assert student.full_name in uil_message
    assert student.student_profile.student_number in uil_message
    assert company.name in uil_message
    assert second_company.name in uil_message
    assert "Target Role" in uil_message

    response = coordinator_decision(coordinator_client, cr2, "APPROVED")
    assert response.status_code == 400
    assert "status" in response.json()
    assert AuditLog.objects.filter(
        action="placement.change_request_coordinator_approved"
    ).count() == 1


@pytest.mark.django_db
def test_uil_rejection_permissions_validation_keeps_placement_and_notifies(
    company,
    second_company,
    student,
    coordinator,
    other_coordinator,
    advisor,
    uil_admin,
    supervisor,
):
    coordinator_client = logged_in_client("coordinator")
    uil_client = logged_in_client("uil_admin")
    student_client = logged_in_client("student")
    placement = official_placement(company, student, coordinator_client, advisor)
    target = target_position(second_company, "Target Role")
    response = submit_change_request(student_client, placement.pk, target.pk)
    assert response.status_code == 201, response.content
    cr_id = response.json()["id"]

    for client in (
        student_client,
        coordinator_client,
        logged_in_client("advisor"),
        logged_in_client("supervisor"),
        APIClient(),
    ):
        assert uil_decision(client, cr_id, "APPROVED").status_code == 403
    assert uil_decision(uil_client, 99999, "APPROVED").status_code == 404

    # UIL cannot decide before the coordinator approves.
    response = uil_decision(uil_client, cr_id, "APPROVED")
    assert response.status_code == 400
    assert "status" in response.json()
    cr = PlacementChangeRequest.objects.get(pk=cr_id)
    assert cr.status == PlacementChangeRequest.Status.PENDING
    assert cr.uil_decision == PlacementChangeRequest.Decision.PENDING

    # Coordinator approval without a note is allowed.
    response = coordinator_decision(coordinator_client, cr_id, "APPROVED")
    assert response.status_code == 200, response.content
    assert response.json()["coordinator_note"] == ""
    assert response.json()["status"] == PlacementChangeRequest.Status.AWAITING_UIL
    audit_count = AuditLog.objects.count()
    notification_count = Notification.objects.count()

    invalid_payloads = [
        ({}, "decision"),
        ({"decision": "MAYBE"}, "decision"),
        ({"decision": "REJECTED"}, "note"),
        ({"decision": "REJECTED", "note": "   "}, "note"),
        ({"decision": "REJECTED", "note": "x" * 2001}, "note"),
        ({"decision": "APPROVED", "note": "x" * 2001}, "note"),
    ]
    for payload, field in invalid_payloads:
        response = uil_client.post(
            f"/api/change-requests/{cr_id}/uil-decision/",
            payload,
            format="json",
        )
        assert response.status_code == 400, (payload, response.content)
        assert field in response.json(), (payload, response.content)
    assert AuditLog.objects.count() == audit_count
    assert Notification.objects.count() == notification_count
    cr.refresh_from_db()
    assert cr.status == PlacementChangeRequest.Status.AWAITING_UIL
    assert cr.uil_decision == PlacementChangeRequest.Decision.PENDING
    assert cr.uil_decided_by_id is None
    assert cr.uil_decided_at is None
    assert cr.uil_note == ""

    response = uil_decision(
        uil_client, cr_id, "REJECTED", note="  Budget mismatch  "
    )
    assert response.status_code == 200, response.content
    body = response.json()
    assert body["status"] == PlacementChangeRequest.Status.REJECTED
    assert body["coordinator_decision"] == PlacementChangeRequest.Decision.APPROVED
    assert body["coordinator_decided_by"] == coordinator.pk
    assert body["coordinator_note"] == ""
    assert body["uil_decision"] == PlacementChangeRequest.Decision.REJECTED
    assert body["uil_decided_by"] == uil_admin.pk
    assert body["uil_decided_by_name"] == uil_admin.full_name
    assert body["uil_decided_at"] is not None
    assert body["uil_note"] == "Budget mismatch"
    assert body["placement_status"] == Placement.Status.OFFICIAL

    cr.refresh_from_db()
    assert cr.status == PlacementChangeRequest.Status.REJECTED
    assert cr.uil_note == "Budget mismatch"
    assert cr.uil_decided_by_id == uil_admin.pk
    placement.refresh_from_db()
    assert placement.status == Placement.Status.OFFICIAL
    old_application = Application.objects.get(pk=placement.application_id)
    assert old_application.status == Application.Status.PLACED
    assert Application.objects.count() == 1
    assert Placement.objects.count() == 1
    assert reserved_slots_for(target) == 0
    assignment = AdvisorAssignment.objects.get(placement=placement, is_active=True)
    assert assignment.ended_at is None

    audit = AuditLog.objects.get(
        action="placement.change_request_uil_rejected", entity_id=str(cr_id)
    )
    assert audit.actor_id == uil_admin.pk
    assert audit.actor_role == User.Role.UIL_ADMIN
    assert audit.metadata["decision"] == "REJECTED"
    assert audit.metadata["note"] == "Budget mismatch"
    assert audit.metadata["status_from"] == PlacementChangeRequest.Status.AWAITING_UIL
    assert audit.metadata["status_to"] == PlacementChangeRequest.Status.REJECTED
    assert audit.metadata["decided_by_user_id"] == uil_admin.pk
    datetime.fromisoformat(audit.metadata["decided_at"])
    assert audit.metadata["change_request_id"] == cr_id
    assert audit.metadata["placement_id"] == placement.pk
    assert audit.metadata["current_company_id"] == company.pk
    assert audit.metadata["requested_company_id"] == second_company.pk

    student_notices = Notification.objects.filter(
        title="Placement change request rejected"
    )
    assert [notice.recipient_id for notice in student_notices] == [student.pk]
    student_message = student_notices.first().message
    assert "rejected by the UIL office" in student_message
    assert "Budget mismatch" in student_message
    assert "Your original placement remains in force" in student_message

    coordinator_notices = Notification.objects.filter(
        title="Placement change request rejected by UIL"
    )
    assert [notice.recipient_id for notice in coordinator_notices] == [coordinator.pk]
    coordinator_message = coordinator_notices.first().message
    assert f"change request #{cr_id}" in coordinator_message
    assert student.full_name in coordinator_message
    assert student.student_profile.student_number in coordinator_message
    assert company.name in coordinator_message
    assert "Budget mismatch" in coordinator_message
    assert other_coordinator.pk not in {
        notice.recipient_id for notice in coordinator_notices
    }
    assert not Notification.objects.filter(
        recipient=advisor, title__icontains="change request"
    ).exists()
    assert not Notification.objects.filter(
        title__startswith="Company change"
    ).exists()

    assert uil_decision(uil_client, cr_id, "APPROVED").status_code == 400
    assert coordinator_decision(coordinator_client, cr_id, "APPROVED").status_code == 400
