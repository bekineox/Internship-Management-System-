"""Evaluation forms: mid-term notes (FR-14, A-36) and supervisor evaluations
(FR-16, A-37, A-38)."""

from django.db import models

from apps.common.models import TimeStampedModel


class EvaluationCriterion(TimeStampedModel):
    """Master-data criterion used by supervisor evaluation forms (A-02, A-37)."""

    code = models.CharField(max_length=50, unique=True)
    name = models.CharField(max_length=150)
    description = models.TextField(blank=True, default="")
    max_score = models.DecimalField(max_digits=5, decimal_places=2)
    display_order = models.SmallIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["display_order", "id"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(max_score__gt=0),
                name="criterion_max_score_positive",
            ),
            models.CheckConstraint(
                condition=models.Q(display_order__gte=0),
                name="criterion_display_order_nonnegative",
            ),
        ]

    def __str__(self):
        return f"{self.code} - {self.name}"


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
        return f"MidTermEvaluation #{self.pk} - placement {self.placement_id}"


class SupervisorEvaluation(TimeStampedModel):
    """End-of-internship supervisor evaluation form (FR-16, A-38)."""

    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        SUBMITTED = "SUBMITTED", "Submitted"

    placement = models.OneToOneField(
        "placements.Placement",
        on_delete=models.PROTECT,
        related_name="supervisor_evaluation",
    )
    supervisor = models.ForeignKey(
        "accounts.Supervisor",
        on_delete=models.PROTECT,
        related_name="supervisor_evaluations",
    )
    status = models.CharField(
        max_length=10,
        choices=Status.choices,
        default=Status.DRAFT,
    )
    evaluation_date = models.DateField(null=True, blank=True)
    comments = models.TextField(blank=True, default="")
    submitted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(
                fields=["supervisor", "status"],
                name="supeval_supervisor_status_idx",
            ),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(status__in=["DRAFT", "SUBMITTED"]),
                name="supervisor_evaluation_status_valid",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(status="DRAFT", submitted_at__isnull=True)
                    | models.Q(
                        status="SUBMITTED",
                        submitted_at__isnull=False,
                        evaluation_date__isnull=False,
                    )
                ),
                name="supervisor_evaluation_state_valid",
            ),
        ]

    def __str__(self):
        return f"SupervisorEvaluation #{self.pk} - placement {self.placement_id}"


class EvaluationScore(models.Model):
    """One criterion score on a supervisor evaluation form (A-38)."""

    evaluation = models.ForeignKey(
        SupervisorEvaluation,
        on_delete=models.PROTECT,
        related_name="scores",
    )
    criterion = models.ForeignKey(
        EvaluationCriterion,
        on_delete=models.PROTECT,
        related_name="scores",
    )
    score = models.DecimalField(max_digits=5, decimal_places=2)

    class Meta:
        ordering = ["criterion__display_order", "criterion_id", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["evaluation", "criterion"],
                name="uniq_evaluation_criterion_score",
            ),
            models.CheckConstraint(
                condition=models.Q(score__gte=0),
                name="evaluation_score_nonnegative",
            ),
        ]

    def __str__(self):
        return f"Evaluation #{self.evaluation_id} - {self.criterion_id}: {self.score}"
