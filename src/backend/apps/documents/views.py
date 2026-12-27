"""Protected document download (NFR-08). Files are never served as static URLs."""

from django.http import FileResponse
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework.exceptions import NotFound
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from .selectors import get_visible_document


class DocumentDownloadView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=["Documents"],
        summary="Download a document in the caller's scope",
        description=(
            "Streams the privately stored file as an attachment. Access is role-scoped: "
            "owning student, own-department coordinator, UIL Admin; out-of-scope ids "
            "return 404."
        ),
        responses={(200, "application/octet-stream"): OpenApiTypes.BINARY},
    )
    def get(self, request, pk):
        document = get_visible_document(request.user, pk)
        try:
            file_handle = document.file.open("rb")
        except FileNotFoundError as exc:
            raise NotFound("The stored file for this document is missing.") from exc
        response = FileResponse(
            file_handle,
            as_attachment=True,
            filename=document.original_filename,
            content_type=document.content_type,
        )
        response["X-Content-Type-Options"] = "nosniff"
        response["Cache-Control"] = "private, no-store"
        return response
