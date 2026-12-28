"""Evaluation workflow services (FR-14, FR-16, A-02, A-36..A-38)."""

from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.db.models import Max
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied
from rest_framework.exceptions import ValidationError as DRFValidationError

from apps.accounts.models import Coordinator, User
from apps.accounts.selectors import get_profile
from apps.audit.services import record_audit
from apps.notifications.models import Notification
from apps.notifications.services import notify
from apps.placements.models import AdvisorAssignment, Placement

from .models import EvaluationCriterion, EvaluationScore, MidTermEvaluation, SupervisorEvaluation

# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------


def _require_uil_admin(actor):
    if getattr(actor, "role", None) != User.Role.UIL_ADMIN:
        raise PermissionDenied("Only the UIL Administrator can manage evaluation criteria.")


def _require_supervisor(actor):
    if getattr(actor, "role", None) != User.Role.SUPERVISOR:
        raise PermissionDenied("Only a company supervisor can manage supervisor evaluations.")
    if not getattr(actor, "is_active", False):
        raise PermissionDenied("Only an active company supervisor can manage evaluations.")
    supervisor = get_profile(actor, "supervisor_profile")
    if supervisor is None:
        raise PermissionDenied("Your supervisor profile is not configured.")
    return supervisor


def _audit_value(value):
    if isinstance(value, Decimal):
        return str(value)
    return value


# ---------------------------------------------------------------------------
# Evaluation criteria master data (A-02, A-37)
# ---------------------------------------------------------------------------


def _validate_criterion_data(data, *, instance=None):
    errors = {}
    values = {}

    if instance is None or "code" in data:
        code = str(data.get("code") or "").strip()
        if not code:
            errors["code"] = ["Code may not be blank."]
        else:
            queryset = EvaluationCriterion.objects.filter(code__iexact=code)
            if instance is not None:
                queryset = queryset.exclude(pk=instance.pk)
            if queryset.exists():
                errors["code"] = ["A criterion with this code already exists."]
            values["code"] = code

    if instance is None or "name" in data:
        name = str(data.get("name") or "").strip()
        if not name:
            errors["name"] = ["Name may not be blank."]
        values["name"] = name

    if instance is None or "description" in data:
        values["description"] = str(data.get("description") or "").strip()

    if instance is None or "max_score" in data:
        raw_max = data.get("max_score")
        if raw_max is None:
            errors["max_score"] = ["This field is required."]
        else:
            try:
                max_score = Decimal(str(raw_max))
            except (InvalidOperation, TypeError, ValueError):
                errors["max_score"] = ["Enter a valid number."]
            else:
                if max_score <= 0:
                    errors["max_score"] = ["Max score must be greater than 0."]
                elif instance is not None:
                    highest = instance.scores.aggregate(value=Max("score"))["value"]
                    if highest is not None and max_score < highest:
                        errors["max_score"] = [
                            f"Max score cannot be lower than an existing score ({highest})."
                        ]
                values["max_score"] = max_score

    if instance is None or "display_order" in data:
        raw_order = data.get("display_order", 0)
        if raw_order is None:
            raw_order = 0
        try:
            display_order = int(raw_order)
        except (TypeError, ValueError):
            errors["display_order"] = ["Enter a valid integer."]
        else:
            if display_order < 0:
                errors["display_order"] = ["Display order cannot be negative."]
            values["display_order"] = display_order

    if instance is None or "is_active" in data:
        values["is_active"] = bool(data.get("is_active", True))

    if errors:
        raise DRFValidationError(errors)
    return values


def create_evaluation_criterion(actor, data, request=None) -> EvaluationCriterion:
    _require_uil_admin(actor)
    values = _validate_criterion_data(data)
    with transaction.atomic():
        criterion = EvaluationCriterion.objects.create(**values)
        record_audit(
            actor=actor,
            action="evaluation.criterion_created",
            entity_type="evaluations.EvaluationCriterion",
            entity_id=criterion.pk,
            summary=f"Created evaluation criterion {criterion.code} ({criterion.name}).",
            metadata={
                "criterion_id": criterion.pk,
                "code": criterion.code,
                "name": criterion.name,
                "max_score": str(criterion.max_score),
                "display_order": criterion.display_order,
                "is_active": criterion.is_active,
            },
            request=request,
        )
    return criterion


