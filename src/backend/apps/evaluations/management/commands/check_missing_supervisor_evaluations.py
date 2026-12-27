"""Notify department coordinators about overdue supervisor evaluations (A-05, A-41)."""

from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from apps.accounts.models import Coordinator
from apps.audit.services import record_audit
from apps.evaluations.models import SupervisorEvaluation
from apps.notifications.models import Notification
from apps.notifications.services import notify
from apps.placements.models import Placement


class Command(BaseCommand):
    help = (
        "Send deduplicated in-app alerts to department coordinators for placements "
        "whose evaluation grace period has passed without a submitted supervisor evaluation."
    )

    def handle(self, *args, **options):
        today = timezone.localdate()
        grace_days = max(
            0, int(getattr(settings, "SUPERVISOR_EVALUATION_GRACE_DAYS", 0))
        )
        cutoff = today - timedelta(days=grace_days)
        placements = (
            Placement.objects.select_related(
                "application__student__user",
                "application__student__program__department",
                "application__position__company",
            )
            .filter(
                status__in=[Placement.Status.OFFICIAL, Placement.Status.COMPLETED],
                end_date__lt=cutoff,
            )
            .filter(
                Q(supervisor_evaluation__isnull=True)
                | Q(supervisor_evaluation__status=SupervisorEvaluation.Status.DRAFT)
            )
            .order_by("id")
        )

        checked = 0
        notified_placements = 0
        duplicates_skipped = 0

        for placement in placements:
            checked += 1
            student = placement.application.student
            company = placement.application.position.company
            dedupe_key = (
                f"missing-supervisor-evaluation-p{placement.pk}-"
                f"e{placement.end_date.isoformat()}"
            )
            coordinators = (
                Coordinator.objects.filter(
                    department_id=student.program.department_id,
                    user__is_active=True,
                )
                .select_related("user")
                .order_by("id")
            )
            message = (
                f"No supervisor evaluation has been submitted for "
                f"{student.user.full_name} ({student.student_number}) at {company.name}. "
                f"Placement #{placement.pk} ended on {placement.end_date.isoformat()} and "
                "the evaluation is now overdue."
            )
            newly_notified_users = []
            notification_ids = []
            with transaction.atomic():
                for coordinator in coordinators:
                    notification, created = notify(
                        recipient=coordinator.user,
                        category=Notification.Category.EVALUATION,
                        title="Missing supervisor evaluation",
                        message=message,
                        dedupe_key=dedupe_key,
                    )
                    if created:
                        newly_notified_users.append(coordinator.user)
                        notification_ids.append(notification.pk)
                    else:
                        duplicates_skipped += 1

                if newly_notified_users:
                    notified_placements += 1
                    record_audit(
                        actor=None,
                        actor_role="SYSTEM",
                        action="evaluation.missing_alert_sent",
                        entity_type="placements.Placement",
                        entity_id=placement.pk,
                        summary=(
                            f"Sent missing supervisor evaluation alert for placement "
                            f"#{placement.pk} ({student.student_number})."
                        ),
                        metadata={
                            "placement_id": placement.pk,
                            "student_id": student.pk,
                            "student_number": student.student_number,
                            "company_id": company.pk,
                            "company_name": company.name,
                            "end_date": placement.end_date.isoformat(),
                            "grace_days": grace_days,
                            "coordinator_user_ids": [
                                user.pk for user in newly_notified_users
                            ],
                            "notification_ids": notification_ids,
                        },
                    )

        self.stdout.write(
            f"checked={checked} notified_placements={notified_placements} "
            f"duplicates_skipped={duplicates_skipped}"
        )
