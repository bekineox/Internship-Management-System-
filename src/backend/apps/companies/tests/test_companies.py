"""Host-organization master-data API tests (scoping, validation, audit)."""

import pytest

from apps.accounts.tests.helpers import login, patch, post
from apps.audit.models import AuditLog
from apps.companies.models import Company


def _results(response):
    assert response.status_code == 200, response.content
    return response.json()["results"]


def _inactive_company(**overrides):
    data = {
        "name": "Dormant Ventures",
        "industry": "Agriculture",
        "location": "Hawassa",
        "contact_person": "Dawit Alemu",
        "contact_email": "info@dormant.example",
        "contact_phone": "+251933000000",
        "organization_type": Company.OrganizationType.PRIVATE,
        "is_active": False,
    }
    data.update(overrides)
    return Company.objects.create(**data)


@pytest.mark.django_db
def test_company_list_scoping_by_role(
    api_client,
    coordinator,
    advisor,
    student,
    supervisor,
    company,
    second_company,
):
    inactive = _inactive_company()

    for username, expected_names in (
        ("coordinator", {company.name, second_company.name, inactive.name}),
        ("advisor", {company.name, second_company.name, inactive.name}),
        ("student", {company.name, second_company.name}),
        ("supervisor", {company.name}),
    ):
        client = api_client.__class__()
        assert login(client, username).status_code == 200
        results = _results(client.get("/api/companies/"))
        assert {row["name"] for row in results} == expected_names


@pytest.mark.django_db
def test_company_list_requires_authentication(api_client, company):
    assert api_client.get("/api/companies/").status_code == 403
    assert api_client.get(f"/api/companies/{company.pk}/").status_code == 403


@pytest.mark.django_db
def test_company_detail_scoping_student_and_supervisor(
    api_client, student, supervisor, company, second_company
):
    inactive = _inactive_company()

    student_client = api_client.__class__()
    login(student_client, "student")
    assert student_client.get(f"/api/companies/{company.pk}/").status_code == 200
    assert student_client.get(f"/api/companies/{inactive.pk}/").status_code == 404

    supervisor_client = api_client.__class__()
    login(supervisor_client, "supervisor")
    own = supervisor_client.get(f"/api/companies/{company.pk}/")
    assert own.status_code == 200
    assert own.json()["id"] == company.pk
    assert supervisor_client.get(f"/api/companies/{second_company.pk}/").status_code == 404
    assert supervisor_client.get(f"/api/companies/{inactive.pk}/").status_code == 404


@pytest.mark.django_db
def test_company_list_filters_and_search(
    api_client, uil_admin, company, second_company
):
    _inactive_company()
    login(api_client, "uil_admin")

    active = _results(api_client.get("/api/companies/?is_active=true"))
    assert {row["id"] for row in active} == {company.pk, second_company.pk}

    by_type = _results(api_client.get("/api/companies/?organization_type=NGO"))
    assert [row["id"] for row in by_type] == [second_company.pk]

    by_industry = _results(api_client.get("/api/companies/?industry=information"))
    assert [row["id"] for row in by_industry] == [company.pk]

    by_location = _results(api_client.get("/api/companies/?location=Arba"))
    assert {row["id"] for row in by_location} == {company.pk, second_company.pk}

    by_search = _results(api_client.get("/api/companies/?search=Gamo"))
    assert [row["id"] for row in by_search] == [second_company.pk]

    assert api_client.get("/api/companies/?organization_type=ALIEN").status_code == 400
    assert api_client.get("/api/companies/?is_active=maybe").status_code == 400


@pytest.mark.django_db
def test_uil_admin_creates_company_with_default_type_and_audit(api_client, uil_admin):
    login(api_client, "uil_admin")
    response = post(
        api_client,
        "/api/companies/",
        {
            "name": "  Arba Minch Solar Co  ",
            "industry": "Renewable Energy",
            "location": "Arba Minch",
            "contact_person": "Hana Girma",
            "contact_email": "hr@amsolar.example",
            "contact_phone": "+251944000000",
        },
    )
    assert response.status_code == 201, response.content
    body = response.json()
    assert body["name"] == "Arba Minch Solar Co"
    assert body["organization_type"] == "OTHER"
    assert body["is_active"] is True

    created = Company.objects.get(name="Arba Minch Solar Co")
    log = AuditLog.objects.get(action="company.created", entity_id=created.pk)
    assert log.actor == uil_admin
    assert log.entity_type == "companies.Company"
    assert log.metadata == {
        "name": "Arba Minch Solar Co",
        "organization_type": "OTHER",
        "is_active": True,
    }


