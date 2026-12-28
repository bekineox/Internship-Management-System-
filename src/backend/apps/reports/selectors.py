"""Role-scoped final report reads (FR-17, A-39)."""

from django.shortcuts import get_object_or_404
from rest_framework.exceptions import PermissionDenied

from apps.accounts.models import User
from apps.accounts.selectors import get_profile

from .models import FinalReport


def final_report_queryset():
    return FinalReport.objects.select_related(
        "placement__application__student__user",
        "placement__application__student__program__department",
        "placement__application__position__company",
        "document__uploaded_by",
        "late_acknowledged_by",
    )


def final_reports_visible_to(actor):
    """UIL Admin: all; Coordinator: dept; Student: own; Advisor: assigned.

    Advisors see placements with any assignment row (active or historical, A-33).
    Company Supervisors have no access to final reports (C-03, A-39) and receive 403.
    """
    queryset = final_report_queryset()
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
    raise PermissionDenied("You do not have permission to access final reports.")


def get_visible_final_report(actor, report_id):
    return get_object_or_404(final_reports_visible_to(actor), pk=report_id)


def filter_final_reports(
    queryset,
    *,
    placement=None,
    is_late=None,
    acknowledged=None,
):
    if placement is not None:
        queryset = queryset.filter(placement_id=placement)
    if is_late is not None:
        queryset = queryset.filter(is_late=is_late)
    if acknowledged is True:
        queryset = queryset.filter(late_acknowledged_at__isnull=False)
    elif acknowledged is False:
        queryset = queryset.filter(late_acknowledged_at__isnull=True)
    return queryset
