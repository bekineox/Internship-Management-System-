"""Supervisor evaluation criteria/forms: model constraints, validation, workflow,
visibility and missing-evaluation alerts (FR-16, A-02, A-05, A-37..A-41)."""

from datetime import datetime, timedelta
from decimal import Decimal
from io import StringIO

import pytest
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import Supervisor, User
from apps.applications.tests.helpers import logged_in_client, make_student
from apps.audit.models import AuditLog
from apps.evaluations.models import (
    EvaluationCriterion,
    EvaluationScore,
    SupervisorEvaluation,
)
from apps.logbooks.tests.helpers import (
    assign_advisor,
    make_advised_placement,
    make_advisor,
    make_coordinator,
)
from apps.notifications.models import Notification
from apps.placements.models import Placement
from conftest import TEST_PASSWORD


def make_criterion(
    *,
    code="COMM",
    name="Communication",
    description="",
    max_score="20.00",
    display_order=0,
    is_active=True,
):
    return EvaluationCriterion.objects.create(
        code=code,
        name=name,
        description=description,
        max_score=Decimal(str(max_score)),
        display_order=display_order,
        is_active=is_active,
    )


def make_supervisor(company, username):
    user = User.objects.create_user(
        username=username,
        email=f"{username}@amu.edu.et",
        password=TEST_PASSWORD,
        full_name=f"Supervisor {username}",
        role=User.Role.SUPERVISOR,
        must_change_password=False,
    )
    Supervisor.objects.create(user=user, company=company, job_title="Team Lead")
    return user


def create_eval(client, placement_id, **payload):
    body = {"placement": placement_id}
    body.update(payload)
    return client.post("/api/supervisor-evaluations/", body, format="json")


def patch_eval(client, evaluation_id, **payload):
    return client.patch(
        f"/api/supervisor-evaluations/{evaluation_id}/", payload, format="json"
    )


@pytest.mark.django_db
def test_evaluation_models_constraints(
    student, coordinator, advisor, supervisor, company
):
    coordinator_client = logged_in_client("coordinator")
    created = make_advised_placement(
        company, student, coordinator_client, advisor_user=advisor
    )
    placement = Placement.objects.get(pk=created["placement_id"])

    with pytest.raises(IntegrityError), transaction.atomic():
        EvaluationCriterion.objects.create(
            code="ZERO", name="Zero", max_score=Decimal("0.00")
        )
    with pytest.raises(IntegrityError), transaction.atomic():
        EvaluationCriterion.objects.create(
            code="NEGORDER", name="Negative", max_score=Decimal("5.00"), display_order=-1
        )

    comm = make_criterion(code="COMM", name="Communication", max_score="20.00")
    with pytest.raises(IntegrityError), transaction.atomic():
        EvaluationCriterion.objects.create(
            code="COMM", name="Duplicate", max_score=Decimal("10.00")
        )

    draft = SupervisorEvaluation.objects.create(
        placement=placement,
        supervisor=supervisor.supervisor_profile,
    )
    with pytest.raises(IntegrityError), transaction.atomic():
        SupervisorEvaluation.objects.create(
            placement=placement,
            supervisor=supervisor.supervisor_profile,
        )
    with pytest.raises(IntegrityError), transaction.atomic():
        SupervisorEvaluation.objects.filter(pk=draft.pk).update(status="BOGUS")
    with pytest.raises(IntegrityError), transaction.atomic():
        SupervisorEvaluation.objects.filter(pk=draft.pk).update(
            status=SupervisorEvaluation.Status.SUBMITTED
        )
    with pytest.raises(IntegrityError), transaction.atomic():
        SupervisorEvaluation.objects.filter(pk=draft.pk).update(
            status=SupervisorEvaluation.Status.DRAFT, submitted_at=timezone.now()
        )

    score = EvaluationScore.objects.create(
        evaluation=draft, criterion=comm, score=Decimal("12.50")
    )
    with pytest.raises(IntegrityError), transaction.atomic():
        EvaluationScore.objects.create(
            evaluation=draft, criterion=comm, score=Decimal("13.00")
        )
    other = make_criterion(code="TECH", name="Technical", max_score="20.00")
    with pytest.raises(IntegrityError), transaction.atomic():
        EvaluationScore.objects.create(evaluation=draft, criterion=other, score=Decimal("-0.01"))
    with pytest.raises(IntegrityError), transaction.atomic():
        EvaluationScore.objects.filter(pk=score.pk).update(score=Decimal("-1.00"))

    SupervisorEvaluation.objects.filter(pk=draft.pk).update(
        status=SupervisorEvaluation.Status.SUBMITTED,
        submitted_at=timezone.now(),
        evaluation_date=timezone.localdate(),
    )
    draft.refresh_from_db()
    assert draft.status == SupervisorEvaluation.Status.SUBMITTED
    assert draft.evaluation_date == timezone.localdate()


