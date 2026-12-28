"""Idempotently create explicitly labelled placeholder evaluation criteria (A-02, A-37)."""

from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import transaction

from apps.audit.services import record_audit
from apps.evaluations.models import EvaluationCriterion

DEMO_CRITERIA = [
    (
        "PLACEHOLDER_QUALITY",
        "[PLACEHOLDER] Quality of work",
        "Sample placeholder criterion pending AMU/FCSE stakeholder validation (A-02).",
        Decimal("20.00"),
        10,
    ),
    (
        "PLACEHOLDER_TECHNICAL",
        "[PLACEHOLDER] Technical skills",
        "Sample placeholder criterion pending AMU/FCSE stakeholder validation (A-02).",
        Decimal("20.00"),
        20,
    ),
    (
        "PLACEHOLDER_DISCIPLINE",
        "[PLACEHOLDER] Discipline and punctuality",
        "Sample placeholder criterion pending AMU/FCSE stakeholder validation (A-02).",
        Decimal("20.00"),
        30,
    ),
    (
        "PLACEHOLDER_LEARNING",
        "[PLACEHOLDER] Learning and initiative",
        "Sample placeholder criterion pending AMU/FCSE stakeholder validation (A-02).",
        Decimal("20.00"),
        40,
    ),
    (
        "PLACEHOLDER_COMMUNICATION",
        "[PLACEHOLDER] Communication and teamwork",
        "Sample placeholder criterion pending AMU/FCSE stakeholder validation (A-02).",
        Decimal("20.00"),
        50,
    ),
]


class Command(BaseCommand):
    help = (
        "Create sample placeholder evaluation criteria labelled [PLACEHOLDER] when missing. "
        "Existing criteria are never overwritten."
    )

    def handle(self, *args, **options):
        created_count = 0
        existing_count = 0
        with transaction.atomic():
            for code, name, description, max_score, display_order in DEMO_CRITERIA:
                criterion = EvaluationCriterion.objects.filter(code__iexact=code).first()
                if criterion is None:
                    criterion = EvaluationCriterion.objects.create(
                        code=code,
                        name=name,
                        description=description,
                        max_score=max_score,
                        display_order=display_order,
                        is_active=True,
                    )
                    created_count += 1
                    record_audit(
                        actor=None,
                        actor_role="SYSTEM",
                        action="evaluation.criterion_seeded",
                        entity_type="evaluations.EvaluationCriterion",
                        entity_id=criterion.pk,
                        summary=f"Seeded placeholder evaluation criterion {criterion.code}.",
                        metadata={
                            "criterion_id": criterion.pk,
                            "code": criterion.code,
                            "placeholder": True,
                        },
                    )
                else:
                    existing_count += 1
        self.stdout.write(
            f"Created {created_count} placeholder criteria; {existing_count} already existed."
        )
