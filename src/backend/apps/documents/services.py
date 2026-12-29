"""Document persistence, supersession and certificate issuance helpers."""

import hashlib

from django.core.files.base import ContentFile
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError as DRFValidationError

from .models import CompletionCertificate, Document
from .pdf import build_completion_certificate_pdf


def create_document(
    *,
    document_type,
    data: bytes,
    filename: str,
    content_type: str,
    uploaded_by=None,
    application=None,
    placement=None,
    change_request=None,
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
        change_request=change_request,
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


def _next_certificate_number(prefix: str) -> str:
    """Return the next unique sequential certificate number under `prefix`."""
    highest = 0
    numbers = CompletionCertificate.objects.filter(
        certificate_number__startswith=prefix
    ).values_list("certificate_number", flat=True)
    for existing in numbers:
        suffix = existing[len(prefix) :]
        if suffix.isdigit():
            highest = max(highest, int(suffix))
    return f"{prefix}{highest + 1:06d}"


def issue_completion_certificate(
    *,
    placement,
    final_grade,
    issued_by,
    issued_at=None,
) -> CompletionCertificate:
    """Create the certificate row, generated PDF document and private storage (A-44).

    The caller must invoke this inside the grade-finalization transaction. A unique
    constraint on `certificate_number` protects against concurrent issue; retry in a
    nested savepoint if another transaction took the same sequence number.
    """
    issued_at = issued_at or timezone.now()
    local_date = timezone.localtime(issued_at).date()
    prefix = f"AMU-IMS-CERT-{local_date.year}-"
    last_error = None
    for _ in range(10):
        certificate_number = _next_certificate_number(prefix)
        pdf_bytes = build_completion_certificate_pdf(
            placement,
            final_grade,
            certificate_number=certificate_number,
            issued_on=local_date,
        )
        try:
            with transaction.atomic():
                document = create_document(
                    document_type=Document.DocumentType.COMPLETION_CERTIFICATE,
                    data=pdf_bytes,
                    filename=f"completion-certificate-{certificate_number}.pdf",
                    content_type="application/pdf",
                    uploaded_by=issued_by,
                    placement=placement,
                    is_generated=True,
                )
                try:
                    return CompletionCertificate.objects.create(
                        placement=placement,
                        document=document,
                        certificate_number=certificate_number,
                        issued_by=issued_by,
                        issued_at=issued_at,
                    )
                except IntegrityError:
                    # The savepoint rolls back the Document row; remove the stored file.
                    document.file.delete(save=False)
                    raise
        except IntegrityError as exc:
            last_error = exc
    raise last_error or IntegrityError("Could not allocate a unique certificate number.")
