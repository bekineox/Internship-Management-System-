from django.conf import settings
from django.db import models


class Notification(models.Model):
    """In-app notification for one recipient (A-19: no email/SMS delivery)."""

    class Category(models.TextChoices):
        APPLICATION = "APPLICATION", "Application"
        PLACEMENT = "PLACEMENT", "Placement"
        LOGBOOK = "LOGBOOK", "Logbook"
        ATTENDANCE = "ATTENDANCE", "Attendance"
        EVALUATION = "EVALUATION", "Evaluation"
        REPORT = "REPORT", "Report"
        DEFENSE = "DEFENSE", "Defense"
        GRADE = "GRADE", "Grade"
        CERTIFICATE = "CERTIFICATE", "Certificate"
        ACCOUNT = "ACCOUNT", "Account"
        ELIGIBILITY = "ELIGIBILITY", "Eligibility"

    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="notifications",
    )
    category = models.CharField(max_length=40, choices=Category.choices)
    title = models.CharField(max_length=200)
    message = models.TextField()
    link = models.CharField(max_length=255, blank=True)
    # NULL means "no dedupe key" and is excluded from the partial unique constraint.
    dedupe_key = models.CharField(max_length=120, null=True, blank=True)  # noqa: DJ001
    is_read = models.BooleanField(default=False)
    read_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(
                fields=["recipient", "is_read", "created_at"],
                name="notif_inbox_idx",
            ),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["recipient", "dedupe_key"],
                condition=models.Q(dedupe_key__isnull=False),
                name="uniq_notif_recipient_dedupe",
            ),
        ]

    def __str__(self):
        return f"{self.category}: {self.title} → {self.recipient_id}"
