"""Department and academic-program master-data API tests (scoping, validation, audit)."""

import pytest

from apps.accounts.tests.helpers import login, patch, post
from apps.audit.models import AuditLog
from apps.departments.models import AcademicProgram, Department


def _results(response):
    assert response.status_code == 200, response.content
    return response.json()["results"]


# ---------------------------------------------------------------------------
# Departments: read scoping
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_department_list_is_scoped_by_role_and_department(
    api_client, uil_admin, coordinator, other_coordinator, department, other_department
):
    for username, expected_code in (
        ("uil_admin", None),
        ("coordinator", "SE"),
        ("other_coordinator", "CS"),
    ):
        client = api_client.__class__()
        assert login(client, username).status_code == 200
        results = _results(client.get("/api/departments/"))
        codes = {row["code"] for row in results}
        if expected_code is None:
            assert codes == {"SE", "CS"}
        else:
            assert codes == {expected_code}


@pytest.mark.django_db
def test_department_list_allows_advisor_in_own_department(
    api_client, advisor, department, other_department
):
    login(api_client, "advisor")
    results = _results(api_client.get("/api/departments/"))
    assert [row["id"] for row in results] == [department.pk]


@pytest.mark.django_db
def test_department_endpoints_forbid_students_and_supervisors(
    api_client, student, supervisor, department
):
    for username in ("student", "supervisor"):
        client = api_client.__class__()
        login(client, username)
        assert client.get("/api/departments/").status_code == 403
        assert client.get(f"/api/departments/{department.pk}/").status_code == 403


@pytest.mark.django_db
def test_department_endpoints_require_authentication(api_client, department):
    assert api_client.get("/api/departments/").status_code == 403
    assert api_client.get(f"/api/departments/{department.pk}/").status_code == 403


@pytest.mark.django_db
def test_coordinator_gets_404_for_other_department_detail(
    api_client, coordinator, department, other_department
):
    login(api_client, "coordinator")
    own = api_client.get(f"/api/departments/{department.pk}/")
    assert own.status_code == 200
    assert own.json()["code"] == "SE"
    assert api_client.get(f"/api/departments/{other_department.pk}/").status_code == 404


@pytest.mark.django_db
def test_department_list_filters_by_active_and_search(
    api_client, uil_admin, department, other_department
):
    other_department.is_active = False
    other_department.save(update_fields=["is_active"])
    login(api_client, "uil_admin")

    inactive = _results(api_client.get("/api/departments/?is_active=false"))
    assert [row["code"] for row in inactive] == ["CS"]

    found = _results(api_client.get("/api/departments/?search=software"))
    assert [row["code"] for row in found] == ["SE"]

    assert api_client.get("/api/departments/?is_active=maybe").status_code == 400


# ---------------------------------------------------------------------------
# Departments: writes
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_uil_admin_creates_department_and_audit_is_recorded(api_client, uil_admin):
    login(api_client, "uil_admin")
    response = post(
        api_client,
        "/api/departments/",
        {"name": "  Electrical Engineering  ", "code": "EE", "description": "Power"},
    )
    assert response.status_code == 201, response.content
    body = response.json()
    assert body["name"] == "Electrical Engineering"
    assert body["code"] == "EE"
    assert body["is_active"] is True

    created = Department.objects.get(code="EE")
    log = AuditLog.objects.get(action="department.created", entity_id=created.pk)
    assert log.actor == uil_admin
    assert log.actor_role == "UIL_ADMIN"
    assert log.entity_type == "departments.Department"
    assert log.metadata == {
        "name": "Electrical Engineering",
        "code": "EE",
        "is_active": True,
    }


@pytest.mark.django_db
def test_department_create_validation_and_case_insensitive_uniqueness(
    api_client, uil_admin, department
):
    login(api_client, "uil_admin")

    blank = post(api_client, "/api/departments/", {"name": "   ", "code": ""})
    assert blank.status_code == 400
    assert "name" in blank.json()
    assert "code" in blank.json()

    duplicate = post(
        api_client,
        "/api/departments/",
        {"name": "software engineering", "code": "se"},
    )
    assert duplicate.status_code == 400
    assert "name" in duplicate.json()
    assert "code" in duplicate.json()
    assert Department.objects.count() == 1


@pytest.mark.django_db
def test_only_uil_admin_can_create_or_patch_departments(
    api_client, coordinator, advisor, student, supervisor, department
):
    for username in ("coordinator", "advisor", "student", "supervisor"):
        client = api_client.__class__()
        login(client, username)
        created = post(client, "/api/departments/", {"name": "New", "code": "NEW"})
        assert created.status_code == 403
        updated = patch(client, f"/api/departments/{department.pk}/", {"name": "Renamed"})
        assert updated.status_code == 403


