"""Document persistence and supersession helpers."""

import hashlib

from django.core.files.base import ContentFile
from django.utils import timezone
from rest_framework.exceptions import ValidationError as DRFValidationError

from .models import Document


def create_document(
    *,
    document_type,
    data: bytes,
    filename: str,
    content_type: str,
    uploaded_by=None,
    application=None,
    placement=None,
    is_generated: bool = False,
    is_late: bool = False,
) -> Document:
    """Persist `data` under a randomized private path and return the Document row."""
    if not data:
        raise DRFValidationError({"file": ["The document is empty."]})
    document = Document(
        document_type=document_type,
        application=application,
        placement=placement,
        original_filename=(filename or "document")[:255],
        content_type=content_type,
        size_bytes=len(data),
        sha256=hashlib.sha256(data).hexdigest(),
        is_generated=is_generated,
        is_late=is_late,
        uploaded_by=uploaded_by,
    )
    document.file.save(filename or "document", ContentFile(data), save=False)
    document.save()
    return document


def supersede_documents(*, application=None, placement=None, document_type, new_document):
    """Mark all current (non-superseded) documents of the same type/owner as superseded.

    Returns the list of superseded document ids (used in audit metadata).
    """
    queryset = Document.objects.filter(
        document_type=document_type,
        application=application,
        placement=placement,
        superseded_at__isnull=True,
    ).exclude(pk=new_document.pk)
    previous_ids = list(queryset.order_by("id").values_list("pk", flat=True))
    if previous_ids:
        queryset.update(superseded_at=timezone.now(), superseded_by=new_document)
    return previous_ids
