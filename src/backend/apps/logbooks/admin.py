from django.contrib import admin

from .models import Attendance, LogEntry, LogEntryFeedback


@admin.register(LogEntry)
class LogEntryAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "placement",
        "entry_type",
        "entry_date",
        "hours_worked",
        "created_at",
        "updated_at",
    )
    list_filter = ("entry_type",)
    search_fields = (
        "placement__application__student__student_number",
        "placement__application__student__user__full_name",
        "activities",
    )
    readonly_fields = tuple(field.name for field in LogEntry._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(LogEntryFeedback)
class LogEntryFeedbackAdmin(admin.ModelAdmin):
    list_display = ("id", "log_entry", "author", "created_at")
    search_fields = (
        "log_entry__placement__application__student__student_number",
        "author__user__full_name",
        "comment",
    )
    readonly_fields = tuple(field.name for field in LogEntryFeedback._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(Attendance)
class AttendanceAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "placement",
        "attendance_date",
        "status",
        "hours_worked",
        "recorded_by",
        "classified_by",
        "classified_at",
    )
    list_filter = ("status",)
    search_fields = (
        "placement__application__student__student_number",
        "placement__application__student__user__full_name",
    )
    readonly_fields = tuple(field.name for field in Attendance._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
