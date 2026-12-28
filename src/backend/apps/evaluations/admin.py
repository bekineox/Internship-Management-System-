from django.contrib import admin

from .models import EvaluationCriterion, EvaluationScore, MidTermEvaluation, SupervisorEvaluation


@admin.register(EvaluationCriterion)
class EvaluationCriterionAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "code",
        "name",
        "max_score",
        "display_order",
        "is_active",
    )
    list_filter = ("is_active",)
    search_fields = ("code", "name", "description")
    ordering = ("display_order", "id")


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


@admin.register(SupervisorEvaluation)
class SupervisorEvaluationAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "placement",
        "supervisor",
        "status",
        "evaluation_date",
        "submitted_at",
        "created_at",
    )
    list_filter = ("status",)
    search_fields = (
        "placement__application__student__student_number",
        "placement__application__student__user__full_name",
        "supervisor__user__full_name",
        "comments",
    )
    readonly_fields = tuple(field.name for field in SupervisorEvaluation._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(EvaluationScore)
class EvaluationScoreAdmin(admin.ModelAdmin):
    list_display = ("id", "evaluation", "criterion", "score")
    search_fields = (
        "evaluation__placement__application__student__student_number",
        "criterion__code",
        "criterion__name",
    )
    readonly_fields = tuple(field.name for field in EvaluationScore._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
