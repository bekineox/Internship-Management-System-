"""Student internship applications and coordinator decisions (FR-07, FR-08, C-05)."""

from django.conf import settings
from django.db import models
from django.utils import timezone


class Application(models.Model):
    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending review"
        APPROVED = "APPROVED", "Approved"
        REJECTED = "REJECTED", "Rejected"
        PLACED = "PLACED", "Placed"
        CANCELLED = "CANCELLED", "Cancelled"

    ACTIVE_STATUSES = (Status.PENDING, Status.APPROVED)
    RESERVED_STATUSES = (Status.APPROVED, Status.PLACED)

    student = models.ForeignKey(
        "accounts.Student",
        on_delete=models.PROTECT,
        related_name="applications",
    )
    position = models.ForeignKey(
        "opportunities.Position",
        on_delete=models.PROTECT,
        related_name="applications",
    )
    status = models.CharField(
        max_length=10,
        choices=Status.choices,
        default=Status.PENDING,
    )
    applied_at = models.DateTimeField(default=timezone.now)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviewed_applications",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    decision_note = models.TextField(blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-applied_at", "-id"]
        indexes = [
            models.Index(fields=["student", "status"], name="app_student_status_idx"),
            models.Index(fields=["position", "status"], name="app_position_status_idx"),
            models.Index(fields=["status", "applied_at"], name="app_status_applied_idx"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(
                    status__in=["PENDING", "APPROVED", "REJECTED", "PLACED", "CANCELLED"]
                ),
                name="application_status_valid",
            ),
            # FR-07: at most one active (pending/approved) application per position.
            models.UniqueConstraint(
                fields=["student", "position"],
                condition=models.Q(status__in=["PENDING", "APPROVED"]),
                name="uniq_active_app_student_pos",
            ),
            # C-05: at most one approved or placed application per student.
            models.UniqueConstraint(
                fields=["student"],
                condition=models.Q(status__in=["APPROVED", "PLACED"]),
                name="uniq_reserved_app_student",
            ),
        ]

    def __str__(self):
        return f"Application #{self.pk} — {self.student.student_number} → {self.position.title}"