@pytest.mark.django_db
def test_evaluation_criteria_api_permissions_validation_audit_and_seed(
    student, coordinator, advisor, supervisor, company, uil_admin
):
    list_url = "/api/evaluation-criteria/"
    admin_client = logged_in_client("uil_admin")
    valid_payload = {
        "code": "COMM",
        "name": "Communication",
        "description": "Writing and speaking",
        "max_score": "20.00",
        "display_order": 2,
    }

    assert APIClient().get(list_url).status_code == 403
    assert APIClient().post(list_url, valid_payload, format="json").status_code == 403
    assert logged_in_client("student").get(list_url).status_code == 403
    for username in ("student", "coordinator", "advisor", "supervisor"):
        response = logged_in_client(username).post(list_url, valid_payload, format="json")
        assert response.status_code == 403, username
    assert EvaluationCriterion.objects.count() == 0
    assert AuditLog.objects.filter(action="evaluation.criterion_created").count() == 0

    response = admin_client.post(
        list_url,
        {
            "code": " COMMUNICATION ",
            "name": " Communication Skills ",
            "description": " Writing and speaking ",
            "max_score": "20.00",
            "display_order": 2,
        },
        format="json",
    )
    assert response.status_code == 201, response.content
    comm = response.json()
    assert comm["code"] == "COMMUNICATION"
    assert comm["name"] == "Communication Skills"
    assert comm["description"] == "Writing and speaking"
    assert comm["max_score"] == "20.00"
    assert comm["display_order"] == 2
    assert comm["is_active"] is True
    audit = AuditLog.objects.get(
        action="evaluation.criterion_created", entity_id=str(comm["id"])
    )
    assert audit.actor_id == uil_admin.pk
    assert audit.metadata["code"] == "COMMUNICATION"
    assert audit.metadata["max_score"] == "20.00"

    response = admin_client.post(
        list_url,
        {"code": "TECH", "name": "Technical Skills", "max_score": "20.00", "display_order": 1},
        format="json",
    )
    assert response.status_code == 201, response.content
    tech = response.json()
    assert tech["description"] == ""
    assert tech["is_active"] is True
    response = admin_client.post(
        list_url,
        {"code": "LEGACY", "name": "Legacy Criterion", "max_score": "5.00"},
        format="json",
    )
    assert response.status_code == 201, response.content
    legacy = response.json()
    assert legacy["display_order"] == 0

    invalid_payloads = [
        ({"code": "communication", "name": "Dup", "max_score": "5.00"}, "code"),
        ({"code": "   ", "name": "Blank code", "max_score": "5.00"}, "code"),
        ({"code": "BLANKNAME", "name": "   ", "max_score": "5.00"}, "name"),
        ({"code": "ZERO", "name": "Zero", "max_score": "0.00"}, "max_score"),
        ({"code": "NEG", "name": "Negative", "max_score": "-5.00"}, "max_score"),
        ({"code": "BAD", "name": "Bad", "max_score": "abc"}, "max_score"),
        (
            {"code": "NEGORDER", "name": "Order", "max_score": "5.00", "display_order": -1},
            "display_order",
        ),
    ]
    for payload, field in invalid_payloads:
        response = admin_client.post(list_url, payload, format="json")
        assert response.status_code == 400, (payload, response.content)
        assert field in response.json(), (payload, response.content)
    assert EvaluationCriterion.objects.count() == 3
    assert AuditLog.objects.filter(action="evaluation.criterion_created").count() == 3

    # Read access: non-students list/detail; students denied.
    for username in ("coordinator", "advisor", "supervisor", "uil_admin"):
        client = logged_in_client(username)
        response = client.get(list_url)
        assert response.status_code == 200, username
        assert [row["id"] for row in response.json()["results"]] == [
            legacy["id"],
            tech["id"],
            comm["id"],
        ]
        assert client.get(f"{list_url}{comm['id']}/").status_code == 200
    student_client = logged_in_client("student")
    assert student_client.get(list_url).status_code == 403
    assert student_client.get(f"{list_url}{comm['id']}/").status_code == 403
    assert logged_in_client("coordinator").get(f"{list_url}99999/").status_code == 404

    # Filters.
    def ids(client, query=""):
        response = client.get(f"{list_url}?{query}" if query else list_url)
        assert response.status_code == 200, response.content
        return [row["id"] for row in response.json()["results"]]

    assert ids(admin_client, "is_active=true") == [
        legacy["id"],
        tech["id"],
        comm["id"],
    ]
    assert ids(admin_client, "search=writing") == [comm["id"]]
    assert ids(admin_client, "search=technical") == [tech["id"]]
    response = admin_client.get(f"{list_url}?is_active=nope")
    assert response.status_code == 400
    assert "is_active" in response.json()

    # PATCH: UIL Admin only, audited changes, no-op produces no audit.
    for username in ("student", "coordinator", "advisor", "supervisor"):
        response = logged_in_client(username).patch(
            f"{list_url}{comm['id']}/", {"name": "Hacked"}, format="json"
        )
        assert response.status_code == 403, username
    response = admin_client.patch(f"{list_url}99999/", {"name": "Missing"}, format="json")
    assert response.status_code == 404
    response = admin_client.patch(
        f"{list_url}{comm['id']}/",
        {"name": "Communication", "description": "Writing"},
        format="json",
    )
    assert response.status_code == 200, response.content
    assert response.json()["name"] == "Communication"
    assert response.json()["description"] == "Writing"
    patch_audit = AuditLog.objects.filter(
        action="evaluation.criterion_updated", entity_id=str(comm["id"])
    ).latest("id")
    assert patch_audit.actor_id == uil_admin.pk
    assert "name" in patch_audit.metadata["changes"]
    assert "description" in patch_audit.metadata["changes"]
    updated_audits = patch_audit.id
    response = admin_client.patch(
        f"{list_url}{comm['id']}/",
        {"name": "Communication", "description": "Writing"},
        format="json",
    )
    assert response.status_code == 200
    assert (
        AuditLog.objects.filter(
            action="evaluation.criterion_updated", entity_id=str(comm["id"])
        ).count()
        == 1
    )
    assert (
        AuditLog.objects.filter(
            action="evaluation.criterion_updated", entity_id=str(comm["id"])
        )
        .latest("id")
        .id
        == updated_audits
    )

    response = admin_client.patch(
        f"{list_url}{tech['id']}/", {"is_active": False}, format="json"
    )
    assert response.status_code == 200
    assert response.json()["is_active"] is False
    assert ids(admin_client, "is_active=false") == [tech["id"]]
    assert ids(admin_client, "is_active=true") == [legacy["id"], comm["id"]]

    # Duplicate code case-insensitive and max_score below a recorded score rejected.
    response = admin_client.patch(
        f"{list_url}{tech['id']}/", {"code": "communication"}, format="json"
    )
    assert response.status_code == 400
    assert "code" in response.json()

    coordinator_client = logged_in_client("coordinator")
    created = make_advised_placement(
        company, student, coordinator_client, advisor_user=advisor
    )
    placement = Placement.objects.get(pk=created["placement_id"])
    evaluation = SupervisorEvaluation.objects.create(
        placement=placement,
        supervisor=supervisor.supervisor_profile,
        evaluation_date=timezone.localdate(),
    )
    EvaluationScore.objects.create(
        evaluation=evaluation,
        criterion=EvaluationCriterion.objects.get(pk=comm["id"]),
        score=Decimal("15.00"),
    )
    response = admin_client.patch(
        f"{list_url}{comm['id']}/", {"max_score": "10.00"}, format="json"
    )
    assert response.status_code == 400
    assert "max_score" in response.json()
    response = admin_client.patch(
        f"{list_url}{comm['id']}/", {"max_score": "15.00"}, format="json"
    )
    assert response.status_code == 200, response.content
    assert response.json()["max_score"] == "15.00"

    assert admin_client.put(f"{list_url}{comm['id']}/", {}, format="json").status_code == 405
    assert admin_client.delete(f"{list_url}{comm['id']}/").status_code == 405

    # Idempotent placeholder seed command never overwrites existing criteria, even
    # when an existing code differs only by letter case.
    existing_lower = EvaluationCriterion.objects.create(
        code="placeholder_quality",
        name="[PLACEHOLDER] Existing quality",
        max_score=Decimal("25.00"),
        display_order=7,
    )
    before = AuditLog.objects.filter(action="evaluation.criterion_seeded").count()
    out = StringIO()
    call_command("seed_demo_criteria", stdout=out)
    seeded = list(EvaluationCriterion.objects.filter(name__startswith="[PLACEHOLDER]"))
    assert len(seeded) == 5
    assert all("placeholder" in row.code.lower() for row in seeded)
    assert all(
        row.max_score
        == (Decimal("25.00") if row.pk == existing_lower.pk else Decimal("20.00"))
        for row in seeded
    )
    assert (
        AuditLog.objects.filter(action="evaluation.criterion_seeded").count() == before + 4
    )
    first = seeded[0]
    first.name = "Customized placeholder"
    first.save(update_fields=["name"])
    response = admin_client.post(
        "/api/evaluation-criteria/",
        {"code": "CUSTOM", "name": "Custom", "max_score": "10.00"},
        format="json",
    )
    assert response.status_code == 201
    count_before = EvaluationCriterion.objects.count()
    out = StringIO()
    call_command("seed_demo_criteria", stdout=out)
    assert EvaluationCriterion.objects.count() == count_before
    assert "Created 0 placeholder criteria" in out.getvalue()
    assert EvaluationCriterion.objects.get(pk=first.pk).name == "Customized placeholder"
    assert EvaluationCriterion.objects.get(pk=existing_lower.pk).max_score == Decimal("25.00")
    assert (
        AuditLog.objects.filter(action="evaluation.criterion_seeded").count() == before + 4
    )


