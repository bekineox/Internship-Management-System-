"""Private document storage: generated PDFs and uploaded evidence (FR-09, FR-10, NFR-08)."""

import os
import uuid

from django.conf import settings
from django.db import models
from django.utils import timezone

from apps.common.models import TimeStampedModel


def document_upload_path(instance, filename):
    """Store files under a randomized private path (never the client-supplied name)."""
    extension = os.path.splitext(filename)[1].lower()
    if extension not in {".pdf", ".jpg", ".jpeg", ".png"}:
        extension = ".bin"
    return f"documents/{timezone.localdate():%Y/%m}/{uuid.uuid4().hex}{extension}"


class Document(models.Model):
    class DocumentType(models.TextChoices):
        REQUEST_LETTER = "REQUEST_LETTER", "Internship request letter"
        ACCEPTANCE_LETTER = "ACCEPTANCE_LETTER", "Company acceptance letter"
        APPEAL_DOCUMENT = "APPEAL_DOCUMENT", "Placement change appeal document"
        FINAL_REPORT = "FINAL_REPORT", "Final internship report"
        COMPLETION_CERTIFICATE = "COMPLETION_CERTIFICATE", "Completion certificate"
        OTHER = "OTHER", "Other document"

    document_type = models.CharField(
        max_length=24,
        choices=DocumentType.choices,
        db_index=True,
    )
    application = models.ForeignKey(
        "applications.Application",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="documents",
    )
    placement = models.ForeignKey(
        "placements.Placement",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="documents",
    )
    change_request = models.ForeignKey(
        "placements.PlacementChangeRequest",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="documents",
    )
    original_filename = models.CharField(max_length=255)
    file = models.FileField(upload_to=document_upload_path, max_length=255)
    content_type = models.CharField(max_length=100)
    size_bytes = models.BigIntegerField()
    sha256 = models.CharField(max_length=64)
    is_generated = models.BooleanField(default=False)
    is_late = models.BooleanField(default=False)
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="uploaded_documents",
    )
    superseded_at = models.DateTimeField(null=True, blank=True)
    superseded_by = models.ForeignKey(
        "self",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="supersedes",
    )
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(
                        document_type="REQUEST_LETTER",
                        application__isnull=False,
                        placement__isnull=True,
                        is_generated=True,
                    )
                    | ~models.Q(document_type="REQUEST_LETTER")
                ),
                name="doc_request_letter_owner",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(
                        document_type="ACCEPTANCE_LETTER",
                        application__isnull=False,
                        placement__isnull=True,
                    )
                    | ~models.Q(document_type="ACCEPTANCE_LETTER")
                ),
                name="doc_acceptance_owner",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(
                        document_type__in=["FINAL_REPORT", "COMPLETION_CERTIFICATE"],
                        placement__isnull=False,
                    )
                    | ~models.Q(
                        document_type__in=["FINAL_REPORT", "COMPLETION_CERTIFICATE"]
                    )
                ),
                name="doc_placement_owner",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(
                        document_type="APPEAL_DOCUMENT",
                        change_request__isnull=False,
                        application__isnull=True,
                        placement__isnull=True,
                    )
                    | ~models.Q(document_type="APPEAL_DOCUMENT")
                ),
                name="doc_appeal_owner",
            ),
            models.CheckConstraint(
                condition=models.Q(
                    document_type__in=[
                        "REQUEST_LETTER",
                        "ACCEPTANCE_LETTER",
                        "APPEAL_DOCUMENT",
                        "FINAL_REPORT",
                        "COMPLETION_CERTIFICATE",
                        "OTHER",
                    ]
                ),
                name="document_type_valid",
            ),
        ]

    def __str__(self):
        return f"{self.get_document_type_display()} — {self.original_filename}"


class CompletionCertificate(TimeStampedModel):
    """Issued once per completed placement (FR-20, A-14, A-44)."""

    placement = models.OneToOneField(
        "placements.Placement",
        on_delete=models.PROTECT,
        related_name="completion_certificate",
    )
    document = models.ForeignKey(
        Document,
        on_delete=models.PROTECT,
        related_name="completion_certificate_records",
    )
    certificate_number = models.CharField(max_length=50, unique=True)
    issued_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="issued_certificates",
    )
    issued_at = models.DateTimeField()

    class Meta:
        ordering = ["-issued_at", "-id"]

    def __str__(self):
        return f"{self.certificate_number} — placement {self.placement_id}"
