from django.contrib import admin

from .models import MidTermEvaluation


@admin.register(MidTermEvaluation)
class MidTermEvaluationAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "placement",
        "advisor",
        "evaluation_date",
        "created_at",
    )
    search_fields = (
        "placement__application__student__student_number",
        "placement__application__student__user__full_name",
        "advisor__user__full_name",
        "comments",
    )
    readonly_fields = tuple(field.name for field in MidTermEvaluation._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
