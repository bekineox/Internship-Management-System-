from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models

from apps.common.models import TimeStampedModel


class Position(TimeStampedModel):
    """Internship position/opening published by the UIL office (FR-05)."""

    class Status(models.TextChoices):
        ACTIVE = "ACTIVE", "Active"
        RETIRED = "RETIRED", "Retired"

    class Semester(models.IntegerChoices):
        FIRST = 1, "Semester 1"
        SECOND = 2, "Semester 2"

    company = models.ForeignKey(
        "companies.Company",
        on_delete=models.PROTECT,
        related_name="positions",
    )
    title = models.CharField(max_length=200)
    description = models.TextField()
    requirements = models.TextField()
    duration_weeks = models.PositiveSmallIntegerField(validators=[MinValueValidator(1)])
    year = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1)],
        help_text="Ethiopian Calendar academic year label (e.g., 2019).",
    )
    semester = models.PositiveSmallIntegerField(choices=Semester.choices)
    slots = models.PositiveSmallIntegerField(default=1, validators=[MinValueValidator(1)])
    status = models.CharField(
        max_length=10,
        choices=Status.choices,
        default=Status.ACTIVE,
    )
    application_deadline = models.DateField(null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_positions",
    )

    class Meta:
        ordering = ["-year", "-semester", "title", "id"]
        indexes = [
            models.Index(
                fields=["status", "year", "semester"],
                name="position_term_idx",
            ),
            models.Index(
                fields=["status", "title"],
                name="position_status_title_idx",
            ),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(slots__gte=1),
                name="position_slots_gte_1",
            ),
            models.CheckConstraint(
                condition=models.Q(duration_weeks__gte=1),
                name="position_duration_gte_1",
            ),
            models.CheckConstraint(
                condition=models.Q(year__gte=1),
                name="position_year_gte_1",
            ),
            models.CheckConstraint(
                condition=models.Q(semester__in=[1, 2]),
                name="position_semester_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=["ACTIVE", "RETIRED"]),
                name="position_status_valid",
            ),
        ]

    def __str__(self):
        return f"{self.title} — {self.company.name} ({self.year}/{self.semester})"
