"""UIL approval executes the company switch and issues the replacement placement (A-45)."""

from datetime import datetime, timedelta

import pytest

from apps.accounts.models import User
from apps.applications.models import Application
from apps.applications.tests.helpers import PDF_BYTES, logged_in_client
from apps.audit.models import AuditLog
from apps.documents.models import Document
from apps.documents.services import create_document
from apps.evaluations.models import SupervisorEvaluation
from apps.logbooks.models import Attendance, LogEntry
from apps.logbooks.tests.helpers import record_absence, record_log
from apps.notifications.models import Notification
from apps.opportunities.selectors import reserved_slots_for
from apps.placements.models import AdvisorAssignment, Placement, PlacementChangeRequest
from apps.placements.tests.change_request_helpers import (
    coordinator_decision,
    official_placement,
    submit_and_approve_uil,
    target_position,
    uil_decision,
    withdraw_change_request,
)
from apps.reports.models import FinalReport


def _seed_old_records(placement, student, supervisor):
    today = placement.start_date + timedelta(days=5)
    log = record_log(placement, today, activities="Old company work")
    attendance = record_absence(placement, today)
    report_document = create_document(
        document_type=Document.DocumentType.FINAL_REPORT,
        data=PDF_BYTES,
        filename="old-report.pdf",
        content_type="application/pdf",
        uploaded_by=student,
        placement=placement,
    )
    report = FinalReport.objects.create(
        placement=placement,
        document=report_document,
        submitted_at=placement.created_at,
        is_late=False,
    )
    evaluation = SupervisorEvaluation.objects.create(
        placement=placement,
        supervisor=supervisor.supervisor_profile,
        status=SupervisorEvaluation.Status.SUBMITTED,
        evaluation_date=today,
        submitted_at=placement.created_at,
        comments="Old company evaluation",
    )
    return {
        "log": log,
        "attendance": attendance,
        "report_document": report_document,
        "report": report,
        "evaluation": evaluation,
    }


