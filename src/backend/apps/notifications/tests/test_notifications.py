"""In-app notification model, service, and inbox API tests."""

from datetime import timedelta

import pytest
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.accounts.tests.helpers import login, post
from apps.notifications.models import Notification
from apps.notifications.services import (
    mark_all_notifications_read,
    mark_notification_read,
    notify,
)


def _create(recipient, *, category="ELIGIBILITY", title="Title", dedupe_key=None, **extra):
    return Notification.objects.create(
        recipient=recipient,
        category=category,
        title=title,
        message=extra.pop("message", "Message body"),
        dedupe_key=dedupe_key,
        **extra,
    )


# ---------------------------------------------------------------------------
# Model and service
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_notification_category_includes_eligibility():
    assert "ELIGIBILITY" in Notification.Category.values
    assert Notification.Category.ELIGIBILITY == "ELIGIBILITY"


@pytest.mark.django_db
def test_notify_creates_rows_and_dedupes_only_when_key_is_given(student):
    first, created = notify(
        recipient=student,
        category=Notification.Category.ELIGIBILITY,
        title="Eligible",
        message="You are eligible.",
    )
    assert created is True
    second, created_again = notify(
        recipient=student,
        category=Notification.Category.ELIGIBILITY,
        title="Second",
        message="No dedupe key means a new row.",
    )
    assert created_again is True
    assert first.pk != second.pk

    keyed, created = notify(
        recipient=student,
        category=Notification.Category.ELIGIBILITY,
        title="Keyed first",
        message="Message one.",
        dedupe_key="application:1:submitted",
    )
    assert created is True
    duplicate, created = notify(
        recipient=student,
        category=Notification.Category.ELIGIBILITY,
        title="Keyed duplicate",
        message="Message two.",
        dedupe_key="application:1:submitted",
    )
    assert created is False
    assert duplicate.pk == keyed.pk
    assert duplicate.title == "Keyed first"
    assert Notification.objects.filter(dedupe_key="application:1:submitted").count() == 1


@pytest.mark.django_db
def test_notify_rejects_unknown_category(student):
    with pytest.raises(ValueError):
        notify(
            recipient=student,
            category="NOT_A_CATEGORY",
            title="Title",
            message="Message",
        )


@pytest.mark.django_db
def test_partial_unique_dedupe_constraint(student, other_student):
    _create(student, dedupe_key="same-key")
    with pytest.raises(IntegrityError), transaction.atomic():
        _create(student, dedupe_key="same-key")

    # A different recipient may receive the same dedupe key.
    _create(other_student, dedupe_key="same-key")
    # NULL dedupe keys are excluded from the partial unique constraint.
    _create(student, dedupe_key=None)
    _create(student, dedupe_key=None)
    assert Notification.objects.filter(recipient=student).count() == 3


@pytest.mark.django_db
def test_mark_read_is_idempotent_and_mark_all_only_touches_unread(student, other_student):
    now = timezone.now()
    unread_one = _create(student, title="One")
    unread_two = _create(student, title="Two")
    already_read = _create(student, title="Three", is_read=True, read_at=now - timedelta(days=1))
    other_unread = _create(other_student, title="Other")

    mark_notification_read(unread_one, now=now)
    unread_one.refresh_from_db()
    assert unread_one.is_read is True
    assert unread_one.read_at == now

    later = now + timedelta(hours=1)
    mark_notification_read(unread_one, now=later)
    unread_one.refresh_from_db()
    assert unread_one.read_at == now  # unchanged for already-read rows

    updated = mark_all_notifications_read(student, now=later)
    assert updated == 1  # only unread_two was still unread
    for row in (unread_one, unread_two, already_read):
        row.refresh_from_db()
        assert row.is_read is True
    unread_two.refresh_from_db()
    assert unread_two.read_at == later
    other_unread.refresh_from_db()
    assert other_unread.is_read is False
    assert other_unread.read_at is None


# ---------------------------------------------------------------------------
# Inbox API
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_inbox_lists_only_own_notifications_with_pagination(api_client, student, other_student):
    own = _create(student, title="Own eligibility", category="ELIGIBILITY")
    _create(student, title="Own account", category="ACCOUNT")
    _create(other_student, title="Someone else's")

    login(api_client, "student")
    response = api_client.get("/api/notifications/")
    assert response.status_code == 200
    body = response.json()
    assert body["count"] == 2
    assert {row["id"] for row in body["results"]} == {
        own.pk,
        Notification.objects.get(recipient=student, title="Own account").pk,
    }
    assert all("dedupe_key" not in row for row in body["results"])
    assert body["results"][0]["is_read"] is False
    assert body["results"][0]["read_at"] is None


@pytest.mark.django_db
def test_inbox_is_forbidden_without_authentication(api_client, student):
    assert api_client.get("/api/notifications/").status_code == 403
    assert api_client.post("/api/notifications/read-all/").status_code == 403


@pytest.mark.django_db
def test_inbox_filters_and_validation(api_client, student):
    read = _create(student, title="Read eligibility", category="ELIGIBILITY", is_read=True)
    _create(student, title="Unread account", category="ACCOUNT")
    login(api_client, "student")

    unread = api_client.get("/api/notifications/?is_read=false").json()["results"]
    assert [row["title"] for row in unread] == ["Unread account"]

    only_eligibility = api_client.get("/api/notifications/?category=ELIGIBILITY").json()[
        "results"
    ]
    assert [row["id"] for row in only_eligibility] == [read.pk]

    both = api_client.get(
        "/api/notifications/?is_read=true&category=ELIGIBILITY"
    ).json()["results"]
    assert [row["id"] for row in both] == [read.pk]

    assert api_client.get("/api/notifications/?is_read=maybe").status_code == 400
    assert api_client.get("/api/notifications/?category=UNKNOWN").status_code == 400


@pytest.mark.django_db
def test_mark_one_notification_read_own_only(api_client, student, other_student):
    own = _create(student)
    other = _create(other_student)
    login(api_client, "student")

    assert post(api_client, f"/api/notifications/{other.pk}/read/").status_code == 404
    other.refresh_from_db()
    assert other.is_read is False

    response = post(api_client, f"/api/notifications/{own.pk}/read/")
    assert response.status_code == 200, response.content
    body = response.json()
    assert body["id"] == own.pk
    assert body["is_read"] is True
    first_read_at = body["read_at"]
    assert first_read_at is not None

    own.refresh_from_db()
    assert own.is_read is True
    assert own.read_at is not None

    second = post(api_client, f"/api/notifications/{own.pk}/read/")
    assert second.status_code == 200
    assert second.json()["read_at"] == first_read_at

    assert post(api_client, "/api/notifications/99999/read/").status_code == 404


@pytest.mark.django_db
def test_mark_all_read_only_affects_callers_unread(api_client, student, other_student):
    first = _create(student)
    second = _create(student)
    already = _create(student, is_read=True, read_at=timezone.now() - timedelta(days=2))
    other = _create(other_student)
    login(api_client, "student")

    response = post(api_client, "/api/notifications/read-all/")
    assert response.status_code == 200
    assert response.json()["updated"] == 2

    for row in (first, second, already):
        row.refresh_from_db()
        assert row.is_read is True
        assert row.read_at is not None
    other.refresh_from_db()
    assert other.is_read is False

    second_call = post(api_client, "/api/notifications/read-all/")
    assert second_call.status_code == 200
    assert second_call.json()["updated"] == 0
