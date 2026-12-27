from django.contrib import admin

from .models import Notification


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ("recipient", "category", "title", "is_read", "created_at")
    list_filter = ("category", "is_read")
    search_fields = ("recipient__username", "title", "message")
    readonly_fields = (
        "recipient",
        "category",
        "title",
        "message",
        "link",
        "dedupe_key",
        "is_read",
        "read_at",
        "created_at",
    )

    def has_add_permission(self, request):
        # Notifications are created by services inside business transactions.
        return False

    def has_change_permission(self, request, obj=None):
        return False
