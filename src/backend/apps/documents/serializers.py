from rest_framework import serializers

from .models import Document


class DocumentSerializer(serializers.ModelSerializer):
    """Metadata for a stored document; the file itself is only served via download."""

    download_url = serializers.SerializerMethodField()
    uploaded_by_name = serializers.SerializerMethodField()

    class Meta:
        model = Document
        fields = [
            "id",
            "document_type",
            "application",
            "placement",
            "original_filename",
            "content_type",
            "size_bytes",
            "sha256",
            "is_generated",
            "is_late",
            "uploaded_by",
            "uploaded_by_name",
            "superseded_at",
            "superseded_by",
            "created_at",
            "download_url",
        ]
        read_only_fields = fields

    def get_download_url(self, obj) -> str:
        return f"/api/documents/{obj.pk}/download/"

    def get_uploaded_by_name(self, obj) -> str | None:
        return obj.uploaded_by.full_name if obj.uploaded_by_id else None
