from django.contrib import admin

from .models import Document


@admin.register(Document)
class DocumentAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "document_type",
        "original_filename",
        "application",
        "placement",
        "is_generated",
        "is_late",
        "superseded_at",
        "created_at",
    )
    list_filter = ("document_type", "is_generated", "is_late")
    search_fields = ("original_filename", "sha256")
    readonly_fields = (
        "document_type",
        "application",
        "placement",
        "original_filename",
        "file",
        "content_type",
        "size_bytes",
        "sha256",
        "is_generated",
        "is_late",
        "uploaded_by",
        "superseded_at",
        "superseded_by",
        "created_at",
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