@pytest.mark.django_db
def test_company_create_validation_and_case_insensitive_name(
    api_client, uil_admin, company
):
    login(api_client, "uil_admin")

    missing = post(api_client, "/api/companies/", {"name": "Only A Name"})
    assert missing.status_code == 400
    for field in (
        "industry",
        "location",
        "contact_person",
        "contact_email",
        "contact_phone",
    ):
        assert field in missing.json()

    bad_email = post(
        api_client,
        "/api/companies/",
        {
            "name": "Bad Email Co",
            "industry": "IT",
            "location": "Arba Minch",
            "contact_person": "Person",
            "contact_email": "not-an-email",
            "contact_phone": "+251900000000",
        },
    )
    assert bad_email.status_code == 400
    assert "contact_email" in bad_email.json()

    bad_type = post(
        api_client,
        "/api/companies/",
        {
            "name": "Bad Type Co",
            "industry": "IT",
            "location": "Arba Minch",
            "contact_person": "Person",
            "contact_email": "person@example.com",
            "contact_phone": "+251900000000",
            "organization_type": "ALIEN",
        },
    )
    assert bad_type.status_code == 400
    assert "organization_type" in bad_type.json()

    duplicate = post(
        api_client,
        "/api/companies/",
        {
            "name": company.name.upper(),
            "industry": "IT",
            "location": "Arba Minch",
            "contact_person": "Person",
            "contact_email": "person@example.com",
            "contact_phone": "+251900000000",
        },
    )
    assert duplicate.status_code == 400
    assert "name" in duplicate.json()
    assert Company.objects.filter(name__iexact=company.name).count() == 1


@pytest.mark.django_db
def test_only_uil_admin_can_create_or_patch_companies(
    api_client, coordinator, advisor, student, supervisor, company
):
    for username in ("coordinator", "advisor", "student", "supervisor"):
        client = api_client.__class__()
        login(client, username)
        payload = {
            "name": f"Blocked {username}",
            "industry": "IT",
            "location": "Arba Minch",
            "contact_person": "Person",
            "contact_email": f"{username}@example.com",
            "contact_phone": "+251900000000",
        }
        assert post(client, "/api/companies/", payload).status_code == 403
        blocked_patch = patch(client, f"/api/companies/{company.pk}/", {"name": "Hijacked"})
        assert blocked_patch.status_code == 403


@pytest.mark.django_db
def test_uil_admin_updates_company_deactivation_keeps_positions(
    api_client, uil_admin, company
):
    from apps.opportunities.models import Position

    position = Position.objects.create(
        company=company,
        title="Backend Intern",
        description="Build APIs",
        requirements="Python",
        duration_weeks=12,
        year=2019,
        semester=1,
        created_by=uil_admin,
    )
    login(api_client, "uil_admin")

    noop = patch(api_client, f"/api/companies/{company.pk}/", {"location": company.location})
    assert noop.status_code == 200
    assert not AuditLog.objects.filter(action="company.updated").exists()

    response = patch(
        api_client,
        f"/api/companies/{company.pk}/",
        {"location": "Hawassa", "is_active": False},
    )
    assert response.status_code == 200, response.content
    company.refresh_from_db()
    position.refresh_from_db()
    assert company.location == "Hawassa"
    assert company.is_active is False
    # A-22: deactivating a company never cascades to its positions.
    assert position.status == Position.Status.ACTIVE

    log = AuditLog.objects.get(action="company.updated", entity_id=company.pk)
    assert log.metadata["changes"]["location"] == {"from": "Arba Minch", "to": "Hawassa"}
    assert log.metadata["changes"]["is_active"] == {"from": True, "to": False}


@pytest.mark.django_db
def test_company_patch_validation_and_duplicate_name(
    api_client, uil_admin, company, second_company
):
    login(api_client, "uil_admin")

    blank = patch(api_client, f"/api/companies/{company.pk}/", {"industry": "  "})
    assert blank.status_code == 400
    assert "industry" in blank.json()

    duplicate = patch(
        api_client,
        f"/api/companies/{company.pk}/",
        {"name": second_company.name.lower()},
    )
    assert duplicate.status_code == 400
    assert "name" in duplicate.json()

    bad_type = patch(
        api_client, f"/api/companies/{company.pk}/", {"organization_type": "ALIEN"}
    )
    assert bad_type.status_code == 400
    assert "organization_type" in bad_type.json()


@pytest.mark.django_db
def test_company_delete_is_not_exposed(api_client, uil_admin, company):
    login(api_client, "uil_admin")
    assert api_client.delete(f"/api/companies/{company.pk}/").status_code == 405
    assert Company.objects.filter(pk=company.pk).exists()
