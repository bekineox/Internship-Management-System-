"""Role-scoped application reads (FR-02, FR-07)."""

from django.db.models import Q
from django.shortcuts import get_object_or_404
from rest_framework.exceptions import PermissionDenied

from apps.accounts.models import User
from apps.accounts.selectors import get_profile
from apps.documents.selectors import annotate_current_documents

from .models import Application


def application_queryset():
    queryset = Application.objects.select_related(
        "student__user",
        "student__program__department",
        "position__company",
        "reviewed_by",
        "placement",
    )
    return annotate_current_documents(queryset)


def applications_visible_to(actor):
    """UIL Admin: all; Coordinator: own department; Student: own; Advisor: assigned.

    Advisors see applications whose placement has an advisor assignment row (active or
    historical) for their advisor profile (A-33). Supervisors have no application access.
    """
    queryset = application_queryset()
    role = getattr(actor, "role", None)

    if role == User.Role.UIL_ADMIN:
        return queryset
    if role == User.Role.COORDINATOR:
        profile = get_profile(actor, "coordinator_profile")
        if profile is None:
            return queryset.none()
        return queryset.filter(student__program__department_id=profile.department_id)
    if role == User.Role.STUDENT:
        return queryset.filter(student__user_id=actor.pk)
    if role == User.Role.ADVISOR:
        advisor = get_profile(actor, "advisor_profile")
        if advisor is None:
            return queryset.none()
        return queryset.filter(
            placement__advisor_assignments__advisor_id=advisor.pk
        ).distinct()
    raise PermissionDenied("You do not have permission to access applications.")


def get_visible_application(actor, application_id):
    return get_object_or_404(applications_visible_to(actor), pk=application_id)


def filter_applications(queryset, *, status=None, position=None, company=None, search=None):
    if status:
        queryset = queryset.filter(status=status)
    if position is not None:
        queryset = queryset.filter(position_id=position)
    if company is not None:
        queryset = queryset.filter(position__company_id=company)
    if search:
        queryset = queryset.filter(
            Q(student__student_number__icontains=search)
            | Q(student__user__full_name__icontains=search)
            | Q(student__user__username__icontains=search)
            | Q(position__title__icontains=search)
            | Q(position__company__name__icontains=search)
        )
    return queryset
