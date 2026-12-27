"""Role-scoped mid-term check-in reads (FR-14, A-33, A-36)."""

from django.shortcuts import get_object_or_404
from rest_framework.exceptions import PermissionDenied

from apps.accounts.models import User
from apps.accounts.selectors import get_profile

from .models import MidTermEvaluation


def midterm_evaluation_queryset():
    return MidTermEvaluation.objects.select_related(
        "placement__application__student__user",
        "placement__application__student__program__department",
        "placement__application__position__company",
        "advisor__user",
        "advisor__department",
    )


def midterm_evaluations_visible_to(actor):
    """UIL Admin: all; Coordinator: dept; Student: own; Advisor: assigned placements.

    Advisors see placements with any assignment row (active or historical, A-33).
    Supervisors are denied.
    """
    queryset = midterm_evaluation_queryset()
    role = getattr(actor, "role", None)

    if role == User.Role.UIL_ADMIN:
        return queryset
    if role == User.Role.COORDINATOR:
        profile = get_profile(actor, "coordinator_profile")
        if profile is None:
            return queryset.none()
        return queryset.filter(
            placement__application__student__program__department_id=profile.department_id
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
    raise PermissionDenied(
        "You do not have permission to access mid-term evaluations."
    )


def get_visible_midterm_evaluation(actor, evaluation_id):
    return get_object_or_404(midterm_evaluations_visible_to(actor), pk=evaluation_id)


def filter_midterm_evaluations(queryset, *, placement=None, date_from=None, date_to=None):
    if placement is not None:
        queryset = queryset.filter(placement_id=placement)
    if date_from is not None:
        queryset = queryset.filter(evaluation_date__gte=date_from)
    if date_to is not None:
        queryset = queryset.filter(evaluation_date__lte=date_to)
    return queryset
