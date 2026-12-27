"""Read queries for account and user-management lists, scoped by role."""

from django.core.exceptions import ObjectDoesNotExist
from django.db.models import Q
from django.shortcuts import get_object_or_404
from rest_framework.exceptions import PermissionDenied

from .models import User


def get_profile(user, attribute):
    """Return a reverse one-to-one profile or None without leaking DoesNotExist."""
    try:
        return getattr(user, attribute)
    except ObjectDoesNotExist:
        return None


def user_queryset():
    return User.objects.select_related(
        "student_profile__program__department",
        "coordinator_profile__department",
        "advisor_profile__department",
        "supervisor_profile__company",
    )


def users_visible_to(actor):
    """Return the user accounts `actor` is allowed to list and manage.

    - UIL Admin: every account.
    - Coordinator: only STUDENT and ADVISOR accounts belonging to their department.
    - Everyone else: denied.
    """
    if actor.role == User.Role.UIL_ADMIN:
        return user_queryset()

    if actor.role == User.Role.COORDINATOR:
        coordinator = get_profile(actor, "coordinator_profile")
        if coordinator is None:
            return user_queryset().none()
        department_id = coordinator.department_id
        return user_queryset().filter(
            Q(role=User.Role.ADVISOR, advisor_profile__department_id=department_id)
            | Q(
                role=User.Role.STUDENT,
                student_profile__program__department_id=department_id,
            )
        )

    raise PermissionDenied("You do not have permission to access user accounts.")


def get_visible_user(actor, user_id):
    """Fetch one account inside the actor's scope; out-of-scope accounts return 404."""
    return get_object_or_404(users_visible_to(actor), pk=user_id)


def filter_users(queryset, *, role=None, is_active=None, search=None):
    if role:
        queryset = queryset.filter(role=role)
    if is_active is not None:
        queryset = queryset.filter(is_active=is_active)
    if search:
        queryset = queryset.filter(
            Q(username__icontains=search)
            | Q(email__icontains=search)
            | Q(full_name__icontains=search)
        )
    return queryset
