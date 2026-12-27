"""Role-scoped logbook, attendance and supervisor-summary reads (FR-02, C-03, A-33..A-35)."""

from decimal import Decimal

from django.db.models import Count, DecimalField, Max, Prefetch, Sum, Value
from django.db.models.functions import Coalesce
from django.shortcuts import get_object_or_404
from rest_framework.exceptions import PermissionDenied

from apps.accounts.models import User
from apps.accounts.selectors import get_profile
from apps.placements.models import Placement

from .models import Attendance, LogEntry, LogEntryFeedback


def log_entry_queryset():
    feedback = LogEntryFeedback.objects.select_related("author__user").order_by(
        "created_at", "id"
    )
    return LogEntry.objects.select_related(
        "placement__application__student__user",
        "placement__application__student__program__department",
        "placement__application__position__company",
    ).prefetch_related(Prefetch("feedback", queryset=feedback))


def log_entries_visible_to(actor):
    """Student: own; Advisor: assigned placements; Coordinator: dept; UIL: all.

    Supervisors are denied the general logbook endpoints and use the read-only
    supervisor summary instead (C-03, A-35).
    """
    queryset = log_entry_queryset()
    role = getattr(actor, "role", None)

    if role == User.Role.UIL_ADMIN:
        return queryset
    if role == User.Role.COORDINATOR:
        profile = get_profile(actor, "coordinator_profile")
        if profile is None:
            return queryset.none()
        return queryset.filter(
            placement__application__student__program__department_id=profile.department_id
        )
    if role == User.Role.STUDENT:
        return queryset.filter(placement__application__student__user_id=actor.pk)
    if role == User.Role.ADVISOR:
        advisor = get_profile(actor, "advisor_profile")
        if advisor is None:
            return queryset.none()
        return queryset.filter(
            placement__advisor_assignments__advisor_id=advisor.pk
        ).distinct()
    raise PermissionDenied("You do not have permission to access logbook entries.")


def get_visible_log_entry(actor, entry_id):
    return get_object_or_404(log_entries_visible_to(actor), pk=entry_id)


def filter_log_entries(
    queryset,
    *,
    placement=None,
    entry_type=None,
    date_from=None,
    date_to=None,
):
    if placement is not None:
        queryset = queryset.filter(placement_id=placement)
    if entry_type:
        queryset = queryset.filter(entry_type=entry_type)
    if date_from is not None:
        queryset = queryset.filter(entry_date__gte=date_from)
    if date_to is not None:
        queryset = queryset.filter(entry_date__lte=date_to)
    return queryset


def attendance_queryset():
    return Attendance.objects.select_related(
        "placement__application__student__user",
        "placement__application__student__program__department",
        "placement__application__position__company",
        "recorded_by",
        "classified_by",
    )


def attendance_records_visible_to(actor):
    """Student: own; Advisor: assigned placements; Coordinator: dept; UIL: all.

    Supervisors are denied (C-03, A-35).
    """
    queryset = attendance_queryset()
    role = getattr(actor, "role", None)

    if role == User.Role.UIL_ADMIN:
        return queryset
    if role == User.Role.COORDINATOR:
        profile = get_profile(actor, "coordinator_profile")
        if profile is None:
            return queryset.none()
        return queryset.filter(
            placement__application__student__program__department_id=profile.department_id
        )
    if role == User.Role.STUDENT:
        return queryset.filter(placement__application__student__user_id=actor.pk)
    if role == User.Role.ADVISOR:
        advisor = get_profile(actor, "advisor_profile")
        if advisor is None:
            return queryset.none()
        return queryset.filter(
            placement__advisor_assignments__advisor_id=advisor.pk
        ).distinct()
    raise PermissionDenied("You do not have permission to access attendance records.")


def get_visible_attendance(actor, attendance_id):
    return get_object_or_404(attendance_records_visible_to(actor), pk=attendance_id)


def filter_attendance(
    queryset,
    *,
    placement=None,
    status=None,
    date_from=None,
    date_to=None,
):
    if placement is not None:
        queryset = queryset.filter(placement_id=placement)
    if status:
        queryset = queryset.filter(status=status)
    if date_from is not None:
        queryset = queryset.filter(attendance_date__gte=date_from)
    if date_to is not None:
        queryset = queryset.filter(attendance_date__lte=date_to)
    return queryset


def supervisor_log_summary_queryset(actor):
    """Read-only log summary for placements at the supervisor's own company (C-03)."""
    supervisor = get_profile(actor, "supervisor_profile")
    if supervisor is None:
        return Placement.objects.none()
    entries = LogEntry.objects.order_by("-entry_date", "-id")
    return (
        Placement.objects.filter(
            application__position__company_id=supervisor.company_id,
            status__in=[Placement.Status.OFFICIAL, Placement.Status.COMPLETED],
        )
        .select_related(
            "application__student__user",
            "application__position__company",
        )
        .prefetch_related(Prefetch("log_entries", queryset=entries, to_attr="entries"))
        .annotate(
            log_entry_count=Count("log_entries", distinct=True),
            total_hours=Coalesce(
                Sum("log_entries__hours_worked"),
                Value(Decimal("0.0")),
                output_field=DecimalField(max_digits=10, decimal_places=1),
            ),
            latest_entry_date=Max("log_entries__entry_date"),
        )
        .order_by("-start_date", "-id")
    )


def filter_supervisor_summary(queryset, *, placement=None):
    if placement is not None:
        queryset = queryset.filter(pk=placement)
    return queryset


__all__ = [
    "attendance_queryset",
    "attendance_records_visible_to",
    "filter_attendance",
    "filter_log_entries",
    "filter_supervisor_summary",
    "get_visible_attendance",
    "get_visible_log_entry",
    "log_entries_visible_to",
    "log_entry_queryset",
    "supervisor_log_summary_queryset",
]
