"""Official internship placements derived from applications (FR-10, C-04, C-11)."""

from django.conf import settings
from django.db import models

from apps.common.models import TimeStampedModel


class Placement(TimeStampedModel):
    class Status(models.TextChoices):
        PENDING_ENDORSEMENT = "PENDING_ENDORSEMENT", "Awaiting UIL endorsement"
        OFFICIAL = "OFFICIAL", "Official"
        COMPLETED = "COMPLETED", "Completed"
        CANCELLED = "CANCELLED", "Cancelled"

    application = models.OneToOneField(
        "applications.Application",
        on_delete=models.PROTECT,
        related_name="placement",
    )
    start_date = models.DateField()
    end_date = models.DateField()
    status = models.CharField(
        max_length=19,
        choices=Status.choices,
        default=Status.OFFICIAL,
    )
    report_deadline = models.DateField(null=True, blank=True)
    absence_failure_triggered = models.BooleanField(default=False)
    verified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="verified_placements",
    )
    verified_at = models.DateTimeField(null=True, blank=True)
    uil_endorsed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="endorsed_placements",
    )
    uil_endorsed_at = models.DateTimeField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)
    cancellation_reason = models.TextField(blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(fields=["status", "end_date"], name="placement_status_end_idx"),
            models.Index(
                fields=["status", "report_deadline"],
                name="placement_status_report_idx",
            ),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(end_date__gt=models.F("start_date")),
                name="placement_dates_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(report_deadline__isnull=True)
                | models.Q(report_deadline__gte=models.F("start_date")),
                name="placement_report_dl_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(
                    status__in=["PENDING_ENDORSEMENT", "OFFICIAL", "COMPLETED", "CANCELLED"]
                ),
                name="placement_status_valid",
            ),
        ]

    def __str__(self):
        return f"Placement #{self.pk} — {self.application.student.student_number}"

    @property
    def student(self):
        return self.application.student

    @property
    def position(self):
        return self.application.position

    @property
    def company(self):
        return self.application.position.company
