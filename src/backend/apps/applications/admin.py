from django.contrib import admin

from .models import Application


@admin.register(Application)
class ApplicationAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "student",
        "position",
        "status",
        "applied_at",
        "reviewed_by",
        "reviewed_at",
    )
    list_filter = ("status", "position__year", "position__semester")
    search_fields = (
        "student__student_number",
        "student__user__full_name",
        "position__title",
        "position__company__name",
    )
    readonly_fields = (
        "student",
        "position",
        "status",
        "applied_at",
        "reviewed_by",
        "reviewed_at",
        "decision_note",
        "updated_at",
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
