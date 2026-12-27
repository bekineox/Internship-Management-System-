"""Model, hashing, immutability and constraint tests for the foundation apps."""

import pytest
from django.contrib.auth.hashers import identify_hasher
from django.db import IntegrityError, transaction
from django.test import RequestFactory, override_settings

from apps.accounts.models import User
from apps.audit.models import AuditLog
from apps.audit.services import record_audit
from apps.companies.models import Company
from config.settings import base as base_settings


def test_base_settings_use_argon2_and_session_authentication_only():
    assert base_settings.PASSWORD_HASHERS[0] == (
        "django.contrib.auth.hashers.Argon2PasswordHasher"
    )
    assert base_settings.REST_FRAMEWORK["DEFAULT_AUTHENTICATION_CLASSES"] == [
        "rest_framework.authentication.SessionAuthentication",
    ]
    assert base_settings.SESSION_COOKIE_HTTPONLY is True
    assert base_settings.SESSION_COOKIE_SAMESITE == "Lax"
    assert base_settings.CSRF_COOKIE_HTTPONLY is False


def test_user_model_has_exactly_five_roles():
    assert list(User.Role.values) == [
        "STUDENT",
        "COORDINATOR",
        "UIL_ADMIN",
        "ADVISOR",
        "SUPERVISOR",
    ]


@pytest.mark.django_db
def test_create_superuser_uses_uil_admin_role_without_forced_password_change():
    admin = User.objects.create_superuser(
        username="root",
        email="root@amu.edu.et",
        password="StrongPass!2026",
        full_name="Root Administrator",
    )
    assert admin.role == User.Role.UIL_ADMIN
    assert admin.is_staff is True
    assert admin.is_superuser is True
    assert admin.must_change_password is False
    assert admin.is_active is True


@pytest.mark.django_db
def test_create_user_requires_username_and_email():
    with pytest.raises(ValueError):
        User.objects.create_user(
            username="",
            email="nobody@amu.edu.et",
            password="StrongPass!2026",
            full_name="Nobody",
        )
    with pytest.raises(ValueError):
        User.objects.create_user(
            username="nobody",
            email="",
            password="StrongPass!2026",
            full_name="Nobody",
        )


@pytest.mark.django_db
@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.Argon2PasswordHasher"])
def test_passwords_are_hashed_with_argon2_when_configured():
    user = User.objects.create_user(
        username="argon_user",
        email="argon@amu.edu.et",
        password="StrongPass!2026",
        full_name="Argon User",
        role=User.Role.STUDENT,
    )
    assert user.password.startswith("argon2$")
    assert identify_hasher(user.password).algorithm == "argon2"
    assert user.check_password("StrongPass!2026")
    assert "StrongPass!2026" not in user.password


@pytest.mark.django_db
def test_profile_str_representations(student, advisor, coordinator, supervisor):
    assert str(student.student_profile) == "AMU/1234/13 — Student One"
    assert str(advisor.advisor_profile) == "Academic Advisor — SE"
    assert str(coordinator.coordinator_profile) == "Department Coordinator — SE"
    assert str(supervisor.supervisor_profile) == "Company Supervisor — Ethio Tech Solutions"
    assert student.student_profile.department.code == "SE"


@pytest.mark.django_db
def test_audit_log_entries_are_immutable(student):
    entry = record_audit(
        actor=student,
        action="test.action",
        entity_type="accounts.User",
        entity_id=student.pk,
        summary="Original summary",
    )

    entry.summary = "Tampered summary"
    with pytest.raises(ValueError):
        entry.save()

    with pytest.raises(ValueError):
        entry.delete()

    entry.refresh_from_db()
    assert entry.summary == "Original summary"
    assert AuditLog.objects.filter(pk=entry.pk).exists()


@pytest.mark.django_db
def test_record_audit_captures_client_context(student):
    request = RequestFactory().post(
        "/api/auth/login/",
        HTTP_USER_AGENT="pytest-agent",
        HTTP_X_FORWARDED_FOR="203.0.113.9, 10.0.0.1",
    )

    entry = record_audit(
        actor=student,
        action="test.action",
        entity_type="accounts.User",
        entity_id=student.pk,
        request=request,
    )

    assert entry.actor == student
    assert entry.actor_role == "STUDENT"
    assert entry.ip_address == "203.0.113.9"
    assert entry.user_agent == "pytest-agent"


@pytest.mark.django_db
def test_record_audit_handles_anonymous_and_system_actors():
    anonymous = record_audit(action="test.anonymous", entity_type="accounts.User")
    assert anonymous.actor is None
    assert anonymous.actor_role == "ANONYMOUS"

    system = record_audit(
        action="test.system", entity_type="accounts.User", actor_role="SYSTEM"
    )
    assert system.actor is None
    assert system.actor_role == "SYSTEM"


@pytest.mark.django_db
def test_company_names_are_unique_case_insensitively(company):
    with pytest.raises(IntegrityError), transaction.atomic():
        Company.objects.create(
            name="ethio tech solutions",
            industry="Information Technology",
            location="Arba Minch",
            contact_person="Abebe Kebede",
            contact_email="other@ethiotech.example",
            contact_phone="+251911000001",
        )
