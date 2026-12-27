"""Role-scoped evaluation reads (FR-14, FR-16, A-33, A-36..A-38)."""

from django.db.models import Prefetch, Q
from django.shortcuts import get_object_or_404
from rest_framework.exceptions import PermissionDenied

from apps.accounts.models import User
from apps.accounts.selectors import get_profile

from .models import EvaluationCriterion, EvaluationScore, MidTermEvaluation, SupervisorEvaluation

CRITERIA_READER_ROLES = (
    User.Role.UIL_ADMIN,
    User.Role.COORDINATOR,
    User.Role.ADVISOR,
    User.Role.SUPERVISOR,
)


def midterm_evaluation_queryset():
    return MidTermEvaluation.objects.select_related(
        "placement__application__student__user",
        "placement__application__student__program__department",
        "placement__application__position__company",
        "advisor__user",
        "advisor__department",
    )


def midterm_evaluations_visible_to(actor):
    """UIL Admin: all; Coordinator: dept; Student: own; Advisor: assigned placements.

    Advisors see placements with any assignment row (active or historical, A-33).
    Supervisors are denied.
    """
    queryset = midterm_evaluation_queryset()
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
    raise PermissionDenied(
        "You do not have permission to access mid-term evaluations."
    )


def get_visible_midterm_evaluation(actor, evaluation_id):
    return get_object_or_404(midterm_evaluations_visible_to(actor), pk=evaluation_id)


def filter_midterm_evaluations(queryset, *, placement=None, date_from=None, date_to=None):
    if placement is not None:
        queryset = queryset.filter(placement_id=placement)
    if date_from is not None:
        queryset = queryset.filter(evaluation_date__gte=date_from)
    if date_to is not None:
        queryset = queryset.filter(evaluation_date__lte=date_to)
    return queryset


# ---------------------------------------------------------------------------
# Evaluation criteria (A-02, A-37)
# ---------------------------------------------------------------------------


def evaluation_criteria_visible_to(actor):
    """UIL Admin, Coordinator, Advisor and Supervisor read criteria; others denied."""
    if getattr(actor, "role", None) not in CRITERIA_READER_ROLES:
        raise PermissionDenied("You do not have permission to access evaluation criteria.")
    return EvaluationCriterion.objects.all()


def get_visible_evaluation_criterion(actor, criterion_id):
    return get_object_or_404(evaluation_criteria_visible_to(actor), pk=criterion_id)


def filter_evaluation_criteria(queryset, *, is_active=None, search=None):
    if is_active is not None:
        queryset = queryset.filter(is_active=is_active)
    if search:
        queryset = queryset.filter(
            Q(code__icontains=search)
            | Q(name__icontains=search)
            | Q(description__icontains=search)
        )
    return queryset


# ---------------------------------------------------------------------------
# Supervisor evaluations (FR-16, A-38)
# ---------------------------------------------------------------------------


def supervisor_evaluation_queryset():
    score_queryset = EvaluationScore.objects.select_related("criterion").order_by(
        "criterion__display_order", "criterion_id", "id"
    )
    return SupervisorEvaluation.objects.select_related(
        "placement__application__student__user",
        "placement__application__student__program__department",
        "placement__application__position__company",
        "supervisor__user",
    ).prefetch_related(Prefetch("scores", queryset=score_queryset))


def supervisor_evaluations_visible_to(actor):
    """Draft forms are visible only to the owning Supervisor; submitted forms are scoped.

    Submitted forms are readable by the owning supervisor, the owning student, advisors
    with any assignment row for the placement, the student's department coordinator and
    UIL Admin. Out-of-scope rows are filtered out (detail lookups return 404).
    """
    queryset = supervisor_evaluation_queryset()
    role = getattr(actor, "role", None)

    if role == User.Role.SUPERVISOR:
        profile = get_profile(actor, "supervisor_profile")
        if profile is None:
            return queryset.none()
        return queryset.filter(supervisor_id=profile.pk)
    if role == User.Role.ADVISOR:
        advisor = get_profile(actor, "advisor_profile")
        if advisor is None:
            return queryset.none()
        return queryset.filter(
            status=SupervisorEvaluation.Status.SUBMITTED,
            placement__advisor_assignments__advisor_id=advisor.pk,
        ).distinct()
    if role == User.Role.COORDINATOR:
        profile = get_profile(actor, "coordinator_profile")
        if profile is None:
            return queryset.none()
        return queryset.filter(
            status=SupervisorEvaluation.Status.SUBMITTED,
            placement__application__student__program__department_id=profile.department_id,
        )
    if role == User.Role.STUDENT:
        return queryset.filter(
            status=SupervisorEvaluation.Status.SUBMITTED,
            placement__application__student__user_id=actor.pk,
        )
    if role == User.Role.UIL_ADMIN:
        return queryset.filter(status=SupervisorEvaluation.Status.SUBMITTED)
    raise PermissionDenied("You do not have permission to access supervisor evaluations.")


def get_visible_supervisor_evaluation(actor, evaluation_id):
    return get_object_or_404(supervisor_evaluations_visible_to(actor), pk=evaluation_id)


def filter_supervisor_evaluations(
    queryset,
    *,
    placement=None,
    status=None,
    date_from=None,
    date_to=None,
):
    if placement is not None:
        queryset = queryset.filter(placement_id=placement)
    if status is not None:
        queryset = queryset.filter(status=status)
    if date_from is not None:
        queryset = queryset.filter(evaluation_date__gte=date_from)
    if date_to is not None:
        queryset = queryset.filter(evaluation_date__lte=date_to)
    return queryset
