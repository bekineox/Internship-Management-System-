"""Internship position API and model tests (FR-05/FR-06, scoping, lifecycle, audit)."""

import pytest
from django.db import IntegrityError, transaction

from apps.accounts.tests.helpers import login, patch, post
from apps.audit.models import AuditLog
from apps.companies.models import Company
from apps.opportunities.models import Position


def _results(response):
    assert response.status_code == 200, response.content
    return response.json()["results"]


def _make_position(company, **overrides):
    data = {
        "company": company,
        "title": "Backend Intern",
        "description": "Build and maintain Django APIs.",
        "requirements": "Python, SQL, Git",
        "duration_weeks": 12,
        "year": 2019,
        "semester": 1,
        "slots": 2,
    }
    data.update(overrides)
    return Position.objects.create(**data)


def _payload(company_obj, **overrides):
    data = {
        "company": company_obj.pk,
        "title": "Data Analyst Intern",
        "description": "Analyse programme data.",
        "requirements": "Statistics, Excel",
        "duration_weeks": 10,
        "year": 2019,
        "semester": 2,
        "slots": 3,
        "application_deadline": "2026-09-30",
    }
    data.update(overrides)
    return data


# ---------------------------------------------------------------------------
# Model constraints
# ---------------------------------------------------------------------------


@pytest.mark.django_db
@pytest.mark.parametrize(
    "overrides",
    [
        {"slots": 0},
        {"duration_weeks": 0},
        {"year": 0},
        {"semester": 3},
        {"status": "PAUSED"},
    ],
)
def test_position_check_constraints_are_enforced_by_database(company, overrides):
    with pytest.raises(IntegrityError), transaction.atomic():
        _make_position(company, **overrides)


# ---------------------------------------------------------------------------
# Read scoping (FR-05)
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_student_sees_only_active_positions_of_active_companies(
    api_client, student, company, second_company
):
    dormant = Company.objects.create(
        name="Dormant Ventures",
        industry="Agriculture",
        location="Hawassa",
        contact_person="Dawit Alemu",
        contact_email="info@dormant.example",
        contact_phone="+251933000000",
        organization_type=Company.OrganizationType.PRIVATE,
        is_active=False,
    )
    active = _make_position(company, title="Visible Backend Intern")
    ngo_active = _make_position(second_company, title="Visible NGO Intern")
    retired = _make_position(company, title="Hidden Retired Intern", status="RETIRED")
    hidden_company = _make_position(dormant, title="Hidden Inactive Company Intern")

    login(api_client, "student")
    results = _results(api_client.get("/api/positions/"))
    assert {row["id"] for row in results} == {active.pk, ngo_active.pk}
    assert {row["title"] for row in results} == {
        "Visible Backend Intern",
        "Visible NGO Intern",
    }

    # A student cannot override visibility with query parameters.
    forced = _results(api_client.get("/api/positions/?status=RETIRED"))
    assert {row["id"] for row in forced} == {active.pk, ngo_active.pk}
    searched = _results(api_client.get("/api/positions/?search=Hidden"))
    assert searched == []

    assert api_client.get(f"/api/positions/{active.pk}/").status_code == 200
    assert api_client.get(f"/api/positions/{retired.pk}/").status_code == 404
    assert api_client.get(f"/api/positions/{hidden_company.pk}/").status_code == 404


@pytest.mark.django_db
def test_staff_and_supervisor_position_scoping(
    api_client,
    coordinator,
    advisor,
    supervisor,
    company,
    second_company,
):
    company_position = _make_position(company, title="Company Intern")
    retired = _make_position(company, title="Retired Intern", status="RETIRED")
    other_position = _make_position(second_company, title="Other Company Intern")

    for username in ("coordinator", "advisor"):
        client = api_client.__class__()
        login(client, username)
        results = _results(client.get("/api/positions/"))
        assert {row["id"] for row in results} == {
            company_position.pk,
            retired.pk,
            other_position.pk,
        }
        assert client.get(f"/api/positions/{other_position.pk}/").status_code == 200

    supervisor_client = api_client.__class__()
    login(supervisor_client, "supervisor")
    results = _results(supervisor_client.get("/api/positions/"))
    assert {row["id"] for row in results} == {company_position.pk, retired.pk}
    assert supervisor_client.get(f"/api/positions/{company_position.pk}/").status_code == 200
    assert supervisor_client.get(f"/api/positions/{other_position.pk}/").status_code == 404


