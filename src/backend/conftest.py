"""Shared pytest fixtures for backend tests."""

import pytest
from rest_framework.test import APIClient

from apps.accounts.models import Advisor, Coordinator, Student, Supervisor, User
from apps.companies.models import Company
from apps.departments.models import AcademicProgram, Department

TEST_PASSWORD = "StrongPass!2026"


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def csrf_client():
    return APIClient(enforce_csrf_checks=True)


def _create_user(username, role, full_name, *, must_change_password=False, **extra):
    return User.objects.create_user(
        username=username,
        email=f"{username}@amu.edu.et",
        password=TEST_PASSWORD,
        full_name=full_name,
        role=role,
        must_change_password=must_change_password,
        **extra,
    )


@pytest.fixture
def department(db):
    return Department.objects.create(
        name="Software Engineering", code="SE", description="Department of Software Engineering"
    )


@pytest.fixture
def other_department(db):
    return Department.objects.create(name="Computer Science", code="CS")


@pytest.fixture
def program(department):
    return AcademicProgram.objects.create(
        department=department, name="BSc in Software Engineering", code="BSC-SE"
    )


@pytest.fixture
def other_program(other_department):
    return AcademicProgram.objects.create(
        department=other_department, name="BSc in Computer Science", code="BSC-CS"
    )


@pytest.fixture
def company(db):
    return Company.objects.create(
        name="Ethio Tech Solutions",
        industry="Information Technology",
        location="Arba Minch",
        contact_person="Abebe Kebede",
        contact_email="hr@ethiotech.example",
        contact_phone="+251911000000",
        organization_type=Company.OrganizationType.PRIVATE,
    )


@pytest.fixture
def second_company(db):
    return Company.objects.create(
        name="Gamo Highlands NGO",
        industry="Community Development",
        location="Arba Minch",
        contact_person="Sara Tesfaye",
        contact_email="info@gamohighlands.example",
        contact_phone="+251922000000",
        organization_type=Company.OrganizationType.NGO,
    )


@pytest.fixture
def uil_admin(db):
    return _create_user("uil_admin", User.Role.UIL_ADMIN, "UIL Administrator")


@pytest.fixture
def coordinator(db, department):
    user = _create_user("coordinator", User.Role.COORDINATOR, "Department Coordinator")
    Coordinator.objects.create(user=user, department=department)
    return user


@pytest.fixture
def other_coordinator(db, other_department):
    user = _create_user("other_coordinator", User.Role.COORDINATOR, "Other Coordinator")
    Coordinator.objects.create(user=user, department=other_department)
    return user


@pytest.fixture
def advisor(db, department):
    user = _create_user("advisor", User.Role.ADVISOR, "Academic Advisor")
    Advisor.objects.create(user=user, department=department)
    return user


@pytest.fixture
def other_advisor(db, other_department):
    user = _create_user("other_advisor", User.Role.ADVISOR, "Other Advisor")
    Advisor.objects.create(user=user, department=other_department)
    return user


@pytest.fixture
def student(db, program):
    user = _create_user("student", User.Role.STUDENT, "Student One")
    Student.objects.create(
        user=user,
        program=program,
        student_number="AMU/1234/13",
        academic_year="2019 E.C.",
    )
    return user


@pytest.fixture
def other_student(db, other_program):
    user = _create_user("other_student", User.Role.STUDENT, "Student Two")
    Student.objects.create(
        user=user,
        program=other_program,
        student_number="AMU/5678/13",
        academic_year="2019 E.C.",
    )
    return user


@pytest.fixture
def supervisor(db, company):
    user = _create_user("supervisor", User.Role.SUPERVISOR, "Company Supervisor")
    Supervisor.objects.create(user=user, company=company, job_title="Engineering Lead")
    return user


@pytest.fixture
def other_supervisor(db, second_company):
    user = _create_user("other_supervisor", User.Role.SUPERVISOR, "Other Supervisor")
    Supervisor.objects.create(user=user, company=second_company)
    return user
