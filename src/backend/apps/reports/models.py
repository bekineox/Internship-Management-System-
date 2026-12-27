"""Final internship report records and late acknowledgement (FR-17, C-08, A-06, A-39, A-40)."""

from django.conf import settings
from django.db import models

from apps.common.models import TimeStampedModel


class FinalReport(TimeStampedModel):
    """One current final report per placement; earlier PDFs stay in `Document` (A-39).

    The current submission is linked through `document` and mirrored by
    `submitted_at` / `is_late`. When a student replaces a report, the previous
    `Document` is marked superseded by the documents service and late
    acknowledgement fields are reset.
    """

    placement = models.OneToOneField(
        "placements.Placement",
        on_delete=models.PROTECT,
        related_name="final_report",
    )
    document = models.ForeignKey(
        "documents.Document",
        on_delete=models.PROTECT,
        related_name="final_report_records",
    )
    submitted_at = models.DateTimeField()
    is_late = models.BooleanField(default=False)
    late_acknowledged_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="late_report_acknowledgements",
    )
    late_acknowledged_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-submitted_at", "-id"]
        indexes = [
            models.Index(
                fields=["is_late", "late_acknowledged_at"],
                name="finalreport_late_ack_idx",
            ),
        ]

    def __str__(self):
        return f"FinalReport #{self.pk} - placement {self.placement_id}"
