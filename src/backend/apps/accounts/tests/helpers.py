"""Helpers for session + CSRF aware API tests."""

from conftest import TEST_PASSWORD  # noqa: F401  (re-exported for test modules)

CSRF_COOKIE = "csrftoken"


def fetch_csrf(client):
    response = client.get("/api/auth/csrf/")
    assert response.status_code == 200, response.content
    return client.cookies[CSRF_COOKIE].value


def login(client, username, password=TEST_PASSWORD):
    token = fetch_csrf(client)
    return client.post(
        "/api/auth/login/",
        {"username": username, "password": password},
        format="json",
        HTTP_X_CSRFTOKEN=token,
    )


def post(client, url, data=None):
    token = fetch_csrf(client)
    return client.post(url, data if data is not None else {}, format="json", HTTP_X_CSRFTOKEN=token)


def patch(client, url, data):
    token = fetch_csrf(client)
    return client.patch(url, data, format="json", HTTP_X_CSRFTOKEN=token)
