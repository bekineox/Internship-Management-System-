"""Role-scoped placement reads (FR-02, FR-10, C-03)."""

from django.db.models import Q
from django.shortcuts import get_object_or_404
from rest_framework.exceptions import PermissionDenied

from apps.accounts.models import User
from apps.accounts.selectors import get_profile

from .models import Placement


def placement_queryset():
    return Placement.objects.select_related(
        "application__student__user",
        "application__student__program__department",
        "application__position__company",
        "verified_by",
        "uil_endorsed_by",
    )


def placements_visible_to(actor):
    """UIL Admin: all; Coordinator: own department; Student: own; Supervisor: own company.

    Advisor visibility of assigned placements arrives with advisor assignments (M5).
    """
    queryset = placement_queryset()
    role = getattr(actor, "role", None)

    if role == User.Role.UIL_ADMIN:
        return queryset
    if role == User.Role.COORDINATOR:
        profile = get_profile(actor, "coordinator_profile")
        if profile is None:
            return queryset.none()
        return queryset.filter(
            application__student__program__department_id=profile.department_id
        )
    if role == User.Role.STUDENT:
        return queryset.filter(application__student__user_id=actor.pk)
    if role == User.Role.SUPERVISOR:
        supervisor = get_profile(actor, "supervisor_profile")
        if supervisor is None:
            return queryset.none()
        return queryset.filter(application__position__company_id=supervisor.company_id)
    if role == User.Role.ADVISOR:
        return queryset.none()
    raise PermissionDenied("You do not have permission to access placements.")


def get_visible_placement(actor, placement_id):
    return get_object_or_404(placements_visible_to(actor), pk=placement_id)


def filter_placements(queryset, *, status=None, company=None, search=None):
    if status:
        queryset = queryset.filter(status=status)
    if company is not None:
        queryset = queryset.filter(application__position__company_id=company)
    if search:
        queryset = queryset.filter(
            Q(application__student__student_number__icontains=search)
            | Q(application__student__user__full_name__icontains=search)
            | Q(application__position__title__icontains=search)
            | Q(application__position__company__name__icontains=search)
        )
    return queryset
