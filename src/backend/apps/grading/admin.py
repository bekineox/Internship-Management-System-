from django.contrib import admin

from .models import FinalGrade


@admin.register(FinalGrade)
class FinalGradeAdmin(admin.ModelAdmin):
    list_display = (
        "placement",
        "status",
        "letter_grade",
        "numeric_score",
        "entered_by",
        "entered_at",
        "finalized_by",
        "finalized_at",
    )
    list_filter = ("status",)
    search_fields = (
        "placement__application__student__student_number",
        "placement__application__student__user__full_name",
        "letter_grade",
    )
    readonly_fields = tuple(field.name for field in FinalGrade._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
