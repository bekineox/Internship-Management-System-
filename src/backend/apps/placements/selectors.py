"""Role-scoped placement reads (FR-02, FR-10, FR-11, C-03, A-33)."""

from django.db.models import Prefetch, Q
from django.shortcuts import get_object_or_404
from rest_framework.exceptions import PermissionDenied

from apps.accounts.models import User
from apps.accounts.selectors import get_profile

from .models import AdvisorAssignment, Placement


def placement_queryset():
    active_assignments = (
        AdvisorAssignment.objects.filter(is_active=True)
        .select_related("advisor__user", "advisor__department", "assigned_by")
        .order_by("assigned_at", "id")
    )
    return Placement.objects.select_related(
        "application__student__user",
        "application__student__program__department",
        "application__position__company",
        "verified_by",
        "uil_endorsed_by",
    ).prefetch_related(
        Prefetch(
            "advisor_assignments",
            queryset=active_assignments,
            to_attr="active_advisor_assignments",
        )
    )


def placements_visible_to(actor):
    """UIL Admin: all; Coordinator: own department; Student: own; Supervisor: own company.

    Advisor: placements with an advisor assignment row for the advisor (active or
    historical), per A-33.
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
        advisor = get_profile(actor, "advisor_profile")
        if advisor is None:
            return queryset.none()
        return queryset.filter(
            advisor_assignments__advisor_id=advisor.pk
        ).distinct()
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
