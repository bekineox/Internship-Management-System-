"""Notification creation and read-state services."""

from django.utils import timezone

from .models import Notification


def notify(*, recipient, category, title, message, link="", dedupe_key=None):
    """Create an in-app notification for `recipient`.

    Returns `(notification, created)`. When `dedupe_key` is supplied, an existing
    notification for the same recipient and key is returned instead of a duplicate.
    Must be called inside the caller's transaction when paired with a business write.
    """
    if category not in Notification.Category.values:
        raise ValueError(f"Unknown notification category: {category}")

    payload = {
        "recipient": recipient,
        "category": category,
        "title": title,
        "message": message,
        "link": link,
    }
    if dedupe_key:
        return Notification.objects.get_or_create(
            recipient=recipient,
            dedupe_key=dedupe_key,
            defaults=payload,
        )
    return Notification.objects.create(**payload), True


def mark_notification_read(notification, *, now=None) -> Notification:
    """Mark one notification as read. Already-read rows stay unchanged (idempotent)."""
    if notification.is_read:
        return notification
    notification.is_read = True
    notification.read_at = now or timezone.now()
    notification.save(update_fields=["is_read", "read_at"])
    return notification


def mark_all_notifications_read(recipient, *, now=None) -> int:
    """Mark every unread notification of `recipient` as read; returns the updated count."""
    return Notification.objects.filter(recipient=recipient, is_read=False).update(
        is_read=True,
        read_at=now or timezone.now(),
    )