@pytest.mark.django_db
def test_position_endpoints_require_authentication(api_client, company):
    position = _make_position(company)
    assert api_client.get("/api/positions/").status_code == 403
    assert api_client.get(f"/api/positions/{position.pk}/").status_code == 403
    assert api_client.post(f"/api/positions/{position.pk}/retire/").status_code == 403


# ---------------------------------------------------------------------------
# Create
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_uil_admin_creates_position_with_derived_slots_and_audit(
    api_client, uil_admin, company
):
    login(api_client, "uil_admin")
    response = post(api_client, "/api/positions/", _payload(company))
    assert response.status_code == 201, response.content
    body = response.json()
    assert body["title"] == "Data Analyst Intern"
    assert body["company"]["id"] == company.pk
    assert body["company"]["name"] == company.name
    assert body["company"]["industry"] == company.industry
    assert body["status"] == "ACTIVE"
    assert body["slots"] == 3
    assert body["reserved_slots"] == 0
    assert body["available_slots"] == 3
    assert body["application_deadline"] == "2026-09-30"
    assert body["created_by"] == uil_admin.pk
    assert body["created_by_name"] == uil_admin.full_name

    position = Position.objects.get(pk=body["id"])
    log = AuditLog.objects.get(action="position.created", entity_id=position.pk)
    assert log.actor == uil_admin
    assert log.entity_type == "opportunities.Position"
    assert log.metadata["company_id"] == company.pk
    assert log.metadata["slots"] == 3
    assert log.metadata["status"] == "ACTIVE"
    assert log.metadata["application_deadline"] == "2026-09-30"


@pytest.mark.django_db
def test_position_create_defaults_slots_and_nullable_deadline(
    api_client, uil_admin, company
):
    login(api_client, "uil_admin")
    payload = _payload(company)
    del payload["slots"]
    del payload["application_deadline"]
    response = post(api_client, "/api/positions/", payload)
    assert response.status_code == 201, response.content
    body = response.json()
    assert body["slots"] == 1
    assert body["available_slots"] == 1
    assert body["application_deadline"] is None


@pytest.mark.django_db
def test_only_uil_admin_can_create_positions(
    api_client, coordinator, advisor, student, supervisor, company
):
    for username in ("coordinator", "advisor", "student", "supervisor"):
        client = api_client.__class__()
        login(client, username)
        response = post(client, "/api/positions/", _payload(company))
        assert response.status_code == 403, username
    assert Position.objects.count() == 0


@pytest.mark.django_db
def test_position_create_validation(api_client, uil_admin, company):
    login(api_client, "uil_admin")

    empty = post(api_client, "/api/positions/", {})
    assert empty.status_code == 400
    for field in (
        "company",
        "title",
        "description",
        "requirements",
        "duration_weeks",
        "year",
        "semester",
    ):
        assert field in empty.json()

    blank = post(
        api_client,
        "/api/positions/",
        _payload(company, title="   ", description="  ", requirements=""),
    )
    assert blank.status_code == 400
    assert {"title", "description", "requirements"} <= set(blank.json())

    invalid_numbers = post(
        api_client,
        "/api/positions/",
        _payload(company, slots=0, duration_weeks=0, year=0, semester=3),
    )
    assert invalid_numbers.status_code == 400
    assert {"slots", "duration_weeks", "year", "semester"} <= set(invalid_numbers.json())

    bad_deadline = post(
        api_client, "/api/positions/", _payload(company, application_deadline="soon")
    )
    assert bad_deadline.status_code == 400
    assert "application_deadline" in bad_deadline.json()

    missing_company = post(api_client, "/api/positions/", _payload(company, company=99999))
    assert missing_company.status_code == 400
    assert "company" in missing_company.json()

    company.is_active = False
    company.save(update_fields=["is_active"])
    inactive = post(api_client, "/api/positions/", _payload(company))
    assert inactive.status_code == 400
    assert "company" in inactive.json()
    assert Position.objects.count() == 0


