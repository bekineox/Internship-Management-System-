"""Mid-term check-in workflow service (FR-14, A-36)."""

from django.db import transaction
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied
from rest_framework.exceptions import ValidationError as DRFValidationError

from apps.accounts.models import User
from apps.accounts.selectors import get_profile
from apps.audit.services import record_audit
from apps.notifications.models import Notification
from apps.notifications.services import notify
from apps.placements.models import AdvisorAssignment, Placement

from .models import MidTermEvaluation


def create_midterm_evaluation(
    actor,
    *,
    placement_id,
    evaluation_date,
    comments,
    request=None,
) -> MidTermEvaluation:
    """Create an advisor mid-term check-in note for an OFFICIAL placement (A-36)."""
    if getattr(actor, "role", None) != User.Role.ADVISOR:
        raise PermissionDenied("Only the assigned academic advisor can add a mid-term note.")
    advisor = get_profile(actor, "advisor_profile")
    if advisor is None:
        raise PermissionDenied("Your advisor profile is not configured.")
    cleaned_comments = (comments or "").strip()
    if not cleaned_comments:
        raise DRFValidationError({"comments": ["Comments are required."]})

    with transaction.atomic():
        preview = get_object_or_404(Placement.objects.all(), pk=placement_id)
        if not AdvisorAssignment.objects.filter(
            placement_id=preview.pk, advisor_id=advisor.pk
        ).exists():
            raise Http404("No placement matches the given query.")
        if not AdvisorAssignment.objects.filter(
            placement_id=preview.pk, advisor_id=advisor.pk, is_active=True
        ).exists():
            raise PermissionDenied(
                "Only the currently assigned advisor can add a mid-term note."
            )

        placement = (
            Placement.objects.select_for_update(of=("self",))
            .select_related(
                "application__student__user",
                "application__student__program__department",
                "application__position__company",
            )
            .get(pk=placement_id)
        )
        if placement.status != Placement.Status.OFFICIAL:
            raise DRFValidationError(
                {
                    "placement": [
                        "Mid-term notes can only be added while the placement is official "
                        f"(current status: {placement.status})."
                    ]
                }
            )
        today = timezone.localdate()
        if (
            evaluation_date < placement.start_date
            or evaluation_date > placement.end_date
        ):
            raise DRFValidationError(
                {
                    "evaluation_date": [
                        f"Date must fall between {placement.start_date} and "
                        f"{placement.end_date}."
                    ]
                }
            )
        if evaluation_date > today:
            raise DRFValidationError(
                {"evaluation_date": ["Date cannot be in the future."]}
            )

        evaluation = MidTermEvaluation.objects.create(
            placement=placement,
            advisor=advisor,
            evaluation_date=evaluation_date,
            comments=cleaned_comments,
        )
        student = placement.application.student
        record_audit(
            actor=actor,
            action="evaluation.midterm_created",
            entity_type="evaluations.MidTermEvaluation",
            entity_id=evaluation.pk,
            summary=(
                f"Advisor {advisor.user.full_name} recorded a mid-term check-in for "
                f"{student.student_number} on {evaluation_date}."
            ),
            metadata={
                "midterm_evaluation_id": evaluation.pk,
                "placement_id": placement.pk,
                "student_id": student.pk,
                "student_number": student.student_number,
                "advisor_id": advisor.pk,
                "advisor_user_id": advisor.user_id,
                "evaluation_date": evaluation_date.isoformat(),
            },
            request=request,
        )
        notify(
            recipient=student.user,
            category=Notification.Category.EVALUATION,
            title="Mid-term check-in added",
            message=(
                f"{advisor.user.full_name} added a mid-term check-in note dated "
                f"{evaluation_date}: {cleaned_comments}"
            ),
        )
    return evaluation
