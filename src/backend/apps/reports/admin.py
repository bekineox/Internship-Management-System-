from django.contrib import admin

from .models import FinalReport


@admin.register(FinalReport)
class FinalReportAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "placement",
        "document",
        "submitted_at",
        "is_late",
        "late_acknowledged_by",
        "late_acknowledged_at",
    )
    list_filter = ("is_late",)
    search_fields = (
        "placement__application__student__student_number",
        "placement__application__student__user__full_name",
        "placement__application__position__company__name",
        "document__original_filename",
    )
    readonly_fields = tuple(field.name for field in FinalReport._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
