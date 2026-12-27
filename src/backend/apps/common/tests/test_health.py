import json

import pytest
from django.test import RequestFactory

from apps.common.middleware import PasswordChangeGateMiddleware


@pytest.mark.django_db
def test_health_liveness_is_public(api_client):
    response = api_client.get("/api/health/")
    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "service": "amu-ims-api",
        "version": "0.1.0",
    }


@pytest.mark.django_db
def test_health_readiness_checks_database(api_client):
    response = api_client.get("/api/health/ready/")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["database"] == "ok"


def test_openapi_schema_is_public(api_client):
    response = api_client.get("/api/schema/")
    assert response.status_code == 200
    assert b"openapi:" in response.content
    assert b"/api/health/" in response.content


class _TempPasswordUser:
    is_authenticated = True
    must_change_password = True


class _NormalUser:
    is_authenticated = True
    must_change_password = False


def test_password_change_gate_blocks_business_endpoints():
    seen = {}

    def get_response(request):
        seen["called"] = True
        return "ok"

    request = RequestFactory().get("/api/placements/")
    request.user = _TempPasswordUser()
    response = PasswordChangeGateMiddleware(get_response)(request)
    assert response.status_code == 403
    assert json.loads(response.content)["code"] == "password_change_required"
    assert "called" not in seen


def test_password_change_gate_allows_change_password_endpoint():
    def get_response(request):
        return "ok"

    request = RequestFactory().post("/api/auth/change-password/")
    request.user = _TempPasswordUser()
    response = PasswordChangeGateMiddleware(get_response)(request)
    assert response == "ok"


def test_password_change_gate_ignores_regular_users():
    def get_response(request):
        return "ok"

    request = RequestFactory().get("/api/placements/")
    request.user = _NormalUser()
    response = PasswordChangeGateMiddleware(get_response)(request)
    assert response == "ok"
