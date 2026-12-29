"""Defense scheduling and outcome records (FR-18, A-07, A-42)."""

from django.conf import settings
from django.db import models

from apps.common.models import TimeStampedModel


class Defense(TimeStampedModel):
    """One scheduled/completed/cancelled defense attempt for a placement."""

    class Status(models.TextChoices):
        SCHEDULED = "SCHEDULED", "Scheduled"
        COMPLETED = "COMPLETED", "Completed"
        CANCELLED = "CANCELLED", "Cancelled"

    class Outcome(models.TextChoices):
        PASSED = "PASSED", "Passed"
        FAILED = "FAILED", "Failed"

    placement = models.ForeignKey(
        "placements.Placement",
        on_delete=models.PROTECT,
        related_name="defenses",
    )
    scheduled_at = models.DateTimeField()
    venue = models.CharField(max_length=200)
    status = models.CharField(
        max_length=10,
        choices=Status.choices,
        default=Status.SCHEDULED,
    )
    outcome = models.CharField(  # noqa: DJ001 - NULL for SCHEDULED/CANCELLED rows
        max_length=10,
        choices=Outcome.choices,
        null=True,
        blank=True,
    )
    notes = models.TextField(blank=True, default="")
    scheduled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="scheduled_defenses",
    )

    class Meta:
        ordering = ["-scheduled_at", "-id"]
        indexes = [
            models.Index(
                fields=["placement", "scheduled_at"],
                name="defense_placement_date_idx",
            ),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["placement"],
                condition=models.Q(status="SCHEDULED"),
                name="uniq_scheduled_defense_per_placement",
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=["SCHEDULED", "COMPLETED", "CANCELLED"]),
                name="defense_status_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(outcome__isnull=True)
                | models.Q(outcome__in=["PASSED", "FAILED"]),
                name="defense_outcome_valid",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(status="SCHEDULED", outcome__isnull=True)
                    | models.Q(
                        status="COMPLETED",
                        outcome__isnull=False,
                        outcome__in=["PASSED", "FAILED"],
                    )
                    | models.Q(status="CANCELLED", outcome__isnull=True)
                ),
                name="defense_state_valid",
            ),
        ]

    def __str__(self):
        return f"Defense #{self.pk} — placement {self.placement_id} ({self.status})"
