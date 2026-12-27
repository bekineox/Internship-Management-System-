"""Middleware shared across the API."""

from django.http import JsonResponse

# Endpoints a user with a temporary password may still call.
PASSWORD_CHANGE_ALLOWED_PATHS = frozenset(
    {
        "/api/auth/me/",
        "/api/auth/change-password/",
        "/api/auth/logout/",
        "/api/auth/csrf/",
        "/api/health/",
        "/api/health/ready/",
        "/api/schema/",
        "/api/docs/",
        "/api/redoc/",
    }
)


class PasswordChangeGateMiddleware:
    """Enforce FR-01: a user issued a temporary password must change it before doing anything else.

    Only the identity, login/logout, password-change, health, and API-documentation endpoints
    stay reachable until `must_change_password` is cleared by the change-password endpoint.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, "user", None)
        if (
            user is not None
            and user.is_authenticated
            and getattr(user, "must_change_password", False)
            and request.path.startswith("/api/")
            and request.path not in PASSWORD_CHANGE_ALLOWED_PATHS
        ):
            return JsonResponse(
                {
                    "detail": "You must set a new password before using the system.",
                    "code": "password_change_required",
                },
                status=403,
            )
        return self.get_response(request)
