"""Upload validation for private documents (NFR-03, NFR-08).

Validation checks the declared extension, the declared MIME type, the file's magic
bytes and its size against `MAX_UPLOAD_SIZE_MB`. The uploaded bytes are read once and
returned so the caller can store them and record the SHA-256 checksum.
"""

import hashlib
import os

from django.conf import settings
from rest_framework.exceptions import ValidationError as DRFValidationError

ALLOWED_UPLOAD_TYPES = {
    ".pdf": {"content_types": {"application/pdf"}, "magic": (b"%PDF-",)},
    ".jpg": {"content_types": {"image/jpeg"}, "magic": (b"\xff\xd8\xff",)},
    ".jpeg": {"content_types": {"image/jpeg"}, "magic": (b"\xff\xd8\xff",)},
    ".png": {"content_types": {"image/png"}, "magic": (b"\x89PNG\r\n\x1a\n",)},
}


def _clean_filename(raw_name):
    name = os.path.basename((raw_name or "").replace("\\", "/"))
    name = "".join(ch for ch in name if ch.isprintable()).strip()
    return name[:255]


def validate_and_read_upload(uploaded_file) -> dict:
    """Validate an uploaded file and return its sanitized metadata and bytes."""
    if uploaded_file is None:
        raise DRFValidationError({"file": ["No file was submitted."]})

    original_filename = _clean_filename(getattr(uploaded_file, "name", ""))
    if not original_filename:
        raise DRFValidationError({"file": ["The uploaded file must have a filename."]})

    extension = os.path.splitext(original_filename)[1].lower()
    rules = ALLOWED_UPLOAD_TYPES.get(extension)
    if rules is None:
        raise DRFValidationError(
            {"file": ["Unsupported file type. Upload a PDF, JPG, JPEG, or PNG file."]}
        )

    declared_type = (getattr(uploaded_file, "content_type", "") or "").split(";")[0]
    declared_type = declared_type.strip().lower()
    if declared_type not in rules["content_types"]:
        raise DRFValidationError(
            {"file": ["The file content type does not match an allowed document type."]}
        )

    max_mb = float(settings.MAX_UPLOAD_SIZE_MB)
    max_bytes = max(1, int(max_mb * 1024 * 1024))
    limit_message = (
        f"File exceeds the maximum allowed size of {settings.MAX_UPLOAD_SIZE_MB} MB."
    )
    if uploaded_file.size is not None and uploaded_file.size > max_bytes:
        raise DRFValidationError({"file": [limit_message]})

    uploaded_file.seek(0)
    chunks = []
    total = 0
    for chunk in uploaded_file.chunks():
        total += len(chunk)
        if total > max_bytes:
            raise DRFValidationError({"file": [limit_message]})
        chunks.append(chunk)
    data = b"".join(chunks)
    if not data:
        raise DRFValidationError({"file": ["The uploaded file is empty."]})

    if not any(data.startswith(magic) for magic in rules["magic"]):
        raise DRFValidationError(
            {"file": ["The file content does not match its extension."]}
        )

    return {
        "data": data,
        "original_filename": original_filename,
        "extension": extension,
        "content_type": declared_type,
        "size_bytes": total,
        "sha256": hashlib.sha256(data).hexdigest(),
    }
