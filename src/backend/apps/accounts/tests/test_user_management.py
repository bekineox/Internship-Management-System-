"""User-management API tests: role scoping, validation, deactivation, password resets."""

import pytest
from rest_framework.test import APIClient

from apps.accounts.models import Advisor, Coordinator, Student, Supervisor, User
from apps.audit.models import AuditLog

from .helpers import TEST_PASSWORD, login, patch, post


def _create(client, **payload):
    return post(client, "/api/users/", payload)


@pytest.mark.django_db
def test_uil_admin_creates_every_role_with_one_time_password(
    api_client, uil_admin, department, program, company
):
    login(api_client, "uil_admin")

    student_response = _create(
        api_client,
        username="new_student",
        email="new_student@amu.edu.et",
        full_name="New Student",
        role="STUDENT",
        student_number="AMU/9001/13",
        program=program.pk,
        academic_year="2019 E.C.",
    )
    assert student_response.status_code == 201
    student_body = student_response.json()
    assert student_body["user"]["role"] == "STUDENT"
    assert student_body["user"]["is_active"] is True
    assert student_body["user"]["must_change_password"] is True
    assert student_body["user"]["profile"]["student_number"] == "AMU/9001/13"
    assert student_body["user"]["profile"]["department_code"] == "SE"
    temporary_password = student_body["temporary_password"]
    assert len(temporary_password) == 14
    assert "no-store" in student_response["Cache-Control"]

    account = User.objects.get(username="new_student")
    assert account.check_password(temporary_password)
    assert temporary_password not in account.password

    fresh = APIClient()
    signed_in = login(fresh, "new_student", temporary_password)
    assert signed_in.status_code == 200
    assert signed_in.json()["must_change_password"] is True

    advisor_response = _create(
        api_client,
        username="new_advisor",
        email="new_advisor@amu.edu.et",
        full_name="New Advisor",
        role="ADVISOR",
        department=department.pk,
    )
    assert advisor_response.status_code == 201
    assert advisor_response.json()["user"]["profile"]["kind"] == "advisor"
    assert advisor_response.json()["user"]["profile"]["department_id"] == department.pk

    coordinator_response = _create(
        api_client,
        username="new_coordinator",
        email="new_coordinator@amu.edu.et",
        full_name="New Coordinator",
        role="COORDINATOR",
        department=department.pk,
    )
    assert coordinator_response.status_code == 201
    assert Coordinator.objects.filter(user__username="new_coordinator").exists()

    supervisor_response = _create(
        api_client,
        username="new_supervisor",
        email="new_supervisor@amu.edu.et",
        full_name="New Supervisor",
        role="SUPERVISOR",
        company=company.pk,
        job_title="Team Lead",
    )
    assert supervisor_response.status_code == 201
    supervisor_profile = supervisor_response.json()["user"]["profile"]
    assert supervisor_profile["kind"] == "supervisor"
    assert supervisor_profile["company_name"] == "Ethio Tech Solutions"
    assert supervisor_profile["job_title"] == "Team Lead"
    assert Supervisor.objects.filter(user__username="new_supervisor").exists()
    assert Student.objects.filter(user__username="new_student").exists()

    created_logs = AuditLog.objects.filter(action="user.created")
    assert created_logs.count() == 4
    assert set(created_logs.values_list("actor_role", flat=True)) == {"UIL_ADMIN"}
    assert set(created_logs.values_list("actor_id", flat=True)) == {uil_admin.pk}


@pytest.mark.django_db
def test_coordinator_creates_student_and_advisor_in_own_department(
    api_client, coordinator, department, program
):
    login(api_client, "coordinator")

    student_response = _create(
        api_client,
        username="dept_student",
        email="dept_student@amu.edu.et",
        full_name="Dept Student",
        role="STUDENT",
        student_number="AMU/7001/13",
        program=program.pk,
        academic_year="2019 E.C.",
    )
    assert student_response.status_code == 201

    advisor_response = _create(
        api_client,
        username="dept_advisor",
        email="dept_advisor@amu.edu.et",
        full_name="Dept Advisor",
        role="ADVISOR",
        department=department.pk,
    )
    assert advisor_response.status_code == 201
    assert Advisor.objects.get(user__username="dept_advisor").department_id == department.pk

    logs = AuditLog.objects.filter(action="user.created")
    assert logs.count() == 2
    assert set(logs.values_list("actor_role", flat=True)) == {"COORDINATOR"}
    assert set(logs.values_list("actor_id", flat=True)) == {coordinator.pk}


