"""Supervisor company/job-title binding update tests (M3 extension to M2 user API)."""

import pytest

from apps.accounts.tests.helpers import login, patch
from apps.audit.models import AuditLog


@pytest.mark.django_db
def test_uil_admin_updates_supervisor_binding_and_audit_records_changes(
    api_client, uil_admin, supervisor, company, second_company
):
    login(api_client, "uil_admin")
    response = patch(
        api_client,
        f"/api/users/{supervisor.pk}/",
        {"company": second_company.pk, "job_title": "  Programme Lead  "},
    )
    assert response.status_code == 200, response.content
    profile = response.json()["profile"]
    assert profile["kind"] == "supervisor"
    assert profile["company_id"] == second_company.pk
    assert profile["company_name"] == second_company.name
    assert profile["job_title"] == "Programme Lead"

    supervisor.supervisor_profile.refresh_from_db()
    assert supervisor.supervisor_profile.company_id == second_company.pk
    assert supervisor.supervisor_profile.job_title == "Programme Lead"

    log = AuditLog.objects.get(action="user.updated", entity_id=supervisor.pk)
    assert log.actor == uil_admin
    assert log.metadata["changes"]["company"] == {
        "from": company.pk,
        "to": second_company.pk,
    }
    assert log.metadata["changes"]["job_title"] == {
        "from": "Engineering Lead",
        "to": "Programme Lead",
    }


@pytest.mark.django_db
def test_supervisor_rebinding_rejects_inactive_company(
    api_client, uil_admin, supervisor, second_company
):
    second_company.is_active = False
    second_company.save(update_fields=["is_active"])
    login(api_client, "uil_admin")

    response = patch(
        api_client, f"/api/users/{supervisor.pk}/", {"company": second_company.pk}
    )
    assert response.status_code == 400
    assert "company" in response.json()
    supervisor.supervisor_profile.refresh_from_db()
    assert supervisor.supervisor_profile.company_id != second_company.pk
    assert not AuditLog.objects.filter(action="user.updated").exists()


@pytest.mark.django_db
def test_binding_fields_are_rejected_for_non_supervisors(
    api_client, uil_admin, student, company
):
    login(api_client, "uil_admin")

    company_attempt = patch(
        api_client, f"/api/users/{student.pk}/", {"company": company.pk}
    )
    assert company_attempt.status_code == 400
    assert "company" in company_attempt.json()

    title_attempt = patch(
        api_client, f"/api/users/{student.pk}/", {"job_title": "Intern"}
    )
    assert title_attempt.status_code == 400
    assert "job_title" in title_attempt.json()


@pytest.mark.django_db
def test_identical_supervisor_binding_is_a_noop(
    api_client, uil_admin, supervisor, company
):
    login(api_client, "uil_admin")
    response = patch(
        api_client,
        f"/api/users/{supervisor.pk}/",
        {"company": company.pk, "job_title": "Engineering Lead"},
    )
    assert response.status_code == 200
    assert not AuditLog.objects.filter(action="user.updated").exists()


@pytest.mark.django_db
def test_coordinators_cannot_rebind_supervisors_or_set_binding_fields(
    api_client, coordinator, supervisor, student, company, second_company
):
    # Supervisors are outside a coordinator's user scope.
    coordinator_client = api_client.__class__()
    login(coordinator_client, "coordinator")
    hidden = patch(
        coordinator_client,
        f"/api/users/{supervisor.pk}/",
        {"company": second_company.pk},
    )
    assert hidden.status_code == 404
    supervisor.supervisor_profile.refresh_from_db()
    assert supervisor.supervisor_profile.company_id == company.pk

    # A coordinator may edit an in-scope student, but binding fields are supervisor-only.
    denied = patch(
        coordinator_client, f"/api/users/{student.pk}/", {"company": company.pk}
    )
    assert denied.status_code == 400
    assert "company" in denied.json()


@pytest.mark.django_db
def test_only_uil_admin_or_coordinator_can_patch_users(
    api_client, advisor, student, supervisor, company
):
    for username, target in (
        ("advisor", student),
        ("student", student),
        ("supervisor", supervisor),
    ):
        client = api_client.__class__()
        login(client, username)
        response = patch(
            client, f"/api/users/{target.pk}/", {"company": company.pk}
        )
        assert response.status_code == 403, username
