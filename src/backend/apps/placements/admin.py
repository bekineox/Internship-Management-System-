from django.contrib import admin

from .models import AdvisorAssignment, Placement, PlacementChangeRequest


@admin.register(Placement)
class PlacementAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "application",
        "status",
        "start_date",
        "end_date",
        "report_deadline",
        "absence_failure_triggered",
        "uil_endorsed_at",
        "created_at",
    )
    list_filter = ("status",)
    search_fields = (
        "application__student__student_number",
        "application__student__user__full_name",
        "application__position__title",
        "application__position__company__name",
    )
    readonly_fields = tuple(field.name for field in Placement._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(AdvisorAssignment)
class AdvisorAssignmentAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "placement",
        "advisor",
        "is_active",
        "assigned_by",
        "assigned_at",
        "ended_at",
    )
    list_filter = ("is_active",)
    search_fields = (
        "placement__application__student__student_number",
        "placement__application__student__user__full_name",
        "advisor__user__full_name",
    )
    readonly_fields = tuple(field.name for field in AdvisorAssignment._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(PlacementChangeRequest)
class PlacementChangeRequestAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "placement",
        "requested_position",
        "status",
        "coordinator_decision",
        "uil_decision",
        "created_at",
    )
    list_filter = ("status", "coordinator_decision", "uil_decision")
    search_fields = (
        "placement__application__student__student_number",
        "placement__application__student__user__full_name",
        "requested_position__title",
        "requested_position__company__name",
    )
    readonly_fields = tuple(
        field.name for field in PlacementChangeRequest._meta.fields
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
