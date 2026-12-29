"""Role-scoped final grade reads (FR-19, A-43)."""

from django.shortcuts import get_object_or_404
from rest_framework.exceptions import PermissionDenied

from apps.accounts.models import User
from apps.accounts.selectors import get_profile

from .models import FinalGrade


def final_grade_queryset():
    return FinalGrade.objects.select_related(
        "placement__application__student__user",
        "placement__application__student__program__department",
        "placement__application__position__company",
        "entered_by",
        "finalized_by",
        "placement__completion_certificate__document__uploaded_by",
        "placement__completion_certificate__issued_by",
    )


def final_grades_visible_to(actor):
    """UIL Admin: all; Coordinator: dept; Student: own; Advisor: any assignment row.

    Company Supervisors have no access to final grades and receive 403.
    """
    queryset = final_grade_queryset()
    role = getattr(actor, "role", None)

    if role == User.Role.UIL_ADMIN:
        return queryset
    if role == User.Role.COORDINATOR:
        coordinator = get_profile(actor, "coordinator_profile")
        if coordinator is None:
            return queryset.none()
        return queryset.filter(
            placement__application__student__program__department_id=(
                coordinator.department_id
            )
        )
    if role == User.Role.STUDENT:
        return queryset.filter(placement__application__student__user_id=actor.pk)
    if role == User.Role.ADVISOR:
        advisor = get_profile(actor, "advisor_profile")
        if advisor is None:
            return queryset.none()
        return queryset.filter(
            placement__advisor_assignments__advisor_id=advisor.pk
        ).distinct()
    raise PermissionDenied("You do not have permission to access final grades.")


def get_visible_final_grade(actor, placement_id):
    return get_object_or_404(final_grades_visible_to(actor), pk=placement_id)


def filter_final_grades(queryset, *, placement=None, status=None):
    if placement is not None:
        queryset = queryset.filter(placement_id=placement)
    if status:
        queryset = queryset.filter(status=status)
    return queryset
