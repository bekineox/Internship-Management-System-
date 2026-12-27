"""Role-scoped reads and filters for department and academic-program master data."""

from django.db.models import Q
from django.shortcuts import get_object_or_404
from rest_framework.exceptions import PermissionDenied

from apps.accounts.models import User
from apps.accounts.selectors import get_profile

from .models import AcademicProgram, Department


def _scoped_department_id(actor):
    if actor.role == User.Role.COORDINATOR:
        profile = get_profile(actor, "coordinator_profile")
    elif actor.role == User.Role.ADVISOR:
        profile = get_profile(actor, "advisor_profile")
    else:
        return None
    return None if profile is None else profile.department_id


def departments_visible_to(actor):
    """UIL Admin sees every department; coordinators/advisors see only their own."""
    if actor.role == User.Role.UIL_ADMIN:
        return Department.objects.all()
    if actor.role in (User.Role.COORDINATOR, User.Role.ADVISOR):
        department_id = _scoped_department_id(actor)
        if department_id is None:
            return Department.objects.none()
        return Department.objects.filter(pk=department_id)
    raise PermissionDenied("You do not have permission to access department data.")


def get_visible_department(actor, department_id):
    return get_object_or_404(departments_visible_to(actor), pk=department_id)


def programs_visible_to(actor):
    """UIL Admin sees every program; coordinators/advisors see their department's programs."""
    queryset = AcademicProgram.objects.select_related("department")
    if actor.role == User.Role.UIL_ADMIN:
        return queryset
    if actor.role in (User.Role.COORDINATOR, User.Role.ADVISOR):
        department_id = _scoped_department_id(actor)
        if department_id is None:
            return queryset.none()
        return queryset.filter(department_id=department_id)
    raise PermissionDenied("You do not have permission to access academic program data.")


def get_visible_program(actor, program_id):
    return get_object_or_404(programs_visible_to(actor), pk=program_id)


def filter_departments(queryset, *, is_active=None, search=None):
    if is_active is not None:
        queryset = queryset.filter(is_active=is_active)
    if search:
        queryset = queryset.filter(
            Q(name__icontains=search)
            | Q(code__icontains=search)
            | Q(description__icontains=search)
        )
    return queryset


def filter_programs(queryset, *, department=None, is_active=None, search=None):
    if department is not None:
        queryset = queryset.filter(department_id=department)
    if is_active is not None:
        queryset = queryset.filter(is_active=is_active)
    if search:
        queryset = queryset.filter(
            Q(name__icontains=search)
            | Q(code__icontains=search)
            | Q(department__name__icontains=search)
            | Q(department__code__icontains=search)
        )
    return queryset
