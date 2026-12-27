"""System-level endpoints shared by every module."""

from django.conf import settings
from django.db import DatabaseError, connection
from django.http import FileResponse, Http404, JsonResponse
from django.views.decorators.http import require_GET
from drf_spectacular.utils import extend_schema
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from .serializers import HealthSerializer


@extend_schema(
    summary="Liveness probe",
    description=(
        "Public endpoint confirming the API process is running. Does not touch the database."
    ),
    responses=HealthSerializer,
    auth=[],
)
@api_view(["GET"])
@authentication_classes([])
@permission_classes([AllowAny])
def health(request):
    return Response(
        {
            "status": "ok",
            "service": "amu-ims-api",
            "version": settings.IMS_VERSION,
        }
    )


@extend_schema(
    summary="Readiness probe",
    description="Public endpoint confirming the API can reach PostgreSQL.",
    responses=HealthSerializer,
    auth=[],
)
@api_view(["GET"])
@authentication_classes([])
@permission_classes([AllowAny])
def health_ready(request):
    payload = {
        "status": "ok",
        "service": "amu-ims-api",
        "version": settings.IMS_VERSION,
        "database": "ok",
    }
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    except DatabaseError:
        payload["status"] = "unavailable"
        payload["database"] = "unavailable"
        return Response(payload, status=503)
    return Response(payload)


@require_GET
def csrf_failure(request, reason=""):
    """Return a JSON CSRF failure for API clients instead of Django's HTML page."""
    return JsonResponse(
        {
            "detail": "CSRF verification failed. Refresh the CSRF cookie and retry the request.",
            "code": "csrf_failed",
        },
        status=403,
    )


def spa_index(request):
    """Serve the compiled React index.html for client-side routes (production only)."""
    index_path = settings.FRONTEND_DIST_DIR / "index.html"
    if not index_path.is_file():
        raise Http404("Frontend build not found.")
    return FileResponse(index_path.open("rb"), content_type="text/html; charset=utf-8")
