"""Session authentication, CSRF, first-login password gate and throttling tests."""

import pytest
from django.conf import settings
from django.core.cache import cache
from django.test import override_settings
from rest_framework.test import APIClient

from apps.accounts.models import Coordinator, User
from apps.audit.models import AuditLog

from .helpers import TEST_PASSWORD, fetch_csrf, login, post


@pytest.mark.django_db
def test_csrf_endpoint_sets_readable_cookie(api_client):
    response = api_client.get("/api/auth/csrf/")
    assert response.status_code == 200
    assert response.json() == {"detail": "CSRF cookie set."}
    assert settings.CSRF_COOKIE_NAME in response.cookies
    cookie = response.cookies[settings.CSRF_COOKIE_NAME]
    assert not cookie["httponly"]


@pytest.mark.django_db
def test_login_starts_session_and_returns_own_profile(api_client, student):
    response = login(api_client, "student")

    assert response.status_code == 200
    body = response.json()
    assert body["username"] == "student"
    assert body["role"] == "STUDENT"
    assert body["profile"] == {
        "kind": "student",
        "id": student.student_profile.pk,
        "student_number": "AMU/1234/13",
        "academic_year": "2019 E.C.",
        "eligibility_status": "PENDING",
        "program_id": student.student_profile.program_id,
        "program_name": "BSc in Software Engineering",
        "department_id": student.student_profile.program.department_id,
        "department_name": "Software Engineering",
        "department_code": "SE",
    }
    # No credential or token material is returned to the client.
    assert "password" not in body
    assert "token" not in body
    assert "access" not in body
    assert "refresh" not in body

    session_cookie = response.cookies[settings.SESSION_COOKIE_NAME]
    assert session_cookie["httponly"] is True
    assert "no-store" in response["Cache-Control"]

    me = api_client.get("/api/auth/me/")
    assert me.status_code == 200
    assert me.json()["profile"]["student_number"] == "AMU/1234/13"

    log = AuditLog.objects.get(action="auth.login")
    assert log.actor == student
    assert log.actor_role == "STUDENT"


@pytest.mark.django_db
def test_login_rejects_invalid_credentials_and_records_audit(api_client, student):
    response = login(api_client, "student", "definitely-wrong")

    assert response.status_code == 400
    assert response.json() == {"detail": "Invalid username or password."}
    assert settings.SESSION_COOKIE_NAME not in response.cookies
    assert api_client.get("/api/auth/me/").status_code == 403

    log = AuditLog.objects.get(action="auth.login_failed")
    assert log.actor is None
    assert log.actor_role == "ANONYMOUS"
    assert log.metadata == {"username": "student"}


@pytest.mark.django_db
def test_login_rejects_unknown_username(api_client, db):
    response = login(api_client, "ghost", "whatever-password")
    assert response.status_code == 400
    assert response.json() == {"detail": "Invalid username or password."}


@pytest.mark.django_db
def test_inactive_user_cannot_sign_in(api_client, student):
    student.is_active = False
    student.save(update_fields=["is_active"])

    response = login(api_client, "student")
    assert response.status_code == 400
    assert AuditLog.objects.filter(action="auth.login").count() == 0


@pytest.mark.django_db
def test_login_requires_valid_csrf_token(csrf_client, student):
    payload = {"username": "student", "password": TEST_PASSWORD}

    missing = csrf_client.post("/api/auth/login/", payload, format="json")
    assert missing.status_code == 403
    assert "CSRF" in missing.json()["detail"]
    assert settings.SESSION_COOKIE_NAME not in missing.cookies

    token = fetch_csrf(csrf_client)
    accepted = csrf_client.post(
        "/api/auth/login/", payload, format="json", HTTP_X_CSRFTOKEN=token
    )
    assert accepted.status_code == 200
    assert accepted.json()["username"] == "student"


@pytest.mark.django_db
def test_me_requires_authentication(api_client):
    response = api_client.get("/api/auth/me/")
    assert response.status_code == 403
    assert response.json()["detail"] == "Authentication credentials were not provided."


@pytest.mark.django_db
def test_logout_ends_session_and_is_audited(api_client, student):
    login(api_client, "student")
    assert api_client.get("/api/auth/me/").status_code == 200

    response = post(api_client, "/api/auth/logout/")
    assert response.status_code == 204
    assert api_client.get("/api/auth/me/").status_code == 403

    log = AuditLog.objects.get(action="auth.logout")
    assert log.actor == student


