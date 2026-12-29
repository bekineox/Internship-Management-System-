"""Withdrawal of open company change requests and document preservation (A-45)."""

from datetime import datetime

import pytest
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.applications.models import Application
from apps.applications.tests.helpers import PDF_BYTES, logged_in_client
from apps.audit.models import AuditLog
from apps.documents.models import Document
from apps.notifications.models import Notification
from apps.placements.models import Placement, PlacementChangeRequest
from apps.placements.tests.change_request_helpers import (
    coordinator_decision,
    official_placement,
    submit_change_request,
    target_position,
    uil_decision,
    withdraw_change_request,
)


def _download(client, document_id):
    return client.get(f"/api/documents/{document_id}/download/")


def _response_bytes(response):
    return b"".join(response.streaming_content)


@pytest.mark.django_db
def test_withdraw_pending_and_awaiting_uil_request_and_preserve_document(
    company,
    second_company,
    student,
    other_student,
    coordinator,
    advisor,
    uil_admin,
    supervisor,
):
    coordinator_client = logged_in_client("coordinator")
    student_client = logged_in_client("student")
    placement = official_placement(company, student, coordinator_client, advisor)
    target = target_position(second_company, "Target Role")
    response = submit_change_request(student_client, placement.pk, target.pk)
    assert response.status_code == 201, response.content
    cr1_body = response.json()
    cr1 = cr1_body["id"]
    appeal_doc1 = cr1_body["appeal_document"]["id"]

    for client in (
        coordinator_client,
        logged_in_client("advisor"),
        logged_in_client("uil_admin"),
        logged_in_client("supervisor"),
        APIClient(),
    ):
        assert withdraw_change_request(client, cr1).status_code == 403
    other_student_client = logged_in_client("other_student")
    assert withdraw_change_request(other_student_client, cr1).status_code == 404
    assert withdraw_change_request(student_client, 99999).status_code == 404
    assert PlacementChangeRequest.objects.get(pk=cr1).status == "PENDING"

    response = withdraw_change_request(student_client, cr1)
    assert response.status_code == 200, response.content
    body = response.json()
    assert body["status"] == PlacementChangeRequest.Status.WITHDRAWN
    assert body["coordinator_decision"] == PlacementChangeRequest.Decision.PENDING
    assert body["coordinator_decided_by"] is None
    assert body["coordinator_decided_at"] is None
    assert body["coordinator_note"] == ""
    assert body["uil_decision"] == PlacementChangeRequest.Decision.PENDING
    assert body["uil_decided_by"] is None
    assert body["uil_decided_at"] is None
    assert body["uil_note"] == ""
    assert body["placement_status"] == Placement.Status.OFFICIAL
    assert body["appeal_document"]["id"] == appeal_doc1

    cr1_obj = PlacementChangeRequest.objects.get(pk=cr1)
    assert cr1_obj.status == PlacementChangeRequest.Status.WITHDRAWN
    placement.refresh_from_db()
    assert placement.status == Placement.Status.OFFICIAL
    old_application = Application.objects.get(pk=placement.application_id)
    assert old_application.status == Application.Status.PLACED
    assert Application.objects.count() == 1
    assert Placement.objects.count() == 1
    assert Document.objects.get(pk=appeal_doc1).change_request_id == cr1

    audit = AuditLog.objects.get(
        action="placement.change_request_withdrawn", entity_id=str(cr1)
    )
    assert audit.actor_id == student.pk
    assert audit.actor_role == User.Role.STUDENT
    assert audit.metadata["status_from"] == PlacementChangeRequest.Status.PENDING
    assert audit.metadata["status_to"] == PlacementChangeRequest.Status.WITHDRAWN
    assert audit.metadata["withdrawn_by_user_id"] == student.pk
    datetime.fromisoformat(audit.metadata["withdrawn_at"])
    assert audit.metadata["change_request_id"] == cr1
    assert audit.metadata["placement_id"] == placement.pk
    assert audit.metadata["current_company_id"] == company.pk
    assert audit.metadata["requested_company_id"] == second_company.pk

    notices = Notification.objects.filter(
        category=Notification.Category.PLACEMENT,
        title="Placement change request withdrawn",
    )
    assert [notice.recipient_id for notice in notices] == [coordinator.pk]
    message = notices.first().message
    assert student.full_name in message
    assert student.student_profile.student_number in message
    assert f"change request #{cr1}" in message
    assert f"placement #{placement.pk}" in message
    assert "Target Role" in message
    assert second_company.name in message
    assert not Notification.objects.filter(
        recipient=uil_admin, title="Placement change request withdrawn"
    ).exists()

    audit_count = AuditLog.objects.count()
    notification_count = Notification.objects.count()
    response = withdraw_change_request(student_client, cr1)
    assert response.status_code == 400
    assert "status" in response.json()
    assert AuditLog.objects.count() == audit_count
    assert Notification.objects.count() == notification_count

    # Awaiting-UIL request: coordinator may approve without a note, then withdraw.
    response = submit_change_request(
        student_client,
        placement.pk,
        target.pk,
        reason="Second request",
        filename="appeal-two.pdf",
    )
    assert response.status_code == 201, response.content
    cr2_body = response.json()
    cr2 = cr2_body["id"]
    appeal_doc2 = cr2_body["appeal_document"]["id"]
    response = coordinator_decision(coordinator_client, cr2, "APPROVED")
    assert response.status_code == 200, response.content
    assert response.json()["status"] == PlacementChangeRequest.Status.AWAITING_UIL
    assert response.json()["coordinator_note"] == ""

    audit_before_withdraw = AuditLog.objects.count()
    response = withdraw_change_request(student_client, cr2)
    assert response.status_code == 200, response.content
    body = response.json()
    assert body["status"] == PlacementChangeRequest.Status.WITHDRAWN
    assert body["coordinator_decision"] == PlacementChangeRequest.Decision.APPROVED
    assert body["coordinator_decided_by"] == coordinator.pk
    assert body["coordinator_decided_at"] is not None
    assert body["coordinator_note"] == ""
    assert body["uil_decision"] == PlacementChangeRequest.Decision.PENDING
    assert body["uil_decided_by"] is None
    assert body["uil_decided_at"] is None
    assert body["uil_note"] == ""
    assert body["placement_status"] == Placement.Status.OFFICIAL

    cr2_obj = PlacementChangeRequest.objects.get(pk=cr2)
    assert cr2_obj.status == PlacementChangeRequest.Status.WITHDRAWN
    assert cr2_obj.coordinator_decision == PlacementChangeRequest.Decision.APPROVED
    assert cr2_obj.coordinator_decided_by_id == coordinator.pk
    placement.refresh_from_db()
    assert placement.status == Placement.Status.OFFICIAL

    audit2 = AuditLog.objects.get(
        action="placement.change_request_withdrawn", entity_id=str(cr2)
    )
    assert AuditLog.objects.count() == audit_before_withdraw + 1
    assert audit2.actor_id == student.pk
    assert audit2.metadata["status_from"] == PlacementChangeRequest.Status.AWAITING_UIL
    assert audit2.metadata["status_to"] == PlacementChangeRequest.Status.WITHDRAWN
    assert audit2.metadata["withdrawn_by_user_id"] == student.pk
    assert audit2.metadata["change_request_id"] == cr2

    withdrawn_notices = Notification.objects.filter(
        title="Placement change request withdrawn"
    ).order_by("id")
    assert withdrawn_notices.count() == 3
    new_notices = withdrawn_notices[1:]
    assert {notice.recipient_id for notice in new_notices} == {
        coordinator.pk,
        uil_admin.pk,
    }
    for notice in new_notices:
        assert f"change request #{cr2}" in notice.message
        assert f"placement #{placement.pk}" in notice.message
        assert "Second request" not in notice.message
        assert second_company.name in notice.message

    # The appeal document stays linked and downloadable after withdrawal.
    assert Document.objects.get(pk=appeal_doc2).change_request_id == cr2
    response = _download(student_client, appeal_doc2)
    assert response.status_code == 200
    assert "appeal-two.pdf" in response["Content-Disposition"]
    assert _response_bytes(response) == PDF_BYTES

    assert coordinator_decision(coordinator_client, cr2, "APPROVED").status_code == 400
    assert uil_decision(logged_in_client("uil_admin"), cr2, "APPROVED").status_code == 400

    # Withdrawal frees the single open-request slot for a third request.
    response = submit_change_request(
        student_client, placement.pk, target.pk, reason="Third request"
    )
    assert response.status_code == 201, response.content
    assert PlacementChangeRequest.objects.count() == 3
    assert PlacementChangeRequest.objects.filter(
        placement=placement,
        status__in=[
            PlacementChangeRequest.Status.PENDING,
            PlacementChangeRequest.Status.AWAITING_UIL,
        ],
    ).count() == 1
