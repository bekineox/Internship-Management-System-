"""Role-scoped read queries for notifications (always the caller's own inbox)."""

from django.shortcuts import get_object_or_404

from .models import Notification


def notifications_visible_to(actor):
    return Notification.objects.filter(recipient_id=actor.pk)


def get_visible_notification(actor, notification_id):
    """Return one notification from the caller's inbox; other users' rows return 404."""
    return get_object_or_404(notifications_visible_to(actor), pk=notification_id)


def filter_notifications(queryset, *, is_read=None, category=None):
    if is_read is not None:
        queryset = queryset.filter(is_read=is_read)
    if category:
        queryset = queryset.filter(category=category)
    return queryset