@pytest.mark.django_db
@pytest.mark.parametrize("role", ["COORDINATOR", "UIL_ADMIN", "SUPERVISOR"])
def test_coordinator_cannot_create_other_roles(
    api_client, coordinator, department, company, role
):
    login(api_client, "coordinator")
    username = f"blocked_{role.lower()}"

    response = _create(
        api_client,
        username=username,
        email=f"{username}@amu.edu.et",
        full_name="Blocked Account",
        role=role,
        department=department.pk,
        company=company.pk,
    )

    assert response.status_code == 403
    assert not User.objects.filter(username=username).exists()
    assert AuditLog.objects.filter(action="user.created").count() == 0


@pytest.mark.django_db
def test_coordinator_cannot_create_accounts_outside_department(
    api_client, coordinator, other_department, other_program
):
    login(api_client, "coordinator")

    student_response = _create(
        api_client,
        username="other_dept_student",
        email="other_dept_student@amu.edu.et",
        full_name="Other Student",
        role="STUDENT",
        student_number="AMU/8001/13",
        program=other_program.pk,
        academic_year="2019 E.C.",
    )
    assert student_response.status_code == 403

    advisor_response = _create(
        api_client,
        username="other_dept_advisor",
        email="other_dept_advisor@amu.edu.et",
        full_name="Other Advisor",
        role="ADVISOR",
        department=other_department.pk,
    )
    assert advisor_response.status_code == 403

    assert not User.objects.filter(
        username__in=["other_dept_student", "other_dept_advisor"]
    ).exists()


@pytest.mark.django_db
@pytest.mark.parametrize("username", ["student", "advisor", "supervisor"])
def test_non_managers_cannot_access_user_management(api_client, request, username, program):
    request.getfixturevalue(username)
    login(api_client, username)

    assert api_client.get("/api/users/").status_code == 403
    assert api_client.get("/api/auth/me/").status_code == 200
    response = _create(
        api_client,
        username="unauthorized",
        email="unauthorized@amu.edu.et",
        full_name="Unauthorized",
        role="STUDENT",
        student_number="AMU/0001/13",
        program=program.pk,
        academic_year="2019 E.C.",
    )
    assert response.status_code == 403
    assert not User.objects.filter(username="unauthorized").exists()


@pytest.mark.django_db
def test_user_listing_is_scoped_by_role_and_department(
    api_client,
    uil_admin,
    coordinator,
    other_coordinator,
    student,
    other_student,
    advisor,
    other_advisor,
    supervisor,
):
    login(api_client, "coordinator")
    scoped = api_client.get("/api/users/")
    assert scoped.status_code == 200
    assert {row["username"] for row in scoped.json()["results"]} == {"student", "advisor"}

    admin_client = APIClient()
    login(admin_client, "uil_admin")
    everything = admin_client.get("/api/users/")
    assert everything.status_code == 200
    body = everything.json()
    assert body["count"] == 8
    assert {row["username"] for row in body["results"]} == {
        "uil_admin",
        "coordinator",
        "other_coordinator",
        "student",
        "other_student",
        "advisor",
        "other_advisor",
        "supervisor",
    }


@pytest.mark.django_db
def test_user_list_filters_and_validation(api_client, uil_admin, student, advisor, coordinator):
    login(api_client, "uil_admin")

    by_role = api_client.get("/api/users/?role=STUDENT")
    assert by_role.status_code == 200
    assert {row["username"] for row in by_role.json()["results"]} == {"student"}

    active = api_client.get("/api/users/?is_active=false")
    assert active.status_code == 200
    assert active.json()["results"] == []

    searched = api_client.get("/api/users/?search=Student+One")
    assert searched.status_code == 200
    assert {row["username"] for row in searched.json()["results"]} == {"student"}

    assert api_client.get("/api/users/?role=NOT_A_ROLE").status_code == 400
    assert api_client.get("/api/users/?is_active=maybe").status_code == 400