@pytest.mark.django_db
def test_uil_approval_executes_company_change_and_carries_over_advisor(
    company,
    second_company,
    student,
    coordinator,
    other_coordinator,
    advisor,
    supervisor,
    uil_admin,
):
    coordinator_client = logged_in_client("coordinator")
    student_client = logged_in_client("student")
    uil_client = logged_in_client("uil_admin")
    old_placement = official_placement(
        company, student, coordinator_client, advisor
    )
    report_deadline = old_placement.start_date + timedelta(days=30)
    Placement.objects.filter(pk=old_placement.pk).update(
        report_deadline=report_deadline,
        absence_failure_triggered=True,
    )
    old_placement.refresh_from_db()
    old_application = Application.objects.get(pk=old_placement.application_id)
    old_position = old_placement.application.position
    old_company = old_position.company
    old_assignment = AdvisorAssignment.objects.get(
        placement=old_placement, is_active=True
    )
    old_records = _seed_old_records(old_placement, student, supervisor)
    target = target_position(second_company, "Data Analyst Intern", slots=2)

    change_request_id, response = submit_and_approve_uil(
        student_client,
        coordinator_client,
        uil_client,
        old_placement.pk,
        target.pk,
        reason="Better role fit",
        coordinator_note="Department supports",
        uil_note="  Approved after review  ",
    )
    body = response.json()
    assert body["id"] == change_request_id
    assert body["status"] == PlacementChangeRequest.Status.APPROVED
    assert body["coordinator_decision"] == PlacementChangeRequest.Decision.APPROVED
    assert body["coordinator_decided_by"] == coordinator.pk
    assert body["coordinator_note"] == "Department supports"
    assert body["uil_decision"] == PlacementChangeRequest.Decision.APPROVED
    assert body["uil_decided_by"] == uil_admin.pk
    assert body["uil_decided_by_name"] == uil_admin.full_name
    assert body["uil_decided_at"] is not None
    assert body["uil_note"] == "Approved after review"
    assert body["placement"] == old_placement.pk
    assert body["placement_status"] == Placement.Status.CANCELLED
    assert body["current_position"]["company"]["name"] == old_company.name
    assert body["requested_position"]["id"] == target.pk
    assert body["requested_position"]["company"]["name"] == second_company.name
    assert body["appeal_document"]["change_request"] == change_request_id

    change_request = PlacementChangeRequest.objects.get(pk=change_request_id)
    assert change_request.status == PlacementChangeRequest.Status.APPROVED
    assert change_request.uil_note == "Approved after review"
    assert change_request.uil_decided_by_id == uil_admin.pk
    assert change_request.uil_decided_at is not None

    old_placement.refresh_from_db()
    assert old_placement.status == Placement.Status.CANCELLED
    assert old_placement.cancelled_at is not None
    assert old_placement.cancellation_reason == (
        f"Company change request #{change_request_id} approved by UIL."
    )
    assert old_placement.absence_failure_triggered is True
    old_application.refresh_from_db()
    assert old_application.status == Application.Status.CANCELLED
    assert old_application.reviewed_by_id == uil_admin.pk
    assert old_application.reviewed_at is not None
    assert f"change request #{change_request_id}" in old_application.decision_note
    assert "Data Analyst Intern" in old_application.decision_note

    new_applications = Application.objects.exclude(pk=old_application.pk)
    assert new_applications.count() == 1
    new_application = new_applications.get()
    assert new_application.student_id == student.student_profile.pk
    assert new_application.position_id == target.pk
    assert new_application.status == Application.Status.PLACED
    assert new_application.reviewed_by_id == uil_admin.pk
    assert new_application.reviewed_at is not None
    assert f"change request #{change_request_id}" in new_application.decision_note
    assert f"application #{old_application.pk}" in new_application.decision_note

    new_placements = Placement.objects.exclude(pk=old_placement.pk)
    assert new_placements.count() == 1
    new_placement = new_placements.select_related(
        "application__position__company"
    ).get()
    assert new_placement.application_id == new_application.pk
    assert new_placement.status == Placement.Status.OFFICIAL
    assert new_placement.start_date == old_placement.start_date
    assert new_placement.end_date == old_placement.end_date
    assert new_placement.report_deadline == report_deadline
    assert new_placement.absence_failure_triggered is False
    assert new_placement.verified_by_id == uil_admin.pk
    assert new_placement.verified_at is not None
    assert new_placement.uil_endorsed_at is None
    assert new_placement.cancelled_at is None
    assert new_placement.completed_at is None

    old_assignment.refresh_from_db()
    assert old_assignment.is_active is False
    assert old_assignment.ended_at is not None
    new_assignments = AdvisorAssignment.objects.filter(placement=new_placement)
    assert new_assignments.count() == 1
    new_assignment = new_assignments.select_related("advisor__user").get()
    assert new_assignment.advisor_id == advisor.advisor_profile.pk
    assert new_assignment.assigned_by_id == uil_admin.pk
    assert new_assignment.assigned_at is not None
    assert new_assignment.ended_at is None
    assert new_assignment.is_active is True
    assert f"placement #{old_placement.pk}" in new_assignment.change_reason
    assert f"change request #{change_request_id}" in new_assignment.change_reason
    assert AdvisorAssignment.objects.filter(
        placement=old_placement, is_active=True
    ).count() == 0

    # Old records remain attached to the cancelled placement and are not copied.
    assert LogEntry.objects.filter(placement=old_placement).count() == 1
    assert LogEntry.objects.filter(placement=new_placement).count() == 0
    assert Attendance.objects.filter(placement=old_placement).count() == 1
    assert Attendance.objects.filter(placement=new_placement).count() == 0
    assert SupervisorEvaluation.objects.filter(placement=old_placement).count() == 1
    assert SupervisorEvaluation.objects.filter(placement=new_placement).count() == 0
    assert FinalReport.objects.filter(placement=old_placement).count() == 1
    assert not FinalReport.objects.filter(placement=new_placement).exists()
    old_docs = Document.objects.filter(placement=old_placement)
    assert old_docs.count() == 1
    assert old_docs.get().pk == old_records["report_document"].pk
    assert Document.objects.filter(placement=new_placement).count() == 0
    assert Document.objects.filter(change_request_id=change_request_id).count() == 1
    assert Document.objects.filter(application=old_application).count() == 2
    assert Document.objects.filter(application=new_application).count() == 0

    assert reserved_slots_for(old_position) == 0
    assert reserved_slots_for(target) == 1

    approved_audit = AuditLog.objects.get(
        action="placement.change_request_uil_approved",
        entity_id=str(change_request_id),
    )
    assert approved_audit.actor_id == uil_admin.pk
    assert approved_audit.actor_role == User.Role.UIL_ADMIN
    assert approved_audit.metadata["decision"] == "APPROVED"
    assert approved_audit.metadata["note"] == "Approved after review"
    assert approved_audit.metadata["status_from"] == (
        PlacementChangeRequest.Status.AWAITING_UIL
    )
    assert approved_audit.metadata["status_to"] == PlacementChangeRequest.Status.APPROVED
    assert approved_audit.metadata["decided_by_user_id"] == uil_admin.pk
    datetime.fromisoformat(approved_audit.metadata["decided_at"])
    assert approved_audit.metadata["change_request_id"] == change_request_id
    assert approved_audit.metadata["placement_id"] == old_placement.pk
    assert approved_audit.metadata["new_placement_id"] == new_placement.pk
    assert approved_audit.metadata["new_application_id"] == new_application.pk
    assert approved_audit.metadata["ended_advisor_assignment_ids"] == [
        old_assignment.pk
    ]
    assert approved_audit.metadata["carried_advisor_id"] == advisor.advisor_profile.pk
    assert approved_audit.metadata["new_advisor_assignment_id"] == new_assignment.pk

    cancelled_audit = AuditLog.objects.get(
        action="placement.cancelled", entity_id=str(old_placement.pk)
    )
    assert cancelled_audit.actor_id == uil_admin.pk
    assert cancelled_audit.metadata["placement_id"] == old_placement.pk
    assert cancelled_audit.metadata["application_id"] == old_application.pk
    assert cancelled_audit.metadata["placement_from"] == Placement.Status.OFFICIAL
    assert cancelled_audit.metadata["placement_to"] == Placement.Status.CANCELLED
    assert cancelled_audit.metadata["application_from"] == Application.Status.PLACED
    assert cancelled_audit.metadata["application_to"] == Application.Status.CANCELLED
    assert cancelled_audit.metadata["reason"] == old_placement.cancellation_reason
    assert cancelled_audit.metadata["reserved_slots_before"] == 1
    assert cancelled_audit.metadata["reserved_slots_after"] == 0
    assert cancelled_audit.metadata["slots"] == old_position.slots
    assert cancelled_audit.metadata["ended_advisor_assignment_ids"] == [
        old_assignment.pk
    ]
    assert cancelled_audit.metadata["change_request_id"] == change_request_id
    assert cancelled_audit.metadata["replacement_placement_id"] == new_placement.pk

    created_audit = AuditLog.objects.get(
        action="placement.created", entity_id=str(new_placement.pk)
    )
    assert created_audit.actor_id == uil_admin.pk
    assert created_audit.metadata["placement_id"] == new_placement.pk
    assert created_audit.metadata["application_id"] == new_application.pk
    assert created_audit.metadata["position_id"] == target.pk
    assert created_audit.metadata["company_id"] == second_company.pk
    assert created_audit.metadata["start_date"] == new_placement.start_date.isoformat()
    assert created_audit.metadata["end_date"] == new_placement.end_date.isoformat()
    assert created_audit.metadata["report_deadline"] == report_deadline.isoformat()
    assert created_audit.metadata["status"] == Placement.Status.OFFICIAL
    assert created_audit.metadata["verified_by_user_id"] == uil_admin.pk
    assert created_audit.metadata["verified_at"] is not None
    assert created_audit.metadata["change_request_id"] == change_request_id
    assert created_audit.metadata["source_placement_id"] == old_placement.pk
    assert created_audit.metadata["source_application_id"] == old_application.pk

    carried_audit = AuditLog.objects.get(
        action="placement.advisor_assigned", entity_id=str(new_placement.pk)
    )
    assert carried_audit.actor_id == uil_admin.pk
    assert carried_audit.metadata["placement_id"] == new_placement.pk
    assert carried_audit.metadata["assignment_id"] == new_assignment.pk
    assert carried_audit.metadata["advisor_id"] == advisor.advisor_profile.pk
    assert carried_audit.metadata["advisor_user_id"] == advisor.pk
    assert carried_audit.metadata["advisor_name"] == advisor.full_name
    assert carried_audit.metadata["previous_advisor_id"] == advisor.advisor_profile.pk
    assert carried_audit.metadata["previous_assignment_id"] is None
    assert carried_audit.metadata["reassigned"] is False
    assert carried_audit.metadata["change_request_id"] == change_request_id
    assert carried_audit.metadata["source_placement_id"] == old_placement.pk

    student_notices = Notification.objects.filter(
        category=Notification.Category.PLACEMENT,
        title="Company change request approved",
    )
    assert [notice.recipient_id for notice in student_notices] == [student.pk]
    student_message = student_notices.first().message
    assert f"Placement #{old_placement.pk}" in student_message
    assert old_company.name in student_message
    assert second_company.name in student_message
    assert f"new official placement #{new_placement.pk}" in student_message
    assert "Data Analyst Intern" in student_message
    assert (
        f"({new_placement.start_date} to {new_placement.end_date})"
        in student_message
    )
    assert f"Your academic advisor {advisor.full_name}" in student_message
    assert (
        f"Your earlier records remain attached to placement #{old_placement.pk}."
        in student_message
    )

    coordinator_notices = Notification.objects.filter(
        category=Notification.Category.PLACEMENT,
        title="Company change completed",
    )
    assert [notice.recipient_id for notice in coordinator_notices] == [coordinator.pk]
    coordinator_message = coordinator_notices.first().message
    assert f"change request #{change_request_id}" in coordinator_message
    assert student.full_name in coordinator_message
    assert old_company.name in coordinator_message
    assert second_company.name in coordinator_message
    assert f"placement #{new_placement.pk}" in coordinator_message
    assert f"Advisor {advisor.full_name} was carried over." in coordinator_message
    assert other_coordinator.pk not in {
        notice.recipient_id for notice in coordinator_notices
    }

    advisor_notices = Notification.objects.filter(
        category=Notification.Category.PLACEMENT,
        title="Internship advisee company changed",
    )
    assert [notice.recipient_id for notice in advisor_notices] == [advisor.pk]
    advisor_message = advisor_notices.first().message
    assert student.full_name in advisor_message
    assert student.student_profile.student_number in advisor_message
    assert old_company.name in advisor_message
    assert second_company.name in advisor_message
    assert f"#{new_placement.pk}" in advisor_message
    assert "Data Analyst Intern" in advisor_message

    # Read endpoints reflect the new placement and archived old placement.
    detail = student_client.get(f"/api/placements/{new_placement.pk}/")
    assert detail.status_code == 200, detail.content
    assert detail.json()["status"] == Placement.Status.OFFICIAL
    assert detail.json()["advisor"]["advisor"] == advisor.advisor_profile.pk
    old_detail = student_client.get(f"/api/placements/{old_placement.pk}/")
    assert old_detail.status_code == 200
    assert old_detail.json()["status"] == Placement.Status.CANCELLED
    assert old_detail.json()["advisor"] is None
    listing = student_client.get("/api/placements/").json()["results"]
    assert {item["id"] for item in listing} == {
        old_placement.pk,
        new_placement.pk,
    }

    # Old and appeal documents remain downloadable by the student.
    for document in (
        old_records["report_document"],
        Document.objects.get(change_request_id=change_request_id),
    ):
        download = student_client.get(f"/api/documents/{document.pk}/download/")
        assert download.status_code == 200
        assert b"".join(download.streaming_content) == PDF_BYTES

    # Finalized requests cannot be re-decided or withdrawn.
    assert uil_decision(uil_client, change_request_id, "APPROVED").status_code == 400
    assert (
        coordinator_decision(coordinator_client, change_request_id, "APPROVED").status_code
        == 400
    )
    assert withdraw_change_request(student_client, change_request_id).status_code == 400
    assert Placement.objects.count() == 2
    assert Application.objects.count() == 2
