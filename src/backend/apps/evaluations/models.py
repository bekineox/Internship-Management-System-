"""Mid-term advisor check-in notes (FR-14, A-36).

Supervisor evaluation and report forms arrive in Milestone 6.
"""

from django.db import models

from apps.common.models import TimeStampedModel


class MidTermEvaluation(TimeStampedModel):
    """Advisor mid-term check-in note for an official placement (FR-14)."""

    placement = models.ForeignKey(
        "placements.Placement",
        on_delete=models.PROTECT,
        related_name="midterm_evaluations",
    )
    advisor = models.ForeignKey(
        "accounts.Advisor",
        on_delete=models.PROTECT,
        related_name="midterm_evaluations",
    )
    evaluation_date = models.DateField()
    comments = models.TextField()

    class Meta:
        ordering = ["-evaluation_date", "-id"]
        indexes = [
            models.Index(
                fields=["placement", "evaluation_date"],
                name="midterm_place_date_idx",
            ),
        ]
        constraints = [
            models.CheckConstraint(
                condition=~models.Q(comments=""),
                name="midterm_comments_nonempty",
            ),
        ]

    def __str__(self):
        return f"MidTermEvaluation #{self.pk} — placement {self.placement_id}"