@pytest.mark.django_db
def test_coordinator_cannot_view_or_edit_out_of_scope_accounts(
    api_client, coordinator, other_coordinator, other_student, other_advisor
):
    login(api_client, "coordinator")

    assert api_client.get(f"/api/users/{other_student.pk}/").status_code == 404
    assert api_client.get(f"/api/users/{other_advisor.pk}/").status_code == 404
    assert api_client.get(f"/api/users/{other_coordinator.pk}/").status_code == 404

    tampered = patch(api_client, f"/api/users/{other_advisor.pk}/", {"full_name": "Hacked"})
    assert tampered.status_code == 404
    other_advisor.refresh_from_db()
    assert other_advisor.full_name == "Other Advisor"


@pytest.mark.django_db
def test_coordinator_updates_and_deactivates_student_in_department(
    api_client, coordinator, student
):
    student_client = APIClient()
    login(student_client, "student")
    assert student_client.get("/api/auth/me/").status_code == 200

    login(api_client, "coordinator")
    updated = patch(
        api_client,
        f"/api/users/{student.pk}/",
        {
            "full_name": "Student Renamed",
            "email": "renamed@amu.edu.et",
            "role": "UIL_ADMIN",
            "username": "hijacked",
        },
    )
    assert updated.status_code == 200
    body = updated.json()
    assert body["full_name"] == "Student Renamed"
    assert body["email"] == "renamed@amu.edu.et"
    # Role and username are immutable.
    assert body["role"] == "STUDENT"
    assert body["username"] == "student"
    audit_update = AuditLog.objects.get(action="user.updated")
    assert audit_update.metadata["changes"] == {
        "full_name": {"from": "Student One", "to": "Student Renamed"},
        "email": {"from": "student@amu.edu.et", "to": "renamed@amu.edu.et"},
    }

    deactivated = patch(api_client, f"/api/users/{student.pk}/", {"is_active": False})
    assert deactivated.status_code == 200
    assert deactivated.json()["is_active"] is False
    assert AuditLog.objects.filter(
        action="user.deactivated", entity_id=str(student.pk), actor_role="COORDINATOR"
    ).exists()

    # Existing sessions lose access and new logins are rejected.
    assert student_client.get("/api/auth/me/").status_code == 403
    assert login(APIClient(), "student").status_code == 400

    reactivated = patch(api_client, f"/api/users/{student.pk}/", {"is_active": True})
    assert reactivated.status_code == 200
    assert reactivated.json()["is_active"] is True
    assert AuditLog.objects.filter(action="user.reactivated", entity_id=str(student.pk)).exists()
    assert login(APIClient(), "student").status_code == 200


@pytest.mark.django_db
def test_admin_cannot_deactivate_own_account(api_client, uil_admin):
    login(api_client, "uil_admin")
    response = patch(api_client, f"/api/users/{uil_admin.pk}/", {"is_active": False})
    assert response.status_code == 400
    assert "is_active" in response.json()
    uil_admin.refresh_from_db()
    assert uil_admin.is_active is True


@pytest.mark.django_db
def test_coordinator_cannot_reset_passwords(api_client, coordinator, student):
    login(api_client, "coordinator")
    response = post(api_client, f"/api/users/{student.pk}/reset-password/")
    assert response.status_code == 403


@pytest.mark.django_db
def test_uil_admin_resets_password_and_requires_change_at_next_login(
    api_client, uil_admin, student
):
    login(api_client, "uil_admin")
    response = post(api_client, f"/api/users/{student.pk}/reset-password/")

    assert response.status_code == 200
    assert "no-store" in response["Cache-Control"]
    temporary_password = response.json()["temporary_password"]
    assert len(temporary_password) == 14

    student.refresh_from_db()
    assert student.must_change_password is True
    assert student.check_password(temporary_password)
    assert not student.check_password(TEST_PASSWORD)
    assert AuditLog.objects.filter(action="user.password_reset", actor_role="UIL_ADMIN").exists()

    signed_in = login(APIClient(), "student", temporary_password)
    assert signed_in.status_code == 200
    assert signed_in.json()["must_change_password"] is True