@pytest.mark.django_db
def test_uil_admin_updates_department_and_deactivation_does_not_cascade(
    api_client, uil_admin, department, program
):
    login(api_client, "uil_admin")

    noop = patch(api_client, f"/api/departments/{department.pk}/", {"name": department.name})
    assert noop.status_code == 200
    assert not AuditLog.objects.filter(action="department.updated").exists()

    response = patch(
        api_client,
        f"/api/departments/{department.pk}/",
        {"name": "Software Engineering Updated", "is_active": False},
    )
    assert response.status_code == 200, response.content
    department.refresh_from_db()
    program.refresh_from_db()
    assert department.name == "Software Engineering Updated"
    assert department.is_active is False
    assert program.is_active is True

    log = AuditLog.objects.get(action="department.updated", entity_id=department.pk)
    assert log.metadata["changes"]["name"]["from"] == "Software Engineering"
    assert log.metadata["changes"]["name"]["to"] == "Software Engineering Updated"
    assert log.metadata["changes"]["is_active"] == {"from": True, "to": False}

    # Reactivation is allowed and audited.
    patch(api_client, f"/api/departments/{department.pk}/", {"is_active": True})
    department.refresh_from_db()
    assert department.is_active is True
    assert AuditLog.objects.filter(action="department.updated").count() == 2


@pytest.mark.django_db
def test_department_patch_rejects_blank_and_duplicate_fields(
    api_client, uil_admin, department, other_department
):
    login(api_client, "uil_admin")
    blank = patch(api_client, f"/api/departments/{department.pk}/", {"code": "  "})
    assert blank.status_code == 400
    assert "code" in blank.json()

    duplicate = patch(
        api_client, f"/api/departments/{department.pk}/", {"name": other_department.name}
    )
    assert duplicate.status_code == 400
    assert "name" in duplicate.json()


@pytest.mark.django_db
def test_department_delete_is_not_exposed(api_client, uil_admin, department):
    login(api_client, "uil_admin")
    response = api_client.delete(f"/api/departments/{department.pk}/")
    assert response.status_code == 405
    assert Department.objects.filter(pk=department.pk).exists()


# ---------------------------------------------------------------------------
# Academic programs
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_program_list_scoping(
    api_client, uil_admin, coordinator, advisor, department, other_department
):
    program = AcademicProgram.objects.create(
        department=department, name="BSc in Software Engineering", code="BSC-SE"
    )
    other_program = AcademicProgram.objects.create(
        department=other_department, name="BSc in Computer Science", code="BSC-CS"
    )

    for username, expected_ids in (
        ("uil_admin", {program.pk, other_program.pk}),
        ("coordinator", {program.pk}),
        ("advisor", {program.pk}),
    ):
        client = api_client.__class__()
        login(client, username)
        results = _results(client.get("/api/programs/"))
        assert {row["id"] for row in results} == expected_ids
        assert all("department_name" in row for row in results)


@pytest.mark.django_db
def test_program_endpoints_reject_students_and_supervisors(
    api_client, student, supervisor, program
):
    for username in ("student", "supervisor"):
        client = api_client.__class__()
        login(client, username)
        assert client.get("/api/programs/").status_code == 403
        assert client.get(f"/api/programs/{program.pk}/").status_code == 403


@pytest.mark.django_db
def test_program_detail_scoping_returns_404_outside_department(
    api_client, coordinator, department, other_department
):
    own = AcademicProgram.objects.create(
        department=department, name="BSc SE", code="BSC-SE"
    )
    other = AcademicProgram.objects.create(
        department=other_department, name="BSc CS", code="BSC-CS"
    )
    login(api_client, "coordinator")
    assert api_client.get(f"/api/programs/{own.pk}/").status_code == 200
    assert api_client.get(f"/api/programs/{other.pk}/").status_code == 404


@pytest.mark.django_db
def test_uil_admin_creates_program_with_audit(api_client, uil_admin, department):
    login(api_client, "uil_admin")
    response = post(
        api_client,
        "/api/programs/",
        {"department": department.pk, "name": "BSc in Software Engineering", "code": "BSC-SE"},
    )
    assert response.status_code == 201, response.content
    body = response.json()
    assert body["department"] == department.pk
    assert body["department_code"] == "SE"
    assert body["is_active"] is True

    program = AcademicProgram.objects.get(code="BSC-SE")
    log = AuditLog.objects.get(action="program.created", entity_id=program.pk)
    assert log.entity_type == "departments.AcademicProgram"
    assert log.metadata["department_id"] == department.pk


