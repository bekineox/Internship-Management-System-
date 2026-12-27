from django.db import models


class TimeStampedModel(models.Model):
    """Abstract base for records that track creation and last update time."""

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True
