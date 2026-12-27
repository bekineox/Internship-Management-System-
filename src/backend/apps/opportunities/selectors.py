"""Role-scoped reads, search/filter, and derived slot counts for positions."""

from django.apps import apps as django_apps
from django.db.models import Q
from django.shortcuts import get_object_or_404
from rest_framework.exceptions import PermissionDenied

from apps.accounts.models import User
from apps.accounts.selectors import get_profile

from .models import Position

RESERVED_APPLICATION_STATUSES = ("APPROVED", "PLACED")


def _application_model():
    """Return the Application model once Milestone 4 introduces the app, else None."""
    try:
        return django_apps.get_model("applications", "Application")
    except LookupError:
        return None


def reserved_slots_for(position) -> int:
    """Reserved slots = APPROVED/PLACED applications (never stored, per ERD).

    Until the applications app exists every position has 0 reserved slots.
    """
    application_model = _application_model()
    if application_model is None:
        return 0
    return application_model.objects.filter(
        position_id=position.pk,
        status__in=RESERVED_APPLICATION_STATUSES,
    ).count()


def positions_visible_to(actor):
    """Role scoping for position reads.

    - Student: ACTIVE positions of ACTIVE companies only (FR-05).
    - UIL Admin, Coordinator, Advisor: every position.
    - Supervisor: positions belonging to the supervisor's own company.
    """
    queryset = Position.objects.select_related("company", "created_by")
    role = getattr(actor, "role", None)

    if role == User.Role.STUDENT:
        return queryset.filter(status=Position.Status.ACTIVE, company__is_active=True)
    if role in (User.Role.UIL_ADMIN, User.Role.COORDINATOR, User.Role.ADVISOR):
        return queryset
    if role == User.Role.SUPERVISOR:
        supervisor = get_profile(actor, "supervisor_profile")
        if supervisor is None:
            return queryset.none()
        return queryset.filter(company_id=supervisor.company_id)
    raise PermissionDenied("You do not have permission to access internship positions.")


def get_visible_position(actor, position_id):
    return get_object_or_404(positions_visible_to(actor), pk=position_id)


def filter_positions(
    queryset,
    *,
    search=None,
    company=None,
    industry=None,
    location=None,
    year=None,
    semester=None,
    status=None,
):
    if status:
        queryset = queryset.filter(status=status)
    if company is not None:
        queryset = queryset.filter(company_id=company)
    if year is not None:
        queryset = queryset.filter(year=year)
    if semester is not None:
        queryset = queryset.filter(semester=semester)
    if industry:
        queryset = queryset.filter(company__industry__icontains=industry)
    if location:
        queryset = queryset.filter(company__location__icontains=location)
    if search:
        queryset = queryset.filter(
            Q(title__icontains=search)
            | Q(description__icontains=search)
            | Q(requirements__icontains=search)
            | Q(company__name__icontains=search)
            | Q(company__industry__icontains=search)
            | Q(company__location__icontains=search)
        )
    return queryset
