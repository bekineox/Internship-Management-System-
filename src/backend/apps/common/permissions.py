"""Reusable role-based DRF permissions (FR-02).

Role names are string literals so this module never imports models during app loading.
Object-level and department-level checks are enforced in selectors and services.
"""

from rest_framework.permissions import BasePermission


class RolePermission(BasePermission):
    allowed_roles: tuple[str, ...] = ()
    message = "You do not have permission to perform this action."

    def has_permission(self, request, view):
        user = getattr(request, "user", None)
        return bool(
            user
            and user.is_authenticated
            and user.is_active
            and user.role in self.allowed_roles
        )

    def has_object_permission(self, request, view, obj):
        return True


class IsStudent(RolePermission):
    allowed_roles = ("STUDENT",)


class IsCoordinator(RolePermission):
    allowed_roles = ("COORDINATOR",)


class IsUILAdmin(RolePermission):
    allowed_roles = ("UIL_ADMIN",)


class IsAdvisor(RolePermission):
    allowed_roles = ("ADVISOR",)


class IsSupervisor(RolePermission):
    allowed_roles = ("SUPERVISOR",)


class IsUILAdminOrCoordinator(RolePermission):
    allowed_roles = ("UIL_ADMIN", "COORDINATOR")


class IsUILAdminOrCoordinatorOrStudent(RolePermission):
    allowed_roles = ("UIL_ADMIN", "COORDINATOR", "STUDENT")


class IsMasterDataReader(RolePermission):
    """Roles allowed to read department/program master data (scoped in selectors)."""

    allowed_roles = ("UIL_ADMIN", "COORDINATOR", "ADVISOR")
