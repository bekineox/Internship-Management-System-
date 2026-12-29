"""Final internship grades and placement completion (FR-19, C-07, A-03, A-08, A-43)."""

from django.conf import settings
from django.db import models


class FinalGrade(models.Model):
    """One grade record per placement: provisional, proposed, or finalized."""

    class Status(models.TextChoices):
        PROVISIONAL = "PROVISIONAL", "Provisional"
        PROPOSED = "PROPOSED", "Proposed"
        FINALIZED = "FINALIZED", "Finalized"

    placement = models.OneToOneField(
        "placements.Placement",
        on_delete=models.PROTECT,
        primary_key=True,
        related_name="final_grade",
    )
    status = models.CharField(max_length=12, choices=Status.choices)
    letter_grade = models.CharField(max_length=5)
    numeric_score = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        null=True,
        blank=True,
    )
    provisional_reason = models.TextField(blank=True, default="")
    remarks = models.TextField(blank=True, default="")
    entered_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="entered_final_grades",
    )
    entered_at = models.DateTimeField()
    finalized_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="finalized_grades",
    )
    finalized_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at", "-placement"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(status__in=["PROVISIONAL", "PROPOSED", "FINALIZED"]),
                name="final_grade_status_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(letter_grade__gt=""),
                name="final_grade_letter_nonempty",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(numeric_score__isnull=True)
                    | models.Q(numeric_score__gte=0, numeric_score__lte=100)
                ),
                name="final_grade_numeric_score_range",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(
                        status="PROVISIONAL",
                        finalized_by__isnull=True,
                        finalized_at__isnull=True,
                    )
                    & ~models.Q(provisional_reason="")
                    | models.Q(
                        status="PROPOSED",
                        finalized_by__isnull=True,
                        finalized_at__isnull=True,
                    )
                    | models.Q(
                        status="FINALIZED",
                        finalized_by__isnull=False,
                        finalized_at__isnull=False,
                    )
                ),
                name="final_grade_state_valid",
            ),
        ]

    def __str__(self):
        return f"FinalGrade {self.letter_grade} — placement {self.placement_id} ({self.status})"