@pytest.mark.django_db
def test_supervisor_evaluation_draft_validation_update_and_audit(
    student, coordinator, advisor, supervisor, other_supervisor, uil_admin, company
):
    coordinator_client = logged_in_client("coordinator")
    created = make_advised_placement(
        company, student, coordinator_client, advisor_user=advisor
    )
    placement_id = created["placement_id"]
    placement = Placement.objects.get(pk=placement_id)
    today = timezone.localdate()
    comm = make_criterion(code="COMM", name="Communication", max_score="20.00", display_order=2)
    tech = make_criterion(code="TECH", name="Technical", max_score="20.00", display_order=1)
    inactive = make_criterion(
        code="OLD", name="Inactive", max_score="10.00", display_order=3, is_active=False
    )
    make_supervisor(company, "same_company_supervisor")
    supervisor_client = logged_in_client("supervisor")
    same_company_client = logged_in_client("same_company_supervisor")
    base_scores = [{"criterion": comm.id, "score": "18.50"}]

    # Create permissions/scope.
    payload = {"placement": placement_id, "scores": base_scores}
    assert APIClient().post(
        "/api/supervisor-evaluations/", payload, format="json"
    ).status_code == 403
    for username in ("student", "coordinator", "advisor", "uil_admin"):
        response = logged_in_client(username).post(
            "/api/supervisor-evaluations/", payload, format="json"
        )
        assert response.status_code == 403, username
    assert create_eval(logged_in_client("other_supervisor"), placement_id).status_code == 404
    assert create_eval(supervisor_client, 99999).status_code == 404

    # Placement must be OFFICIAL or COMPLETED.
    Placement.objects.filter(pk=placement_id).update(
        status=Placement.Status.PENDING_ENDORSEMENT
    )
    response = create_eval(supervisor_client, placement_id)
    assert response.status_code == 400
    assert "placement" in response.json()
    Placement.objects.filter(pk=placement_id).update(status=Placement.Status.OFFICIAL)

    # Field validation on create.
    invalid_create = [
        ({"placement": "abc"}, "placement"),
        ({"placement": placement_id, "evaluation_date": "not-a-date"}, "evaluation_date"),
        (
            {"placement": placement_id, "evaluation_date": (today + timedelta(days=1)).isoformat()},
            "evaluation_date",
        ),
        (
            {
                "placement": placement_id,
                "evaluation_date": (placement.start_date - timedelta(days=1)).isoformat(),
            },
            "evaluation_date",
        ),
        (
            {
                "placement": placement_id,
                "evaluation_date": (placement.end_date + timedelta(days=1)).isoformat(),
            },
            "evaluation_date",
        ),
        (
            {
                "placement": placement_id,
                "scores": [
                    {"criterion": comm.id, "score": "10.00"},
                    {"criterion": comm.id, "score": "11.00"},
                ],
            },
            "scores",
        ),
        (
            {"placement": placement_id, "scores": [{"criterion": 99999, "score": "10.00"}]},
            "scores",
        ),
        (
            {"placement": placement_id, "scores": [{"criterion": inactive.id, "score": "5.00"}]},
            "scores",
        ),
        (
            {"placement": placement_id, "scores": [{"criterion": comm.id, "score": "-1.00"}]},
            "scores",
        ),
        (
            {"placement": placement_id, "scores": [{"criterion": comm.id, "score": "20.01"}]},
            "scores",
        ),
        (
            {"placement": placement_id, "scores": [{"criterion": comm.id, "score": "abc"}]},
            "scores",
        ),
    ]
    for body, field in invalid_create:
        response = supervisor_client.post(
            "/api/supervisor-evaluations/", body, format="json"
        )
        assert response.status_code == 400, (body, response.content)
        assert field in response.json(), (body, response.content)
    assert SupervisorEvaluation.objects.count() == 0
    assert AuditLog.objects.filter(
        action="evaluation.supervisor_draft_created"
    ).count() == 0

    # Valid partial draft, date/comment trimming, audit and no notification.
    response = create_eval(
        supervisor_client,
        placement_id,
        evaluation_date=today.isoformat(),
        comments="  Good progress  ",
        scores=base_scores,
    )
    assert response.status_code == 201, response.content
    body = response.json()
    evaluation_id = body["id"]
    assert body["placement"] == placement_id
    assert body["supervisor"] == supervisor.supervisor_profile.pk
    assert body["supervisor_name"] == supervisor.full_name
    assert body["student_number"] == student.student_profile.student_number
    assert body["student_name"] == student.full_name
    assert body["company_name"] == company.name
    assert body["status"] == SupervisorEvaluation.Status.DRAFT
    assert body["evaluation_date"] == today.isoformat()
    assert body["comments"] == "Good progress"
    assert body["submitted_at"] is None
    assert len(body["scores"]) == 1
    assert body["scores"][0]["criterion"] == comm.id
    assert body["scores"][0]["criterion_code"] == "COMM"
    assert body["scores"][0]["criterion_name"] == "Communication"
    assert body["scores"][0]["criterion_max_score"] == "20.00"
    assert body["scores"][0]["score"] == "18.50"
    create_audit = AuditLog.objects.get(
        action="evaluation.supervisor_draft_created", entity_id=str(evaluation_id)
    )
    assert create_audit.actor_id == supervisor.pk
    assert create_audit.metadata["score_count"] == 1
    assert create_audit.metadata["placement_id"] == placement_id
    assert not Notification.objects.filter(
        category=Notification.Category.EVALUATION
    ).exists()

    # One evaluation per placement.
    response = create_eval(supervisor_client, placement_id)
    assert response.status_code == 400
    assert "placement" in response.json()
    assert SupervisorEvaluation.objects.count() == 1

    edit_url = f"/api/supervisor-evaluations/{evaluation_id}/"
    for username in ("student", "coordinator", "advisor", "uil_admin"):
        response = logged_in_client(username).patch(
            edit_url, {"comments": "Nope"}, format="json"
        )
        assert response.status_code == 403, username
    assert APIClient().patch(edit_url, {"comments": "Nope"}, format="json").status_code == 403
    assert patch_eval(logged_in_client("other_supervisor"), evaluation_id).status_code == 404
    assert patch_eval(same_company_client, evaluation_id).status_code == 404
    assert patch_eval(supervisor_client, 99999).status_code == 404

    for body, field in (
        ({"evaluation_date": (today + timedelta(days=1)).isoformat()}, "evaluation_date"),
        ({"scores": [{"criterion": inactive.id, "score": "1.00"}]}, "scores"),
        ({"scores": [{"criterion": comm.id, "score": "20.01"}]}, "scores"),
        (
            {
                "scores": [
                    {"criterion": comm.id, "score": "1.00"},
                    {"criterion": comm.id, "score": "2.00"},
                ]
            },
            "scores",
        ),
    ):
        response = patch_eval(supervisor_client, evaluation_id, **body)
        assert response.status_code == 400, (body, response.content)
        assert field in response.json(), (body, response.content)

    # No-op patch returns 200 without an audit row.
    response = patch_eval(
        supervisor_client,
        evaluation_id,
        comments="Good progress",
        scores=base_scores,
    )
    assert response.status_code == 200
    assert AuditLog.objects.filter(
        action="evaluation.supervisor_draft_updated"
    ).count() == 0

    # Valid patch replaces all scores and orders them by criterion display order.
    response = patch_eval(
        supervisor_client,
        evaluation_id,
        evaluation_date=(today - timedelta(days=1)).isoformat(),
        comments="  Updated comments  ",
        scores=[
            {"criterion": comm.id, "score": "19.25"},
            {"criterion": tech.id, "score": "18.00"},
        ],
    )
    assert response.status_code == 200, response.content
    body = response.json()
    assert body["comments"] == "Updated comments"
    assert body["evaluation_date"] == (today - timedelta(days=1)).isoformat()
    assert [row["criterion_code"] for row in body["scores"]] == ["TECH", "COMM"]
    assert [row["score"] for row in body["scores"]] == ["18.00", "19.25"]
    update_audit = AuditLog.objects.filter(
        action="evaluation.supervisor_draft_updated", entity_id=str(evaluation_id)
    ).latest("id")
    assert update_audit.actor_id == supervisor.pk
    assert set(update_audit.metadata["changed_fields"]) == {
        "comments",
        "evaluation_date",
        "scores",
    }
    assert update_audit.metadata["score_count"] == 2

    # Empty/null date can be stored in draft; submit will require it.
    response = patch_eval(supervisor_client, evaluation_id, evaluation_date=None)
    assert response.status_code == 200
    assert response.json()["evaluation_date"] is None

    assert supervisor_client.put(edit_url, {}, format="json").status_code == 405
    assert supervisor_client.delete(edit_url).status_code == 405

    # Students, advisors, coordinators only see submitted forms; other supervisors
    # (even in the same company) see nothing; owner sees draft.
    response = supervisor_client.get("/api/supervisor-evaluations/")
    assert response.status_code == 200
    assert [row["id"] for row in response.json()["results"]] == [evaluation_id]
    assert supervisor_client.get(edit_url).status_code == 200
    assert same_company_client.get(edit_url).status_code == 404
    assert same_company_client.get("/api/supervisor-evaluations/").json()["results"] == []
    for username in ("student", "coordinator", "advisor", "uil_admin"):
        client = logged_in_client(username)
        assert client.get("/api/supervisor-evaluations/").json()["results"] == [], username
        assert client.get(edit_url).status_code == 404, username


