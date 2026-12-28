from django.contrib import admin

from .models import CompletionCertificate, Document


@admin.register(Document)
class DocumentAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "document_type",
        "original_filename",
        "application",
        "placement",
        "change_request",
        "is_generated",
        "is_late",
        "superseded_at",
        "created_at",
    )
    list_filter = ("document_type", "is_generated", "is_late")
    search_fields = ("original_filename", "sha256")
    readonly_fields = tuple(field.name for field in Document._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(CompletionCertificate)
class CompletionCertificateAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "certificate_number",
        "placement",
        "document",
        "issued_by",
        "issued_at",
    )
    search_fields = (
        "certificate_number",
        "placement__application__student__student_number",
        "placement__application__student__user__full_name",
    )
    readonly_fields = tuple(field.name for field in CompletionCertificate._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