def update_evaluation_criterion(actor, criterion, data, request=None) -> EvaluationCriterion:
    _require_uil_admin(actor)
    with transaction.atomic():
        locked = EvaluationCriterion.objects.select_for_update(of=("self",)).get(pk=criterion.pk)
        values = _validate_criterion_data(data, instance=locked)
        changes = {}
        for field, new_value in values.items():
            old_value = getattr(locked, field)
            if old_value != new_value:
                changes[field] = {
                    "from": _audit_value(old_value),
                    "to": _audit_value(new_value),
                }
                setattr(locked, field, new_value)
        if not changes:
            return locked
        locked.save(update_fields=[*changes.keys(), "updated_at"])
        record_audit(
            actor=actor,
            action="evaluation.criterion_updated",
            entity_type="evaluations.EvaluationCriterion",
            entity_id=locked.pk,
            summary=f"Updated evaluation criterion {locked.code} ({locked.name}).",
            metadata={"criterion_id": locked.pk, "changes": changes},
            request=request,
        )
    return locked


# ---------------------------------------------------------------------------
# Supervisor evaluation helpers (FR-16, A-38)
# ---------------------------------------------------------------------------


def _placement_for_supervisor(supervisor, placement_id, *, lock=False):
    queryset = Placement.objects.select_related(
        "application__student__user",
        "application__student__program__department",
        "application__position__company",
    )
    if lock:
        queryset = queryset.select_for_update(of=("self",))
    return get_object_or_404(
        queryset,
        pk=placement_id,
        application__position__company_id=supervisor.company_id,
    )


def _locked_owned_evaluation(supervisor, evaluation_id):
    return get_object_or_404(
        SupervisorEvaluation.objects.select_for_update(of=("self",)).select_related(
            "placement__application__student__user",
            "placement__application__student__program__department",
            "placement__application__position__company",
            "supervisor__user",
        ),
        pk=evaluation_id,
        supervisor_id=supervisor.pk,
    )


def _validate_evaluation_date(value, placement):
    if value is None:
        return None
    if value < placement.start_date or value > placement.end_date:
        raise DRFValidationError(
            {
                "evaluation_date": [
                    f"Date must fall between {placement.start_date} and {placement.end_date}."
                ]
            }
        )
    if value > timezone.localdate():
        raise DRFValidationError({"evaluation_date": ["Date cannot be in the future."]})
    return value


def _validate_score_inputs(scores_data):
    """Validate score payload rows and return `{criterion_id: score}`."""
    entries = scores_data or []
    criterion_ids = [row["criterion"] for row in entries]
    if len(criterion_ids) != len(set(criterion_ids)):
        raise DRFValidationError({"scores": ["Each criterion may be scored only once."]})
    criteria = {
        criterion.pk: criterion
        for criterion in EvaluationCriterion.objects.filter(pk__in=criterion_ids)
    }
    missing_ids = [criterion_id for criterion_id in criterion_ids if criterion_id not in criteria]
    if missing_ids:
        raise DRFValidationError(
            {"scores": [f"Criterion {missing_ids[0]} does not exist."]}
        )
    result = {}
    for row in entries:
        criterion = criteria[row["criterion"]]
        if not criterion.is_active:
            raise DRFValidationError(
                {"scores": [f"Criterion '{criterion.code}' is inactive and cannot be scored."]}
            )
        score = row["score"]
        if score < 0 or score > criterion.max_score:
            raise DRFValidationError(
                {
                    "scores": [
                        f"Score for criterion '{criterion.code}' must be between 0 and "
                        f"{criterion.max_score}."
                    ]
                }
            )
        result[criterion.pk] = score
    return result


def _replace_scores(evaluation, score_map):
    evaluation.scores.all().delete()
    if score_map:
        EvaluationScore.objects.bulk_create(
            [
                EvaluationScore(
                    evaluation=evaluation,
                    criterion_id=criterion_id,
                    score=score,
                )
                for criterion_id, score in score_map.items()
            ]
        )


