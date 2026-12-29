"""Shared helpers for company change request tests (A-13, A-45)."""

from django.core.files.uploadedfile import SimpleUploadedFile

from apps.accounts.tests.helpers import fetch_csrf
from apps.applications.tests.helpers import (
    PDF_BYTES,
    logged_in_client,
    make_position,
)
from apps.logbooks.tests.helpers import make_advised_placement
from apps.placements.models import Placement


def official_placement(
    company,
    student,
    coordinator_client,
    advisor_user=None,
    *,
    title="Backend Intern",
):
    created = make_advised_placement(
        company,
        student,
        coordinator_client,
        advisor_user=advisor_user,
        title=title,
    )
    return (
        Placement.objects.select_related(
            "application__student__user",
            "application__student__program__department",
            "application__position__company",
        )
        .prefetch_related("advisor_assignments__advisor__user")
        .get(pk=created["placement_id"])
    )


def target_position(company, title="Target Intern", *, slots=2, **overrides):
    return make_position(company, title=title, slots=slots, **overrides)


def submit_change_request(
    client,
    placement_id,
    position_id,
    *,
    reason="Family relocation closer to home",
    content=PDF_BYTES,
    filename="appeal.pdf",
    content_type="application/pdf",
):
    token = fetch_csrf(client)
    upload = SimpleUploadedFile(filename, content, content_type=content_type)
    return client.post(
        f"/api/placements/{placement_id}/change-requests/",
        {
            "requested_position": str(position_id),
            "reason": reason,
            "file": upload,
        },
        format="multipart",
        HTTP_X_CSRFTOKEN=token,
    )


def coordinator_decision(client, change_request_id, decision, note=None):
    payload = {"decision": decision}
    if note is not None:
        payload["note"] = note
    return client.post(
        f"/api/change-requests/{change_request_id}/coordinator-decision/",
        payload,
        format="json",
    )


def uil_decision(client, change_request_id, decision, note=None):
    payload = {"decision": decision}
    if note is not None:
        payload["note"] = note
    return client.post(
        f"/api/change-requests/{change_request_id}/uil-decision/",
        payload,
        format="json",
    )


def withdraw_change_request(client, change_request_id):
    return client.post(
        f"/api/change-requests/{change_request_id}/withdraw/", {}, format="json"
    )


def submit_and_coordinator_approve(
    student_client,
    coordinator_client,
    placement_id,
    target_id,
    *,
    reason="Better role fit",
    coordinator_note="",
    filename="appeal.pdf",
    content=PDF_BYTES,
    content_type="application/pdf",
):
    response = submit_change_request(
        student_client,
        placement_id,
        target_id,
        reason=reason,
        filename=filename,
        content=content,
        content_type=content_type,
    )
    assert response.status_code == 201, response.content
    change_request_id = response.json()["id"]
    response = coordinator_decision(
        coordinator_client,
        change_request_id,
        "APPROVED",
        note=coordinator_note,
    )
    assert response.status_code == 200, response.content
    return change_request_id


def submit_and_approve_uil(
    student_client,
    coordinator_client,
    uil_client,
    placement_id,
    target_id,
    *,
    reason="Better role fit",
    coordinator_note="Department supports",
    uil_note="Approved after review",
):
    change_request_id = submit_and_coordinator_approve(
        student_client,
        coordinator_client,
        placement_id,
        target_id,
        reason=reason,
        coordinator_note=coordinator_note,
    )
    response = uil_decision(
        uil_client, change_request_id, "APPROVED", note=uil_note
    )
    assert response.status_code == 200, response.content
    return change_request_id, response


def client_for(username):
    return logged_in_client(username)
