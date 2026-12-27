"""Logbook entries, advisor feedback and attendance records (FR-11..FR-13, FR-15)."""

from django.conf import settings
from django.db import models

from apps.common.models import TimeStampedModel


class LogEntry(TimeStampedModel):
    """One daily or weekly logbook entry for a placement (FR-11, C-02)."""

    class EntryType(models.TextChoices):
        DAILY = "DAILY", "Daily"
        WEEKLY = "WEEKLY", "Weekly"

    placement = models.ForeignKey(
        "placements.Placement",
        on_delete=models.PROTECT,
        related_name="log_entries",
    )
    entry_type = models.CharField(
        max_length=10,
        choices=EntryType.choices,
        default=EntryType.DAILY,
    )
    entry_date = models.DateField()
    hours_worked = models.DecimalField(max_digits=5, decimal_places=1)
    activities = models.TextField()
    issues = models.TextField(blank=True)

    class Meta:
        ordering = ["-entry_date", "-id"]
        indexes = [
            models.Index(
                fields=["placement", "entry_date"],
                name="logentry_placement_date_idx",
            ),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(entry_type__in=["DAILY", "WEEKLY"]),
                name="logentry_type_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(hours_worked__gt=0),
                name="logentry_hours_positive",
            ),
        ]

    def __str__(self):
        return f"LogEntry #{self.pk} — {self.placement_id} ({self.entry_date})"


class LogEntryFeedback(models.Model):
    """Advisor comment on a logbook entry (FR-13, A-34)."""

    log_entry = models.ForeignKey(
        LogEntry,
        on_delete=models.PROTECT,
        related_name="feedback",
    )
    author = models.ForeignKey(
        "accounts.Advisor",
        on_delete=models.PROTECT,
        related_name="log_feedback",
    )
    comment = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]

    def __str__(self):
        return f"Feedback #{self.pk} on LogEntry #{self.log_entry_id}"


class Attendance(TimeStampedModel):
    """Daily attendance record for a placement (FR-12, FR-15)."""

    class Status(models.TextChoices):
        PRESENT = "PRESENT", "Present"
        ABSENT_EXCUSED = "ABSENT_EXCUSED", "Absent (excused)"
        ABSENT_UNEXCUSED = "ABSENT_UNEXCUSED", "Absent (unexcused)"

    placement = models.ForeignKey(
        "placements.Placement",
        on_delete=models.PROTECT,
        related_name="attendance_records",
    )
    attendance_date = models.DateField()
    status = models.CharField(
        max_length=16,
        choices=Status.choices,
        default=Status.ABSENT_UNEXCUSED,
    )
    hours_worked = models.DecimalField(
        max_digits=4,
        decimal_places=1,
        null=True,
        blank=True,
    )
    remarks = models.TextField(blank=True)
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="recorded_attendance",
    )
    classified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="classified_attendance",
    )
    classified_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-attendance_date", "-id"]
        indexes = [
            models.Index(
                fields=["placement", "status"],
                name="attendance_place_status_idx",
            ),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["placement", "attendance_date"],
                name="uniq_attendance_placement_date",
            ),
            models.CheckConstraint(
                condition=models.Q(
                    status__in=["PRESENT", "ABSENT_EXCUSED", "ABSENT_UNEXCUSED"]
                ),
                name="attendance_status_valid",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(hours_worked__isnull=True)
                    | models.Q(hours_worked__gt=0, hours_worked__lte=24)
                ),
                name="attendance_hours_valid",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(status="PRESENT", hours_worked__isnull=False)
                    | ~models.Q(status="PRESENT")
                ),
                name="attendance_hours_presence",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(status="PRESENT")
                    | models.Q(hours_worked__isnull=True)
                ),
                name="attendance_hours_absence",
            ),
        ]

    def __str__(self):
        return f"Attendance #{self.pk} — {self.placement_id} ({self.attendance_date})"
