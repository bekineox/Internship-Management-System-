"""Role-scoped defense reads (FR-18, A-42)."""

from django.shortcuts import get_object_or_404
from rest_framework.exceptions import PermissionDenied

from apps.accounts.models import User
from apps.accounts.selectors import get_profile

from .models import Defense


def defense_queryset():
    return Defense.objects.select_related(
        "placement__application__student__user",
        "placement__application__student__program__department",
        "placement__application__position__company",
        "scheduled_by",
    )


def defenses_visible_to(actor):
    """UIL Admin: all; Coordinator: dept; Student: own; Advisor: assigned.

    Advisors see placements with any assignment row (active or historical, A-33).
    Company Supervisors have no defense access and receive 403.
    """
    queryset = defense_queryset()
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
    raise PermissionDenied("You do not have permission to access defenses.")


def get_visible_defense(actor, defense_id):
    return get_object_or_404(defenses_visible_to(actor), pk=defense_id)


def filter_defenses(queryset, *, placement=None, status=None):
    if placement is not None:
        queryset = queryset.filter(placement_id=placement)
    if status:
        queryset = queryset.filter(status=status)
    return queryset