@pytest.mark.django_db
def test_supervisor_evaluation_submit_notifications_and_locking(
    student, coordinator, advisor, supervisor, other_supervisor, uil_admin, company
):
    coordinator_client = logged_in_client("coordinator")
    created = make_advised_placement(
        company, student, coordinator_client, advisor_user=advisor
    )
    placement_id = created["placement_id"]
    comm = make_criterion(code="COMM", name="Communication", max_score="20.00")
    tech = make_criterion(code="TECH", name="Technical", max_score="20.00")
    inactive = make_criterion(
        code="OLD", name="Inactive", max_score="10.00", is_active=False
    )
    supervisor_client = logged_in_client("supervisor")
    today = timezone.localdate()

    # Missing evaluation_date blocks submit.
    draft = create_eval(supervisor_client, placement_id)
    assert draft.status_code == 201, draft.content
    evaluation_id = draft.json()["id"]
    response = supervisor_client.post(
        f"/api/supervisor-evaluations/{evaluation_id}/submit/", {}, format="json"
    )
    assert response.status_code == 400
    assert "evaluation_date" in response.json()
    assert SupervisorEvaluation.objects.get(pk=evaluation_id).status == "DRAFT"

    # Non-owner and non-supervisor cannot submit.
    for username in ("student", "coordinator", "advisor", "uil_admin"):
        response = logged_in_client(username).post(
            f"/api/supervisor-evaluations/{evaluation_id}/submit/", {}, format="json"
        )
        assert response.status_code == 403, username
    assert (
        logged_in_client("other_supervisor")
        .post(f"/api/supervisor-evaluations/{evaluation_id}/submit/", {}, format="json")
        .status_code
        == 404
    )
    assert (
        supervisor_client.post(
            "/api/supervisor-evaluations/99999/submit/", {}, format="json"
        ).status_code
        == 404
    )

    # Date set but active criteria missing one score.
    assert patch_eval(
        supervisor_client,
        evaluation_id,
        evaluation_date=today.isoformat(),
        scores=[{"criterion": comm.id, "score": "19.00"}],
    ).status_code == 200
    response = supervisor_client.post(
        f"/api/supervisor-evaluations/{evaluation_id}/submit/", {}, format="json"
    )
    assert response.status_code == 400
    assert "scores" in response.json()
    assert "TECH" in str(response.json()["scores"])

    # Score on an inactive criterion blocks submit.
    assert patch_eval(
        supervisor_client,
        evaluation_id,
        scores=[
            {"criterion": comm.id, "score": "19.00"},
            {"criterion": tech.id, "score": "18.00"},
        ],
    ).status_code == 200
    evaluation = SupervisorEvaluation.objects.get(pk=evaluation_id)
    stale_score = EvaluationScore.objects.create(
        evaluation=evaluation, criterion=inactive, score=Decimal("5.00")
    )
    response = supervisor_client.post(
        f"/api/supervisor-evaluations/{evaluation_id}/submit/", {}, format="json"
    )
    assert response.status_code == 400
    assert "scores" in response.json()
    assert "OLD" in str(response.json()["scores"])
    stale_score.delete()

    # Add an active second coordinator and an inactive coordinator.
    second_coordinator = make_coordinator(coordinator.coordinator_profile.department, "coord2")
    inactive_coordinator = make_coordinator(
        coordinator.coordinator_profile.department, "coord_inactive"
    )
    User.objects.filter(pk=inactive_coordinator.pk).update(is_active=False)

    response = supervisor_client.post(
        f"/api/supervisor-evaluations/{evaluation_id}/submit/", {}, format="json"
    )
    assert response.status_code == 200, response.content
    body = response.json()
    assert body["status"] == SupervisorEvaluation.Status.SUBMITTED
    assert body["submitted_at"] is not None
    assert [row["criterion_code"] for row in body["scores"]] == ["COMM", "TECH"]
    assert [row["score"] for row in body["scores"]] == ["19.00", "18.00"]
    submitted_at = body["submitted_at"]

    audit = AuditLog.objects.get(
        action="evaluation.supervisor_submitted", entity_id=str(evaluation_id)
    )
    assert audit.actor_id == supervisor.pk
    assert audit.metadata["scores"] == {"COMM": "19.00", "TECH": "18.00"}
    assert audit.metadata["total_score"] == "37.00"
    assert audit.metadata["max_total_score"] == "40.00"
    assert audit.metadata["notified_user_ids"] == [
        advisor.pk,
        coordinator.pk,
        second_coordinator.pk,
    ]

    notices = Notification.objects.filter(category=Notification.Category.EVALUATION)
    assert notices.count() == 3
    assert set(notices.values_list("recipient_id", flat=True)) == {
        advisor.pk,
        coordinator.pk,
        second_coordinator.pk,
    }
    for notice in notices:
        assert notice.title == "Supervisor evaluation submitted"
        assert student.student_profile.student_number in notice.message
        assert company.name in notice.message
        assert today.isoformat() in notice.message
    evaluation_notices = Notification.objects.filter(
        category=Notification.Category.EVALUATION
    )
    assert not evaluation_notices.filter(recipient=inactive_coordinator).exists()
    assert not evaluation_notices.filter(recipient=student).exists()
    assert not evaluation_notices.filter(recipient=supervisor).exists()

    # Submitted form is locked.
    response = patch_eval(supervisor_client, evaluation_id, comments="Too late")
    assert response.status_code == 400
    assert "status" in response.json()
    response = supervisor_client.post(
        f"/api/supervisor-evaluations/{evaluation_id}/submit/", {}, format="json"
    )
    assert response.status_code == 400
    assert "status" in response.json()
    assert (
        AuditLog.objects.filter(action="evaluation.supervisor_submitted").count() == 1
    )
    assert evaluation_notices.count() == 3
    evaluation = SupervisorEvaluation.objects.get(pk=evaluation_id)
    assert evaluation.comments == ""
    assert evaluation.submitted_at == datetime.fromisoformat(submitted_at)

    # Visibility after submit: student, advisor, coordinator, UIL admin can read.
    detail_url = f"/api/supervisor-evaluations/{evaluation_id}/"
    for username in ("student", "advisor", "coordinator", "uil_admin", "supervisor"):
        client = logged_in_client(username)
        response = client.get(detail_url)
        assert response.status_code == 200, username
        assert response.json()["status"] == "SUBMITTED"
    assert logged_in_client("other_supervisor").get(detail_url).status_code == 404

    # No submit when no active criteria are configured.
    student2_user, _ = make_student(
        student.student_profile.program,
        username="submit_student2",
        student_number="AMU/9001/13",
    )
    created2 = make_advised_placement(
        company, student2_user, coordinator_client, title="Second Intern"
    )
    draft2 = create_eval(supervisor_client, created2["placement_id"])
    assert draft2.status_code == 201, draft2.content
    draft2_id = draft2.json()["id"]
    assert patch_eval(
        supervisor_client, draft2_id, evaluation_date=today.isoformat()
    ).status_code == 200
    EvaluationCriterion.objects.update(is_active=False)
    response = supervisor_client.post(
        f"/api/supervisor-evaluations/{draft2_id}/submit/", {}, format="json"
    )
    assert response.status_code == 400
    assert "scores" in response.json()
    assert SupervisorEvaluation.objects.get(pk=draft2_id).status == "DRAFT"