# ---------------------------------------------------------------------------
# Update
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_uil_admin_updates_position_and_immutable_fields_are_ignored(
    api_client, uil_admin, company, second_company
):
    position = _make_position(company, slots=2, application_deadline=None)
    login(api_client, "uil_admin")

    response = patch(
        api_client,
        f"/api/positions/{position.pk}/",
        {
            "title": "Senior Backend Intern",
            "slots": 4,
            "semester": 2,
            "application_deadline": "2026-10-15",
            # Immutable/derived fields sent by a client must be ignored.
            "company": second_company.pk,
            "status": "RETIRED",
            "reserved_slots": 99,
        },
    )
    assert response.status_code == 200, response.content
    body = response.json()
    assert body["title"] == "Senior Backend Intern"
    assert body["slots"] == 4
    assert body["available_slots"] == 4
    assert body["semester"] == 2
    assert body["application_deadline"] == "2026-10-15"
    assert body["company"]["id"] == company.pk
    assert body["status"] == "ACTIVE"

    position.refresh_from_db()
    assert position.company_id == company.pk
    assert position.status == Position.Status.ACTIVE
    log = AuditLog.objects.get(action="position.updated", entity_id=position.pk)
    changes = log.metadata["changes"]
    assert changes["title"] == {"from": "Backend Intern", "to": "Senior Backend Intern"}
    assert changes["slots"] == {"from": 2, "to": 4}
    assert changes["semester"] == {"from": 1, "to": 2}
    assert changes["application_deadline"] == {"from": None, "to": "2026-10-15"}

    cleared = patch(
        api_client, f"/api/positions/{position.pk}/", {"application_deadline": None}
    )
    assert cleared.status_code == 200
    assert cleared.json()["application_deadline"] is None
    latest_log = AuditLog.objects.filter(action="position.updated", entity_id=position.pk).first()
    assert latest_log.metadata["changes"]["application_deadline"] == {
        "from": "2026-10-15",
        "to": None,
    }


@pytest.mark.django_db
def test_position_update_noop_validation_and_permissions(
    api_client, uil_admin, coordinator, company
):
    position = _make_position(company, title="Backend Intern")
    login(api_client, "uil_admin")

    noop = patch(api_client, f"/api/positions/{position.pk}/", {"title": "Backend Intern"})
    assert noop.status_code == 200
    assert not AuditLog.objects.filter(action="position.updated").exists()

    blank = patch(api_client, f"/api/positions/{position.pk}/", {"title": "  "})
    assert blank.status_code == 400
    assert "title" in blank.json()

    bad_slots = patch(api_client, f"/api/positions/{position.pk}/", {"slots": 0})
    assert bad_slots.status_code == 400
    assert "slots" in bad_slots.json()

    bad_semester = patch(api_client, f"/api/positions/{position.pk}/", {"semester": 5})
    assert bad_semester.status_code == 400
    assert "semester" in bad_semester.json()

    assert patch(api_client, "/api/positions/99999/", {"title": "Nope"}).status_code == 404

    coordinator_client = api_client.__class__()
    login(coordinator_client, "coordinator")
    denied = patch(
        coordinator_client, f"/api/positions/{position.pk}/", {"title": "Coordinator Edit"}
    )
    assert denied.status_code == 403
    position.refresh_from_db()
    assert position.title == "Backend Intern"


@pytest.mark.django_db
def test_slot_updates_and_activation_respect_reserved_slots(
    api_client, uil_admin, company, monkeypatch
):
    """M3 has no Application model yet, so reserved-slot guards are unit-tested."""
    monkeypatch.setattr("apps.opportunities.services.reserved_slots_for", lambda _pos: 3)
    position = _make_position(company, slots=3)
    retired = _make_position(company, slots=2, status=Position.Status.RETIRED, title="Old")
    login(api_client, "uil_admin")

    lowered = patch(api_client, f"/api/positions/{position.pk}/", {"slots": 2})
    assert lowered.status_code == 400
    assert "slots" in lowered.json()
    position.refresh_from_db()
    assert position.slots == 3

    equal = patch(api_client, f"/api/positions/{position.pk}/", {"slots": 3, "title": "Ok"})
    assert equal.status_code == 200

    blocked = post(api_client, f"/api/positions/{retired.pk}/activate/")
    assert blocked.status_code == 400
    assert "slots" in blocked.json()
    retired.refresh_from_db()
    assert retired.status == Position.Status.RETIRED


@pytest.mark.django_db
def test_position_response_exposes_reserved_and_available_slots(
    api_client, student, company, monkeypatch
):
    monkeypatch.setattr("apps.opportunities.serializers.reserved_slots_for", lambda _pos: 2)
    position = _make_position(company, slots=5)
    login(api_client, "student")
    body = api_client.get(f"/api/positions/{position.pk}/").json()
    assert body["slots"] == 5
    assert body["reserved_slots"] == 2
    assert body["available_slots"] == 3


