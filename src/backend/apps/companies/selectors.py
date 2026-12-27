"""Role-scoped reads and filters for host-organization master data (FR-04)."""

from django.db.models import Q
from django.shortcuts import get_object_or_404
from rest_framework.exceptions import PermissionDenied

from apps.accounts.models import User
from apps.accounts.selectors import get_profile

from .models import Company


def companies_visible_to(actor):
    """Role scoping for host organizations.

    - UIL Admin, Coordinator, Advisor: all companies (inactive rows remain readable).
    - Student: active companies only.
    - Supervisor: only the supervisor's own company.
    """
    queryset = Company.objects.all()
    role = getattr(actor, "role", None)

    if role in (User.Role.UIL_ADMIN, User.Role.COORDINATOR, User.Role.ADVISOR):
        return queryset
    if role == User.Role.STUDENT:
        return queryset.filter(is_active=True)
    if role == User.Role.SUPERVISOR:
        supervisor = get_profile(actor, "supervisor_profile")
        if supervisor is None:
            return queryset.none()
        return queryset.filter(pk=supervisor.company_id)
    raise PermissionDenied("You do not have permission to access host organizations.")


def get_visible_company(actor, company_id):
    return get_object_or_404(companies_visible_to(actor), pk=company_id)


def filter_companies(
    queryset,
    *,
    is_active=None,
    organization_type=None,
    industry=None,
    location=None,
    search=None,
):
    if is_active is not None:
        queryset = queryset.filter(is_active=is_active)
    if organization_type:
        queryset = queryset.filter(organization_type=organization_type)
    if industry:
        queryset = queryset.filter(industry__icontains=industry)
    if location:
        queryset = queryset.filter(location__icontains=location)
    if search:
        queryset = queryset.filter(
            Q(name__icontains=search)
            | Q(industry__icontains=search)
            | Q(location__icontains=search)
            | Q(contact_person__icontains=search)
            | Q(contact_email__icontains=search)
        )
    return queryset