@pytest.mark.django_db
def test_uil_admin_cannot_reset_own_password_via_user_endpoint(api_client, uil_admin):
    login(api_client, "uil_admin")
    response = post(api_client, f"/api/users/{uil_admin.pk}/reset-password/")
    assert response.status_code == 400


@pytest.mark.django_db
def test_create_user_validates_identity_and_role_specific_fields(
    api_client, uil_admin, department, program
):
    login(api_client, "uil_admin")

    duplicate_username = _create(
        api_client,
        username="UIL_ADMIN",
        email="fresh@amu.edu.et",
        full_name="Duplicate",
        role="ADVISOR",
        department=department.pk,
    )
    assert duplicate_username.status_code == 400
    assert "username" in duplicate_username.json()

    duplicate_email = _create(
        api_client,
        username="fresh_user",
        email="UIL_ADMIN@amu.edu.et",
        full_name="Duplicate",
        role="ADVISOR",
        department=department.pk,
    )
    assert duplicate_email.status_code == 400
    assert "email" in duplicate_email.json()

    missing_student_fields = _create(
        api_client,
        username="nameless",
        email="nameless@amu.edu.et",
        full_name="Nameless",
        role="STUDENT",
    )
    assert missing_student_fields.status_code == 400
    assert set(missing_student_fields.json()) == {
        "student_number",
        "program",
        "academic_year",
    }

    blank_name = _create(
        api_client,
        username="blankname",
        email="blankname@amu.edu.et",
        full_name="   ",
        role="ADVISOR",
        department=department.pk,
    )
    assert blank_name.status_code == 400
    assert "full_name" in blank_name.json()

    invalid_role = _create(
        api_client,
        username="weird",
        email="weird@amu.edu.et",
        full_name="Weird",
        role="SUPERADMIN",
    )
    assert invalid_role.status_code == 400
    assert "role" in invalid_role.json()

    assert not User.objects.filter(
        username__in=["fresh_user", "nameless", "blankname", "weird"]
    ).exists()


@pytest.mark.django_db
def test_duplicate_student_number_is_rejected(api_client, uil_admin, student, program):
    login(api_client, "uil_admin")
    response = _create(
        api_client,
        username="another_student",
        email="another_student@amu.edu.et",
        full_name="Another Student",
        role="STUDENT",
        student_number="amu/1234/13",
        program=program.pk,
        academic_year="2019 E.C.",
    )
    assert response.status_code == 400
    assert "student_number" in response.json()
    assert not User.objects.filter(username="another_student").exists()


@pytest.mark.django_db
def test_inactive_program_company_or_department_cannot_be_assigned(
    api_client, uil_admin, department, program, company
):
    login(api_client, "uil_admin")

    program.is_active = False
    program.save(update_fields=["is_active"])
    inactive_program = _create(
        api_client,
        username="inactive_program_student",
        email="ips@amu.edu.et",
        full_name="Inactive Program",
        role="STUDENT",
        student_number="AMU/6001/13",
        program=program.pk,
        academic_year="2019 E.C.",
    )
    assert inactive_program.status_code == 400
    assert "program" in inactive_program.json()

    company.is_active = False
    company.save(update_fields=["is_active"])
    inactive_company = _create(
        api_client,
        username="inactive_company_sup",
        email="ics@amu.edu.et",
        full_name="Inactive Company",
        role="SUPERVISOR",
        company=company.pk,
    )
    assert inactive_company.status_code == 400
    assert "company" in inactive_company.json()

    department.is_active = False
    department.save(update_fields=["is_active"])
    inactive_department = _create(
        api_client,
        username="inactive_dept_advisor",
        email="ida@amu.edu.et",
        full_name="Inactive Department",
        role="ADVISOR",
        department=department.pk,
    )
    assert inactive_department.status_code == 400
    assert "department" in inactive_department.json()
