from django.contrib import admin

from .models import Defense


@admin.register(Defense)
class DefenseAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "placement",
        "scheduled_at",
        "venue",
        "status",
        "outcome",
        "scheduled_by",
        "updated_at",
    )
    list_filter = ("status", "outcome")
    search_fields = (
        "placement__application__student__student_number",
        "placement__application__student__user__full_name",
        "placement__application__position__company__name",
        "venue",
    )
    readonly_fields = tuple(field.name for field in Defense._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
