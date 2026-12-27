"""Role-scoped student roster reads for eligibility verification (FR-02 / A-01)."""

from django.db.models import Q
from django.shortcuts import get_object_or_404
from rest_framework.exceptions import PermissionDenied

from apps.accounts.models import Student, User
from apps.accounts.selectors import get_profile


def student_queryset():
    return Student.objects.select_related(
        "user",
        "program__department",
        "eligibility_verified_by",
    )


def coordinator_department_id(actor):
    profile = get_profile(actor, "coordinator_profile")
    return None if profile is None else profile.department_id


def students_visible_to(actor):
    """UIL Admin sees all students; Coordinator sees own department; Student sees self."""
    queryset = student_queryset()
    role = getattr(actor, "role", None)

    if role == User.Role.UIL_ADMIN:
        return queryset
    if role == User.Role.COORDINATOR:
        department_id = coordinator_department_id(actor)
        if department_id is None:
            return queryset.none()
        return queryset.filter(program__department_id=department_id)
    if role == User.Role.STUDENT:
        return queryset.filter(user_id=actor.pk)
    raise PermissionDenied("You do not have permission to access student records.")


def get_visible_student(actor, student_id):
    return get_object_or_404(students_visible_to(actor), pk=student_id)


def filter_students(
    queryset,
    *,
    eligibility_status=None,
    program=None,
    department=None,
    academic_year=None,
    is_active=None,
    search=None,
):
    if eligibility_status:
        queryset = queryset.filter(eligibility_status=eligibility_status)
    if program is not None:
        queryset = queryset.filter(program_id=program)
    if department is not None:
        queryset = queryset.filter(program__department_id=department)
    if academic_year:
        queryset = queryset.filter(academic_year__icontains=academic_year)
    if is_active is not None:
        queryset = queryset.filter(user__is_active=is_active)
    if search:
        queryset = queryset.filter(
            Q(student_number__icontains=search)
            | Q(user__full_name__icontains=search)
            | Q(user__username__icontains=search)
            | Q(user__email__icontains=search)
        )
    return queryset