@pytest.mark.django_db
def test_supervisor_evaluation_scoping_filters_and_reassignment(
    student,
    other_student,
    coordinator,
    other_coordinator,
    advisor,
    other_advisor,
    supervisor,
    other_supervisor,
    uil_admin,
    company,
    second_company,
    department,
):
    coordinator_client = logged_in_client("coordinator")
    other_coordinator_client = logged_in_client("other_coordinator")
    created = make_advised_placement(
        company, student, coordinator_client, advisor_user=advisor
    )
    first_placement_id = created["placement_id"]
    other_created = make_advised_placement(
        second_company,
        other_student,
        other_coordinator_client,
        advisor_user=other_advisor,
        title="Other Intern",
    )
    other_placement_id = other_created["placement_id"]
    comm = make_criterion(code="COMM", name="Communication", max_score="20.00")
    tech = make_criterion(code="TECH", name="Technical", max_score="20.00")
    supervisor_client = logged_in_client("supervisor")
    other_supervisor_client = logged_in_client("other_supervisor")
    today = timezone.localdate()

    # Create and submit evaluation for the first placement.
    first = create_eval(
        supervisor_client,
        first_placement_id,
        evaluation_date=today.isoformat(),
        scores=[
            {"criterion": comm.id, "score": "17.00"},
            {"criterion": tech.id, "score": "16.00"},
        ],
    )
    assert first.status_code == 201, first.content
    first_id = first.json()["id"]
    assert (
        supervisor_client.post(
            f"/api/supervisor-evaluations/{first_id}/submit/", {}, format="json"
        ).status_code
        == 200
    )
    # Create and submit evaluation for the second placement.
    second = create_eval(
        other_supervisor_client,
        other_placement_id,
        evaluation_date=(today - timedelta(days=1)).isoformat(),
        scores=[
            {"criterion": comm.id, "score": "15.00"},
            {"criterion": tech.id, "score": "14.00"},
        ],
    )
    assert second.status_code == 201, second.content
    second_id = second.json()["id"]
    assert (
        other_supervisor_client.post(
            f"/api/supervisor-evaluations/{second_id}/submit/", {}, format="json"
        ).status_code
        == 200
    )

    list_url = "/api/supervisor-evaluations/"

    def ids(client, query=""):
        response = client.get(f"{list_url}?{query}" if query else list_url)
        assert response.status_code == 200, response.content
        return [row["id"] for row in response.json()["results"]]

    assert ids(logged_in_client("student")) == [first_id]
    assert ids(logged_in_client("other_student")) == [second_id]
    assert ids(logged_in_client("advisor")) == [first_id]
    assert ids(logged_in_client("other_advisor")) == [second_id]
    assert ids(coordinator_client) == [first_id]
    assert ids(other_coordinator_client) == [second_id]
    assert set(ids(logged_in_client("uil_admin"))) == {first_id, second_id}
    assert ids(supervisor_client) == [first_id]
    assert ids(other_supervisor_client) == [second_id]

    assert logged_in_client("student").get(f"{list_url}{second_id}/").status_code == 404
    assert logged_in_client("other_advisor").get(f"{list_url}{first_id}/").status_code == 404
    assert coordinator_client.get(f"{list_url}{second_id}/").status_code == 404
    assert other_coordinator_client.get(f"{list_url}{first_id}/").status_code == 404
    assert supervisor_client.get(f"{list_url}{second_id}/").status_code == 404
    assert logged_in_client("uil_admin").get(f"{list_url}{first_id}/").status_code == 200
    assert logged_in_client("uil_admin").get(f"{list_url}99999/").status_code == 404
    assert APIClient().get(list_url).status_code == 403
    assert APIClient().get(f"{list_url}{first_id}/").status_code == 403

    # Filters.
    assert ids(logged_in_client("uil_admin"), f"placement={first_placement_id}") == [first_id]
    assert ids(
        logged_in_client("student"), f"placement={other_placement_id}"
    ) == []
    assert ids(supervisor_client, "status=SUBMITTED") == [first_id]
    assert ids(supervisor_client, "status=DRAFT") == []
    assert ids(logged_in_client("student"), "status=DRAFT") == []
    assert ids(logged_in_client("uil_admin"), "status=SUBMITTED") and len(
        ids(logged_in_client("uil_admin"), "status=SUBMITTED")
    ) == 2
    assert ids(logged_in_client("uil_admin"), f"date_from={today.isoformat()}") == [first_id]
    assert ids(
        logged_in_client("uil_admin"),
        f"date_to={(today - timedelta(days=1)).isoformat()}",
    ) == [second_id]
    assert ids(
        logged_in_client("uil_admin"),
        f"date_from={(today - timedelta(days=1)).isoformat()}",
    ) and len(
        ids(
            logged_in_client("uil_admin"),
            f"date_from={(today - timedelta(days=1)).isoformat()}",
        )
    ) == 2
    for query, field in (
        ("status=BOGUS", "status"),
        ("status=draft", "status"),
        ("placement=abc", "placement"),
        ("date_from=bad", "date_from"),
        ("date_to=2026-13-01", "date_to"),
    ):
        response = coordinator_client.get(f"{list_url}?{query}")
        assert response.status_code == 400, query
        assert field in response.json(), (query, response.content)

    # Reassignment: new advisor sees historic evaluation; old advisor keeps read access.
    new_advisor, _ = make_advisor(department, "new_advisor")
    response = assign_advisor(
        coordinator_client, first_placement_id, new_advisor, reason="Handover."
    )
    assert response.status_code == 200, response.content
    new_advisor_client = logged_in_client("new_advisor")
    assert ids(new_advisor_client) == [first_id]
    assert new_advisor_client.get(f"{list_url}{first_id}/").status_code == 200
    assert ids(logged_in_client("advisor")) == [first_id]
