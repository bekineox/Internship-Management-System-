"""Missing supervisor evaluation alerts (A-05, A-41)."""

from io import StringIO

import pytest
from django.core.management import call_command
from django.test import override_settings
from django.utils import timezone

from apps.applications.tests.helpers import logged_in_client, make_student
from apps.audit.models import AuditLog
from apps.evaluations.models import SupervisorEvaluation
from apps.logbooks.tests.helpers import make_advised_placement, make_coordinator
from apps.notifications.models import Notification
from apps.placements.models import Placement


def _new_student(program, index):
    user, _ = make_student(
        program,
        username=f"missing_student_{index}",
        student_number=f"AMU/77{index:02d}/13",
    )
    return user


def missing_notices():
    return Notification.objects.filter(title="Missing supervisor evaluation")


@pytest.mark.django_db
def test_missing_evaluation_alerts_dedupe_grace_and_exclusions(
    student,
    coordinator,
    other_coordinator,
    advisor,
    supervisor,
    company,
    program,
    department,
):
    coordinator_client = logged_in_client("coordinator")
    second_coordinator = make_coordinator(department, "missing_coord_second")
    inactive_coordinator = make_coordinator(department, "missing_coord_inactive")
    from apps.accounts.models import User

    User.objects.filter(pk=inactive_coordinator.pk).update(is_active=False)

    placement1 = make_advised_placement(
        company,
        student,
        coordinator_client,
        days_before=60,
        duration=40,
        title="Past Official",
    )
    p1_id = placement1["placement_id"]

    student2 = _new_student(program, 2)
    placement2 = make_advised_placement(
        company, student2, coordinator_client, days_before=60, duration=40, title="Past Draft"
    )
    p2_id = placement2["placement_id"]
    p2 = Placement.objects.get(pk=p2_id)
    SupervisorEvaluation.objects.create(
        placement=p2,
        supervisor=supervisor.supervisor_profile,
        status=SupervisorEvaluation.Status.DRAFT,
    )
    Placement.objects.filter(pk=p2_id).update(status=Placement.Status.COMPLETED)

    student3 = _new_student(program, 3)
    placement3 = make_advised_placement(
        company, student3, coordinator_client, days_before=60, duration=40, title="Past Submitted"
    )
    p3_id = placement3["placement_id"]
    p3 = Placement.objects.get(pk=p3_id)
    SupervisorEvaluation.objects.create(
        placement=p3,
        supervisor=supervisor.supervisor_profile,
        status=SupervisorEvaluation.Status.SUBMITTED,
        evaluation_date=timezone.localdate(),
        submitted_at=timezone.now(),
    )

    student4 = _new_student(program, 4)
    make_advised_placement(
        company, student4, coordinator_client, days_before=40, duration=40, title="Ends Today"
    )

    student5 = _new_student(program, 5)
    placement5 = make_advised_placement(
        company, student5, coordinator_client, days_before=60, duration=40, title="Cancelled"
    )
    p5_id = placement5["placement_id"]
    Placement.objects.filter(pk=p5_id).update(status=Placement.Status.CANCELLED)

    student6 = _new_student(program, 6)
    placement6 = make_advised_placement(
        company, student6, coordinator_client, days_before=60, duration=40, title="Pending"
    )
    p6_id = placement6["placement_id"]
    Placement.objects.filter(pk=p6_id).update(
        status=Placement.Status.PENDING_ENDORSEMENT
    )

    out = StringIO()
    call_command("check_missing_supervisor_evaluations", stdout=out)
    assert "checked=2 notified_placements=2 duplicates_skipped=0" in out.getvalue()

    expected_keys = {}
    for placement_id, student_user in ((p1_id, student), (p2_id, student2)):
        placement = Placement.objects.get(pk=placement_id)
        key = (
            f"missing-supervisor-evaluation-p{placement_id}-"
            f"e{placement.end_date.isoformat()}"
        )
        expected_keys[placement_id] = key
        notices = list(Notification.objects.filter(dedupe_key=key))
        assert len(notices) == 2
        assert {notice.recipient_id for notice in notices} == {
            coordinator.pk,
            second_coordinator.pk,
        }
        for notice in notices:
            assert notice.category == Notification.Category.EVALUATION
            assert notice.title == "Missing supervisor evaluation"
            assert student_user.student_profile.student_number in notice.message
            assert company.name in notice.message
            assert placement.end_date.isoformat() in notice.message
    assert missing_notices().count() == 4
    assert not missing_notices().filter(
        recipient_id__in=[
            inactive_coordinator.pk,
            other_coordinator.pk,
            advisor.pk,
            supervisor.pk,
            student.pk,
        ]
    ).exists()
    assert missing_notices().filter(recipient=second_coordinator).count() == 2

    audits = list(AuditLog.objects.filter(action="evaluation.missing_alert_sent"))
    assert len(audits) == 2
    assert {audit.actor_id for audit in audits} == {None}
    assert {audit.actor_role for audit in audits} == {"SYSTEM"}
    assert {audit.entity_type for audit in audits} == {"placements.Placement"}
    assert {audit.entity_id for audit in audits} == {str(p1_id), str(p2_id)}
    for audit in audits:
        assert audit.metadata["grace_days"] == 0
        assert set(audit.metadata["coordinator_user_ids"]) == {
            coordinator.pk,
            second_coordinator.pk,
        }
    assert Placement.objects.get(pk=p1_id).status == Placement.Status.OFFICIAL
    assert Placement.objects.get(pk=p2_id).status == Placement.Status.COMPLETED
    assert SupervisorEvaluation.objects.count() == 2

    # Re-run is idempotent: no duplicate notifications or audits.
    out = StringIO()
    call_command("check_missing_supervisor_evaluations", stdout=out)
    assert "checked=2 notified_placements=0 duplicates_skipped=4" in out.getvalue()
    assert missing_notices().count() == 4
    assert AuditLog.objects.filter(action="evaluation.missing_alert_sent").count() == 2

    # A newly added coordinator is notified per placement without resetting existing alerts.
    third = make_coordinator(department, "missing_coord_third")
    out = StringIO()
    call_command("check_missing_supervisor_evaluations", stdout=out)
    assert "checked=2 notified_placements=2 duplicates_skipped=4" in out.getvalue()
    assert missing_notices().count() == 6
    third_keys = set(
        missing_notices().filter(recipient=third).values_list(
            "dedupe_key", flat=True
        )
    )
    assert third_keys == {expected_keys[p1_id], expected_keys[p2_id]}
    audits = AuditLog.objects.filter(action="evaluation.missing_alert_sent").order_by("id")
    assert audits.count() == 4
    latest = audits.last()
    assert latest.metadata["coordinator_user_ids"] == [third.pk]