@pytest.mark.django_db
def test_change_password_updates_credentials_and_keeps_session(api_client, student):
    login(api_client, "student")

    response = post(
        api_client,
        "/api/auth/change-password/",
        {"current_password": TEST_PASSWORD, "new_password": "NewStrongPass!2026"},
    )

    assert response.status_code == 200
    assert response.json() == {
        "detail": "Password updated successfully.",
        "must_change_password": False,
    }
    student.refresh_from_db()
    assert student.must_change_password is False
    assert student.check_password("NewStrongPass!2026")
    assert not student.check_password(TEST_PASSWORD)
    assert AuditLog.objects.filter(action="auth.password_changed", actor=student).exists()

    # update_session_auth_hash kept the current session signed in.
    me = api_client.get("/api/auth/me/")
    assert me.status_code == 200
    assert me.json()["must_change_password"] is False

    fresh = APIClient()
    assert login(fresh, "student", TEST_PASSWORD).status_code == 400
    assert login(fresh, "student", "NewStrongPass!2026").status_code == 200


@pytest.mark.django_db
def test_change_password_validates_current_and_new_password(api_client, student):
    login(api_client, "student")
    url = "/api/auth/change-password/"

    wrong_current = post(
        api_client,
        url,
        {"current_password": "not-my-password", "new_password": "NewStrongPass!2026"},
    )
    assert wrong_current.status_code == 400
    assert "current_password" in wrong_current.json()

    weak = post(
        api_client,
        url,
        {"current_password": TEST_PASSWORD, "new_password": "short"},
    )
    assert weak.status_code == 400
    assert "new_password" in weak.json()

    numeric = post(
        api_client,
        url,
        {"current_password": TEST_PASSWORD, "new_password": "1234567890123456"},
    )
    assert numeric.status_code == 400
    assert "new_password" in numeric.json()

    unchanged = post(
        api_client,
        url,
        {"current_password": TEST_PASSWORD, "new_password": TEST_PASSWORD},
    )
    assert unchanged.status_code == 400
    assert "new_password" in unchanged.json()

    student.refresh_from_db()
    assert student.check_password(TEST_PASSWORD)
    assert student.must_change_password is False


@pytest.mark.django_db
def test_temporary_password_gate_blocks_business_endpoints_until_changed(
    api_client, uil_admin, department
):
    login(api_client, "uil_admin")
    created = post(
        api_client,
        "/api/users/",
        {
            "username": "newcoord",
            "email": "newcoord@amu.edu.et",
            "full_name": "New Coordinator",
            "role": "COORDINATOR",
            "department": department.pk,
        },
    )
    assert created.status_code == 201
    temporary_password = created.json()["temporary_password"]
    assert created.json()["user"]["must_change_password"] is True

    new_user_client = APIClient()
    signed_in = login(new_user_client, "newcoord", temporary_password)
    assert signed_in.status_code == 200
    assert signed_in.json()["must_change_password"] is True

    # Identity and password-change endpoints remain reachable.
    assert new_user_client.get("/api/auth/me/").status_code == 200
    assert new_user_client.get("/api/health/").status_code == 200

    blocked = new_user_client.get("/api/users/")
    assert blocked.status_code == 403
    assert blocked.json() == {
        "detail": "You must set a new password before using the system.",
        "code": "password_change_required",
    }

    changed = post(
        new_user_client,
        "/api/auth/change-password/",
        {"current_password": temporary_password, "new_password": "FreshStrong!2026"},
    )
    assert changed.status_code == 200
    assert changed.json()["must_change_password"] is False

    allowed = new_user_client.get("/api/users/")
    assert allowed.status_code == 200
    assert allowed.json()["results"] == []

    coordinator_account = User.objects.get(username="newcoord")
    assert Coordinator.objects.filter(user=coordinator_account).exists()
    assert coordinator_account.must_change_password is False


@pytest.mark.django_db
def test_login_is_throttled_per_client(api_client, student):
    cache.clear()
    throttled = {**settings.REST_FRAMEWORK, "DEFAULT_THROTTLE_RATES": {"login": "3/min"}}
    try:
        with override_settings(REST_FRAMEWORK=throttled):
            for _ in range(3):
                assert login(api_client, "student", "wrong-password").status_code == 400
            blocked = login(api_client, "student", TEST_PASSWORD)
            assert blocked.status_code == 429
            assert "Retry-After" in blocked
            assert AuditLog.objects.filter(action="auth.login").count() == 0
    finally:
        cache.clear()