# ---------------------------------------------------------------------------
# Lifecycle actions
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_retire_and_activate_lifecycle_with_audit(api_client, uil_admin, company):
    position = _make_position(company)
    login(api_client, "uil_admin")

    retired = post(api_client, f"/api/positions/{position.pk}/retire/")
    assert retired.status_code == 200, retired.content
    assert retired.json()["status"] == "RETIRED"
    log = AuditLog.objects.get(action="position.retired", entity_id=position.pk)
    assert log.metadata == {"from": "ACTIVE", "to": "RETIRED"}

    again = post(api_client, f"/api/positions/{position.pk}/retire/")
    assert again.status_code == 400
    assert "status" in again.json()

    activated = post(api_client, f"/api/positions/{position.pk}/activate/")
    assert activated.status_code == 200, activated.content
    assert activated.json()["status"] == "ACTIVE"
    log = AuditLog.objects.get(action="position.activated", entity_id=position.pk)
    assert log.metadata == {"from": "RETIRED", "to": "ACTIVE"}

    again_active = post(api_client, f"/api/positions/{position.pk}/activate/")
    assert again_active.status_code == 400
    assert "status" in again_active.json()

    assert post(api_client, "/api/positions/99999/retire/").status_code == 404
    assert post(api_client, "/api/positions/99999/activate/").status_code == 404


@pytest.mark.django_db
def test_activation_rejects_inactive_company(api_client, uil_admin, company):
    position = _make_position(company, status=Position.Status.RETIRED)
    company.is_active = False
    company.save(update_fields=["is_active"])
    login(api_client, "uil_admin")

    response = post(api_client, f"/api/positions/{position.pk}/activate/")
    assert response.status_code == 400
    assert "company" in response.json()
    position.refresh_from_db()
    assert position.status == Position.Status.RETIRED


@pytest.mark.django_db
def test_only_uil_admin_can_retire_or_activate(
    api_client, coordinator, advisor, student, supervisor, company
):
    active = _make_position(company, title="Active Intern")
    retired = _make_position(company, title="Retired Intern", status="RETIRED")
    for username in ("coordinator", "advisor", "student", "supervisor"):
        client = api_client.__class__()
        login(client, username)
        assert post(client, f"/api/positions/{active.pk}/retire/").status_code == 403
        assert post(client, f"/api/positions/{retired.pk}/activate/").status_code == 403
    active.refresh_from_db()
    retired.refresh_from_db()
    assert active.status == Position.Status.ACTIVE
    assert retired.status == Position.Status.RETIRED


# ---------------------------------------------------------------------------
# Search and filters (FR-06)
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_position_search_and_filters(api_client, uil_admin, company, second_company):
    backend = _make_position(
        company,
        title="Backend Intern",
        description="Build Django REST APIs.",
        requirements="Python and SQL",
        year=2019,
        semester=1,
    )
    field = _make_position(
        second_company,
        title="Field Data Assistant",
        description="Support household surveys.",
        requirements="Statistics and Excel",
        year=2020,
        semester=2,
        slots=1,
    )
    frontend = _make_position(
        company,
        title="Frontend Intern",
        description="React dashboards.",
        requirements="JavaScript",
        year=2019,
        semester=2,
        status=Position.Status.RETIRED,
    )
    login(api_client, "uil_admin")

    def ids(query):
        return {row["id"] for row in _results(api_client.get(f"/api/positions/{query}"))}

    assert ids("?search=backend") == {backend.pk}
    assert ids("?search=django") == {backend.pk}
    assert ids("?search=statistics") == {field.pk}
    assert ids("?search=Gamo") == {field.pk}
    assert ids("?search=Community") == {field.pk}
    assert ids("?search=arba") == {backend.pk, field.pk, frontend.pk}
    assert ids(f"?company={second_company.pk}") == {field.pk}
    assert ids("?industry=information") == {backend.pk, frontend.pk}
    assert ids("?location=Arba") == {backend.pk, field.pk, frontend.pk}
    assert ids("?year=2019") == {backend.pk, frontend.pk}
    assert ids("?semester=2") == {field.pk, frontend.pk}
    assert ids("?status=RETIRED") == {frontend.pk}
    assert ids("?status=ACTIVE") == {backend.pk, field.pk}
    assert ids("?year=2019&semester=1") == {backend.pk}
    assert ids("?year=1999") == set()

    for invalid in (
        "?year=abc",
        "?semester=3",
        "?semester=abc",
        "?status=PAUSED",
        "?company=abc",
    ):
        assert api_client.get(f"/api/positions/{invalid}").status_code == 400, invalid

    page = api_client.get("/api/positions/").json()
    assert page["count"] == 3
    assert len(page["results"]) == 3