@pytest.mark.django_db
def test_missing_evaluation_alerts_respect_grace_days(
    coordinator,
    supervisor,
    company,
    program,
    department,
):
    coordinator_client = logged_in_client("coordinator")
    placements = {}
    for index, (days_before, label) in enumerate(
        ((43, "ended_3"), (45, "ended_5"), (46, "ended_6")), start=1
    ):
        student_user = _new_student(program, 20 + index)
        created = make_advised_placement(
            company,
            student_user,
            coordinator_client,
            days_before=days_before,
            duration=40,
            title=label,
        )
        placements[label] = created["placement_id"]

    with override_settings(SUPERVISOR_EVALUATION_GRACE_DAYS=5):
        out = StringIO()
        call_command("check_missing_supervisor_evaluations", stdout=out)
    assert "checked=1 notified_placements=1 duplicates_skipped=0" in out.getvalue()
    only_placement = Placement.objects.get(pk=placements["ended_6"])
    key = (
        f"missing-supervisor-evaluation-p{only_placement.pk}-"
        f"e{only_placement.end_date.isoformat()}"
    )
    notice = missing_notices().get(dedupe_key=key)
    assert notice.recipient_id == coordinator.pk
    assert missing_notices().count() == 1
    audit = AuditLog.objects.get(action="evaluation.missing_alert_sent")
    assert audit.metadata["grace_days"] == 5
    assert audit.metadata["placement_id"] == only_placement.pk

    # Negative grace days are clamped to zero (all three past deadlines now eligible;
    # the already-notified placement is deduplicated).
    with override_settings(SUPERVISOR_EVALUATION_GRACE_DAYS=-3):
        out = StringIO()
        call_command("check_missing_supervisor_evaluations", stdout=out)
    assert "checked=3 notified_placements=2 duplicates_skipped=1" in out.getvalue()
    assert missing_notices().count() == 3
    assert AuditLog.objects.filter(action="evaluation.missing_alert_sent").count() == 3
    assert Placement.objects.filter(pk__in=placements.values()).count() == 3
    assert SupervisorEvaluation.objects.count() == 0