def create_supervisor_evaluation(
    actor,
    *,
    placement_id,
    evaluation_date=None,
    comments="",
    scores=None,
    request=None,
) -> SupervisorEvaluation:
    supervisor = _require_supervisor(actor)
    cleaned_comments = (comments or "").strip()
    with transaction.atomic():
        placement = _placement_for_supervisor(supervisor, placement_id, lock=True)
        if placement.status not in (Placement.Status.OFFICIAL, Placement.Status.COMPLETED):
            raise DRFValidationError(
                {
                    "placement": [
                        "Supervisor evaluations can only be created for official or completed "
                        f"placements (current status: {placement.status})."
                    ]
                }
            )
        if SupervisorEvaluation.objects.filter(placement_id=placement.pk).exists():
            raise DRFValidationError(
                {"placement": ["A supervisor evaluation already exists for this placement."]}
            )
        validated_date = _validate_evaluation_date(evaluation_date, placement)
        score_map = _validate_score_inputs(scores) if scores is not None else {}

        evaluation = SupervisorEvaluation.objects.create(
            placement=placement,
            supervisor=supervisor,
            status=SupervisorEvaluation.Status.DRAFT,
            evaluation_date=validated_date,
            comments=cleaned_comments,
        )
        if scores is not None:
            _replace_scores(evaluation, score_map)

        student = placement.application.student
        company = placement.application.position.company
        record_audit(
            actor=actor,
            action="evaluation.supervisor_draft_created",
            entity_type="evaluations.SupervisorEvaluation",
            entity_id=evaluation.pk,
            summary=(
                f"Supervisor {supervisor.user.full_name} started an evaluation for "
                f"{student.student_number} (placement #{placement.pk})."
            ),
            metadata={
                "evaluation_id": evaluation.pk,
                "placement_id": placement.pk,
                "student_id": student.pk,
                "student_number": student.student_number,
                "supervisor_id": supervisor.pk,
                "supervisor_user_id": supervisor.user_id,
                "company_id": company.pk,
                "company_name": company.name,
                "evaluation_date": (
                    validated_date.isoformat() if validated_date is not None else None
                ),
                "score_count": len(score_map),
            },
            request=request,
        )
    return evaluation


def update_supervisor_evaluation(
    actor,
    evaluation_id,
    *,
    data,
    request=None,
) -> SupervisorEvaluation:
    supervisor = _require_supervisor(actor)
    with transaction.atomic():
        evaluation = _locked_owned_evaluation(supervisor, evaluation_id)
        if evaluation.status != SupervisorEvaluation.Status.DRAFT:
            raise DRFValidationError(
                {"status": ["Submitted evaluations are locked and cannot be changed."]}
            )
        placement = (
            Placement.objects.select_for_update(of=("self",))
            .select_related(
                "application__student__user",
                "application__student__program__department",
                "application__position__company",
            )
            .get(pk=evaluation.placement_id)
        )
        evaluation.placement = placement

        changes = {}
        update_fields = []
        if "evaluation_date" in data:
            new_date = _validate_evaluation_date(data["evaluation_date"], placement)
            if new_date != evaluation.evaluation_date:
                old_date = evaluation.evaluation_date
                changes["evaluation_date"] = {
                    "from": old_date.isoformat() if old_date else None,
                    "to": new_date.isoformat() if new_date else None,
                }
                evaluation.evaluation_date = new_date
                update_fields.append("evaluation_date")
        if "comments" in data:
            new_comments = (data["comments"] or "").strip()
            if new_comments != evaluation.comments:
                changes["comments"] = {
                    "from": evaluation.comments,
                    "to": new_comments,
                }
                evaluation.comments = new_comments
                update_fields.append("comments")

        score_map = None
        if "scores" in data:
            score_map = _validate_score_inputs(data["scores"])
            existing_scores = {
                row.criterion_id: row.score for row in evaluation.scores.all()
            }
            if score_map != existing_scores:
                changes["scores"] = {
                    "from_count": len(existing_scores),
                    "to_count": len(score_map),
                }

        if not changes:
            return evaluation
        scores_changed = score_map is not None and "scores" in changes
        if update_fields or scores_changed:
            evaluation.save(update_fields=[*update_fields, "updated_at"])
        if scores_changed:
            _replace_scores(evaluation, score_map)

        record_audit(
            actor=actor,
            action="evaluation.supervisor_draft_updated",
            entity_type="evaluations.SupervisorEvaluation",
            entity_id=evaluation.pk,
            summary=(
                f"Updated supervisor evaluation draft #{evaluation.pk} for placement "
                f"#{placement.pk}."
            ),
            metadata={
                "evaluation_id": evaluation.pk,
                "placement_id": placement.pk,
                "changed_fields": sorted(changes.keys()),
                "changes": changes,
                "score_count": evaluation.scores.count(),
            },
            request=request,
        )
    return evaluation


