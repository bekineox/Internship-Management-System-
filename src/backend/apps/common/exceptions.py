"""Project-wide DRF exception handling."""

from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework.exceptions import ValidationError as DRFValidationError
from rest_framework.views import exception_handler


def api_exception_handler(exc, context):
    """Convert Django ValidationError into the same shape as DRF field errors."""
    if isinstance(exc, DjangoValidationError):
        detail = getattr(exc, "message_dict", None) or exc.messages
        exc = DRFValidationError(detail=detail)
    return exception_handler(exc, context)
