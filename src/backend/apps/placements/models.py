"""Official internship placements derived from applications (FR-10, C-04, C-11)."""

from django.conf import settings
from django.db import models
from django.utils import timezone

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


class AdvisorAssignment(models.Model):
    """Advisor assignment history row for a placement (FR-11, FR-13, A-33).

    One active row per placement is enforced by a partial unique constraint; reassignment
    closes the current row and inserts a new one. Historical rows are never deleted.
    """

    placement = models.ForeignKey(
        Placement,
        on_delete=models.PROTECT,
        related_name="advisor_assignments",
    )
    advisor = models.ForeignKey(
        "accounts.Advisor",
        on_delete=models.PROTECT,
        related_name="assignments",
    )
    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="advisor_assignments_made",
    )
    assigned_at = models.DateTimeField(default=timezone.now)
    ended_at = models.DateTimeField(null=True, blank=True)
    is_active = models.BooleanField(default=True)
    change_reason = models.TextField(blank=True)

    class Meta:
        ordering = ["-assigned_at", "-id"]
        indexes = [
            models.Index(
                fields=["advisor", "is_active"],
                name="advisor_assign_active_idx",
            ),
            models.Index(
                fields=["placement", "assigned_at"],
                name="advisor_assign_hist_idx",
            ),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["placement"],
                condition=models.Q(is_active=True),
                name="uniq_active_advisor_assignment",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(is_active=True, ended_at__isnull=True)
                    | models.Q(is_active=False, ended_at__isnull=False)
                ),
                name="advisor_assignment_state_valid",
            ),
        ]

    def __str__(self):
        return f"Placement #{self.placement_id} — advisor #{self.advisor_id}"


class PlacementChangeRequest(TimeStampedModel):
    """Student request to switch company during an official placement (A-13, A-45).

    The written appeal filed by the student is stored as a `Document(APPEAL_DOCUMENT)`
    tied to this request. At most one open request (PENDING/AWAITING_UIL) is allowed per
    placement; decided and withdrawn rows are kept forever.
    """

    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending department review"
        AWAITING_UIL = "AWAITING_UIL", "Awaiting UIL approval"
        APPROVED = "APPROVED", "Approved"
        REJECTED = "REJECTED", "Rejected"
        WITHDRAWN = "WITHDRAWN", "Withdrawn"

    class Decision(models.TextChoices):
        PENDING = "PENDING", "Pending"
        APPROVED = "APPROVED", "Approved"
        REJECTED = "REJECTED", "Rejected"

    placement = models.ForeignKey(
        Placement,
        on_delete=models.PROTECT,
        related_name="change_requests",
    )
    requested_position = models.ForeignKey(
        "opportunities.Position",
        on_delete=models.PROTECT,
        related_name="change_requests",
    )
    reason = models.TextField()
    status = models.CharField(
        max_length=12,
        choices=Status.choices,
        default=Status.PENDING,
    )
    coordinator_decision = models.CharField(
        max_length=10,
        choices=Decision.choices,
        default=Decision.PENDING,
    )
    coordinator_decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="coordinator_decided_change_requests",
    )
    coordinator_decided_at = models.DateTimeField(null=True, blank=True)
    coordinator_note = models.TextField(blank=True, default="")
    uil_decision = models.CharField(
        max_length=10,
        choices=Decision.choices,
        default=Decision.PENDING,
    )
    uil_decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="uil_decided_change_requests",
    )
    uil_decided_at = models.DateTimeField(null=True, blank=True)
    uil_note = models.TextField(blank=True, default="")

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["placement"],
                condition=models.Q(status__in=["PENDING", "AWAITING_UIL"]),
                name="uniq_open_change_request_per_placement",
            ),
            models.CheckConstraint(
                condition=models.Q(
                    status__in=["PENDING", "AWAITING_UIL", "APPROVED", "REJECTED", "WITHDRAWN"]
                ),
                name="change_request_status_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(coordinator_decision__in=["PENDING", "APPROVED", "REJECTED"]),
                name="change_request_coord_decision_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(uil_decision__in=["PENDING", "APPROVED", "REJECTED"]),
                name="change_request_uil_decision_valid",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(
                        status="PENDING",
                        coordinator_decision="PENDING",
                        coordinator_decided_by__isnull=True,
                        coordinator_decided_at__isnull=True,
                        uil_decision="PENDING",
                        uil_decided_by__isnull=True,
                        uil_decided_at__isnull=True,
                    )
                    | models.Q(
                        status="AWAITING_UIL",
                        coordinator_decision="APPROVED",
                        coordinator_decided_by__isnull=False,
                        coordinator_decided_at__isnull=False,
                        uil_decision="PENDING",
                        uil_decided_by__isnull=True,
                        uil_decided_at__isnull=True,
                    )
                    | models.Q(
                        status="APPROVED",
                        coordinator_decision="APPROVED",
                        coordinator_decided_by__isnull=False,
                        coordinator_decided_at__isnull=False,
                        uil_decision="APPROVED",
                        uil_decided_by__isnull=False,
                        uil_decided_at__isnull=False,
                    )
                    | models.Q(
                        status="REJECTED",
                        coordinator_decision="REJECTED",
                        coordinator_decided_by__isnull=False,
                        coordinator_decided_at__isnull=False,
                        uil_decision="PENDING",
                        uil_decided_by__isnull=True,
                        uil_decided_at__isnull=True,
                    )
                    | models.Q(
                        status="REJECTED",
                        coordinator_decision="APPROVED",
                        coordinator_decided_by__isnull=False,
                        coordinator_decided_at__isnull=False,
                        uil_decision="REJECTED",
                        uil_decided_by__isnull=False,
                        uil_decided_at__isnull=False,
                    )
                    | models.Q(status="WITHDRAWN")
                ),
                name="change_request_state_valid",
            ),
        ]

    def __str__(self):
        return f"ChangeRequest #{self.pk} — placement {self.placement_id} ({self.status})"