def submit_supervisor_evaluation(actor, evaluation_id, request=None) -> SupervisorEvaluation:
    supervisor = _require_supervisor(actor)
    with transaction.atomic():
        evaluation = _locked_owned_evaluation(supervisor, evaluation_id)
        if evaluation.status != SupervisorEvaluation.Status.DRAFT:
            raise DRFValidationError(
                {"status": ["This evaluation has already been submitted."]}
            )
        placement = (
            Placement.objects.select_for_update(of=("self",))
            .select_related(
                "application__student__user",
                "application__student__program__department",
                "application__position__company",
            )
            .get(pk=evaluation.placement_id)
        )
        evaluation.placement = placement

        if evaluation.evaluation_date is None:
            raise DRFValidationError(
                {"evaluation_date": ["An evaluation date is required before submitting."]}
            )
        _validate_evaluation_date(evaluation.evaluation_date, placement)

        active_criteria = list(
            EvaluationCriterion.objects.filter(is_active=True).order_by("display_order", "id")
        )
        if not active_criteria:
            raise DRFValidationError(
                {"scores": ["No active evaluation criteria are configured."]}
            )
        scores = list(
            evaluation.scores.select_related("criterion").order_by(
                "criterion__display_order", "criterion_id", "id"
            )
        )
        score_by_criterion = {row.criterion_id: row for row in scores}
        inactive = [row.criterion for row in scores if not row.criterion.is_active]
        if inactive:
            raise DRFValidationError(
                {
                    "scores": [
                        f"Criterion '{inactive[0].code}' is inactive; update the draft scores "
                        "before submitting."
                    ]
                }
            )
        missing_codes = [
            criterion.code
            for criterion in active_criteria
            if criterion.pk not in score_by_criterion
        ]
        if missing_codes:
            raise DRFValidationError(
                {
                    "scores": [
                        "Scores are required for all active criteria. Missing: "
                        f"{', '.join(missing_codes)}."
                    ]
                }
            )
        for criterion in active_criteria:
            score = score_by_criterion[criterion.pk].score
            if score < 0 or score > criterion.max_score:
                raise DRFValidationError(
                    {
                        "scores": [
                            f"Score for criterion '{criterion.code}' must be between 0 and "
                            f"{criterion.max_score}."
                        ]
                    }
                )

        now = timezone.now()
        evaluation.status = SupervisorEvaluation.Status.SUBMITTED
        evaluation.submitted_at = now
        evaluation.save(update_fields=["status", "submitted_at", "updated_at"])

        student = placement.application.student
        company = placement.application.position.company
        recipients = []
        advisor_assignment = (
            AdvisorAssignment.objects.filter(placement=placement, is_active=True)
            .select_related("advisor__user")
            .first()
        )
        if advisor_assignment is not None and advisor_assignment.advisor.user.is_active:
            recipients.append(advisor_assignment.advisor.user)
        coordinators = (
            Coordinator.objects.filter(
                department_id=student.program.department_id,
                user__is_active=True,
            )
            .select_related("user")
            .order_by("id")
        )
        for coordinator in coordinators:
            recipients.append(coordinator.user)

        message = (
            f"{supervisor.user.full_name} submitted the supervisor evaluation for "
            f"{student.user.full_name} ({student.student_number}) at {company.name} "
            f"(placement #{placement.pk}, evaluation date {evaluation.evaluation_date})."
        )
        notified_user_ids = []
        for recipient in recipients:
            notify(
                recipient=recipient,
                category=Notification.Category.EVALUATION,
                title="Supervisor evaluation submitted",
                message=message,
            )
            notified_user_ids.append(recipient.pk)

        total_score = sum(
            (score_by_criterion[criterion.pk].score for criterion in active_criteria),
            Decimal("0.00"),
        )
        max_total_score = sum(
            (criterion.max_score for criterion in active_criteria),
            Decimal("0.00"),
        )
        record_audit(
            actor=actor,
            action="evaluation.supervisor_submitted",
            entity_type="evaluations.SupervisorEvaluation",
            entity_id=evaluation.pk,
            summary=(
                f"Supervisor {supervisor.user.full_name} submitted the evaluation for "
                f"{student.student_number} (placement #{placement.pk})."
            ),
            metadata={
                "evaluation_id": evaluation.pk,
                "placement_id": placement.pk,
                "student_id": student.pk,
                "student_number": student.student_number,
                "supervisor_id": supervisor.pk,
                "supervisor_user_id": supervisor.user_id,
                "company_id": company.pk,
                "company_name": company.name,
                "evaluation_date": evaluation.evaluation_date.isoformat(),
                "submitted_at": now.isoformat(),
                "scores": {
                    criterion.code: str(score_by_criterion[criterion.pk].score)
                    for criterion in active_criteria
                },
                "total_score": str(total_score),
                "max_total_score": str(max_total_score),
                "notified_user_ids": notified_user_ids,
            },
            request=request,
        )
    return evaluation


# ---------------------------------------------------------------------------
# Mid-term check-in workflow (FR-14, A-36)
# ---------------------------------------------------------------------------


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