@pytest.mark.django_db
def test_program_create_validation_uniqueness_and_inactive_department(
    api_client, uil_admin, department, other_department
):
    login(api_client, "uil_admin")

    missing = post(api_client, "/api/programs/", {"name": "Only Name"})
    assert missing.status_code == 400
    assert "code" in missing.json()
    assert "department" in missing.json()

    blank = post(
        api_client,
        "/api/programs/",
        {"department": department.pk, "name": " ", "code": "X"},
    )
    assert blank.status_code == 400
    assert "name" in blank.json()

    first = post(
        api_client,
        "/api/programs/",
        {"department": department.pk, "name": "BSc SE", "code": "BSC-SE"},
    )
    assert first.status_code == 201

    duplicate_code = post(
        api_client,
        "/api/programs/",
        {"department": other_department.pk, "name": "Other Name", "code": "bsc-se"},
    )
    assert duplicate_code.status_code == 400
    assert "code" in duplicate_code.json()

    duplicate_name = post(
        api_client,
        "/api/programs/",
        {"department": department.pk, "name": "bsc se", "code": "BSC-SE-2"},
    )
    assert duplicate_name.status_code == 400
    assert "name" in duplicate_name.json()

    # Same program name in a different department is allowed.
    other_dept_same_name = post(
        api_client,
        "/api/programs/",
        {"department": other_department.pk, "name": "BSc SE", "code": "BSC-SE-COPY"},
    )
    assert other_dept_same_name.status_code == 201

    department.is_active = False
    department.save(update_fields=["is_active"])
    inactive = post(
        api_client,
        "/api/programs/",
        {"department": department.pk, "name": "MSc SE", "code": "MSC-SE"},
    )
    assert inactive.status_code == 400
    assert "department" in inactive.json()


@pytest.mark.django_db
def test_program_update_immutability_and_reactivation_guard(
    api_client, uil_admin, department, other_department
):
    program = AcademicProgram.objects.create(
        department=department, name="BSc in Software Engineering", code="BSC-SE"
    )
    login(api_client, "uil_admin")

    moved = patch(
        api_client, f"/api/programs/{program.pk}/", {"department": other_department.pk}
    )
    assert moved.status_code == 400
    assert "department" in moved.json()
    program.refresh_from_db()
    assert program.department_id == department.pk

    # Sending the unchanged department is treated as a no-op, not a move.
    same = patch(api_client, f"/api/programs/{program.pk}/", {"department": department.pk})
    assert same.status_code == 200

    renamed = patch(
        api_client,
        f"/api/programs/{program.pk}/",
        {"name": "BSc Software Engineering", "is_active": False},
    )
    assert renamed.status_code == 200
    program.refresh_from_db()
    assert program.name == "BSc Software Engineering"
    assert program.is_active is False

    log = AuditLog.objects.get(action="program.updated", entity_id=program.pk)
    assert log.metadata["changes"]["is_active"] == {"from": True, "to": False}

    department.is_active = False
    department.save(update_fields=["is_active"])
    blocked = patch(api_client, f"/api/programs/{program.pk}/", {"is_active": True})
    assert blocked.status_code == 400
    assert "is_active" in blocked.json()
    program.refresh_from_db()
    assert program.is_active is False

    department.is_active = True
    department.save(update_fields=["is_active"])
    reactivated = patch(api_client, f"/api/programs/{program.pk}/", {"is_active": True})
    assert reactivated.status_code == 200
    program.refresh_from_db()
    assert program.is_active is True


@pytest.mark.django_db
def test_only_uil_admin_can_write_programs(api_client, coordinator, department):
    program = AcademicProgram.objects.create(
        department=department, name="BSc in Software Engineering", code="BSC-SE"
    )
    login(api_client, "coordinator")
    assert (
        post(
            api_client,
            "/api/programs/",
            {"department": department.pk, "name": "Another", "code": "ANOTHER"},
        ).status_code
        == 403
    )
    assert patch(api_client, f"/api/programs/{program.pk}/", {"name": "X"}).status_code == 403


@pytest.mark.django_db
def test_program_list_filters_and_search(
    api_client, uil_admin, department, other_department
):
    first = AcademicProgram.objects.create(
        department=department, name="BSc SE", code="BSC-SE"
    )
    second = AcademicProgram.objects.create(
        department=other_department, name="BSc CS", code="BSC-CS"
    )
    second.is_active = False
    second.save(update_fields=["is_active"])
    login(api_client, "uil_admin")

    by_department = _results(api_client.get(f"/api/programs/?department={department.pk}"))
    assert [row["id"] for row in by_department] == [first.pk]

    active = _results(api_client.get("/api/programs/?is_active=true"))
    assert [row["id"] for row in active] == [first.pk]

    searched = _results(api_client.get("/api/programs/?search=computer"))
    assert [row["id"] for row in searched] == [second.pk]

    assert api_client.get("/api/programs/?department=abc").status_code == 400
    assert api_client.get("/api/programs/?is_active=maybe").status_code == 400
