"""Student roster and coordinator eligibility-verification tests (A-01, A-23)."""

import pytest
from django.db import IntegrityError, transaction

from apps.accounts.models import Student, User
from apps.accounts.tests.helpers import login, post
from apps.audit.models import AuditLog
from apps.notifications.models import Notification
from conftest import TEST_PASSWORD


def _results(response):
    assert response.status_code == 200, response.content
    return response.json()["results"]


def _eligibility_url(student_profile):
    return f"/api/students/{student_profile.pk}/eligibility/"


def _create_student(program, *, username, student_number, academic_year="2019 E.C.", **extra):
    user = User.objects.create_user(
        username=username,
        email=f"{username}@amu.edu.et",
        password=TEST_PASSWORD,
        full_name=f"User {username}",
        role=User.Role.STUDENT,
        must_change_password=False,
        **extra,
    )
    return Student.objects.create(
        user=user,
        program=program,
        student_number=student_number,
        academic_year=academic_year,
    )


@pytest.mark.django_db
def test_student_eligibility_check_constraint(student):
    profile = student.student_profile
    assert profile.eligibility_status == Student.EligibilityStatus.PENDING
    with pytest.raises(IntegrityError), transaction.atomic():
        Student.objects.filter(pk=profile.pk).update(eligibility_status="MAYBE")


# ---------------------------------------------------------------------------
# Roster and detail scoping
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_student_list_scoping(
    api_client, uil_admin, coordinator, advisor, supervisor, student, other_student
):
    own_profile = student.student_profile
    other_profile = other_student.student_profile

    uil_client = api_client.__class__()
    login(uil_client, "uil_admin")
    uil_results = _results(uil_client.get("/api/students/"))
    assert {row["id"] for row in uil_results} == {own_profile.pk, other_profile.pk}

    coordinator_client = api_client.__class__()
    login(coordinator_client, "coordinator")
    coordinator_results = _results(coordinator_client.get("/api/students/"))
    assert [row["id"] for row in coordinator_results] == [own_profile.pk]

    for username in ("advisor", "supervisor", "student"):
        client = api_client.__class__()
        login(client, username)
        assert client.get("/api/students/").status_code == 403, username

    assert api_client.get("/api/students/").status_code == 403


@pytest.mark.django_db
def test_student_detail_scoping_and_response_shape(
    api_client, uil_admin, coordinator, advisor, supervisor, student, other_student
):
    own_profile = student.student_profile
    other_profile = other_student.student_profile
    url = f"/api/students/{own_profile.pk}/"
    other_url = f"/api/students/{other_profile.pk}/"

    login(api_client, "student")
    own = api_client.get(url)
    assert own.status_code == 200
    assert api_client.get(other_url).status_code == 404
    body = own.json()
    assert set(body) == {
        "id",
        "user_id",
        "username",
        "email",
        "full_name",
        "account_is_active",
        "student_number",
        "academic_year",
        "program_id",
        "program_name",
        "program_code",
        "department_id",
        "department_name",
        "department_code",
        "eligibility_status",
        "eligibility_note",
        "eligibility_verified_by_id",
        "eligibility_verified_by_name",
        "eligibility_verified_at",
        "created_at",
        "updated_at",
    }
    assert body["username"] == "student"
    assert body["email"] == "student@amu.edu.et"
    assert body["full_name"] == "Student One"
    assert body["account_is_active"] is True
    assert body["student_number"] == "AMU/1234/13"
    assert body["academic_year"] == "2019 E.C."
    assert body["program_id"] == own_profile.program_id
    assert body["program_code"] == "BSC-SE"
    assert body["department_id"] == own_profile.program.department_id
    assert body["department_code"] == "SE"
    assert body["eligibility_status"] == "PENDING"
    assert body["eligibility_note"] == ""
    assert body["eligibility_verified_by_id"] is None
    assert body["eligibility_verified_by_name"] is None
    assert body["eligibility_verified_at"] is None

    coordinator_client = api_client.__class__()
    login(coordinator_client, "coordinator")
    assert coordinator_client.get(url).status_code == 200
    assert coordinator_client.get(other_url).status_code == 404

    uil_client = api_client.__class__()
    login(uil_client, "uil_admin")
    assert uil_client.get(url).status_code == 200
    assert uil_client.get(other_url).status_code == 200

    for username in ("advisor", "supervisor"):
        client = api_client.__class__()
        login(client, username)
        assert client.get(url).status_code == 403, username


@pytest.mark.django_db
def test_student_list_filters_and_search(
    api_client, uil_admin, coordinator, program, other_program, student, other_student
):
    third = _create_student(
        program,
        username="third_student",
        student_number="AMU/3333/13",
        academic_year="2020 E.C.",
    )
    third.eligibility_status = Student.EligibilityStatus.ELIGIBLE
    third.eligibility_note = "Cleared"
    third.save(update_fields=["eligibility_status", "eligibility_note"])
    third.user.is_active = False
    third.user.save(update_fields=["is_active"])

    login(api_client, "uil_admin")

    def ids(query):
        return {row["id"] for row in _results(api_client.get(f"/api/students/{query}"))}

    own_profile = student.student_profile
    other_profile = other_student.student_profile
    assert ids("?eligibility_status=ELIGIBLE") == {third.pk}
    assert ids("?eligibility_status=PENDING") == {own_profile.pk, other_profile.pk}
    assert ids(f"?program={other_program.pk}") == {other_profile.pk}
    assert ids(f"?department={program.department_id}") == {own_profile.pk, third.pk}
    assert ids("?academic_year=2020") == {third.pk}
    assert ids("?is_active=true") == {own_profile.pk, other_profile.pk}
    assert ids("?is_active=false") == {third.pk}
    assert ids("?search=3333") == {third.pk}
    assert ids("?search=Student%20Two") == {other_profile.pk}

    for invalid in (
        "?eligibility_status=MAYBE",
        "?program=abc",
        "?department=abc",
        "?is_active=maybe",
    ):
        assert api_client.get(f"/api/students/{invalid}").status_code == 400, invalid

    coordinator_client = api_client.__class__()
    login(coordinator_client, "coordinator")
    scoped = coordinator_client.get(f"/api/students/?department={other_program.department_id}")
    assert scoped.status_code == 200
    assert scoped.json()["results"] == []
    coordinator_ids = {
        row["id"]
        for row in _results(coordinator_client.get("/api/students/?eligibility_status=ELIGIBLE"))
    }
    assert coordinator_ids == {third.pk}
    outside_search = coordinator_client.get("/api/students/?search=Student%20Two")
    assert outside_search.json()["results"] == []


# ---------------------------------------------------------------------------
# Eligibility verification
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_coordinator_verifies_eligible_student_with_audit_and_notification(
    api_client, coordinator, student
):
    profile = student.student_profile
    login(api_client, "coordinator")

    response = post(api_client, _eligibility_url(profile), {"status": "ELIGIBLE"})
    assert response.status_code == 200, response.content
    body = response.json()
    assert body["eligibility_status"] == "ELIGIBLE"
    assert body["eligibility_note"] == ""
    assert body["eligibility_verified_by_id"] == coordinator.pk
    assert body["eligibility_verified_by_name"] == coordinator.full_name
    assert body["eligibility_verified_at"] is not None

    profile.refresh_from_db()
    assert profile.eligibility_status == Student.EligibilityStatus.ELIGIBLE
    assert profile.eligibility_verified_by_id == coordinator.pk
    assert profile.eligibility_verified_at is not None

    log = AuditLog.objects.get(action="student.eligibility_verified", entity_id=profile.pk)
    assert log.actor == coordinator
    assert log.actor_role == "COORDINATOR"
    assert log.entity_type == "accounts.Student"
    assert log.metadata == {
        "student_number": "AMU/1234/13",
        "from": "PENDING",
        "to": "ELIGIBLE",
        "previous_note": "",
        "note": "",
        "reclassified": False,
    }

    notifications = Notification.objects.filter(recipient=student)
    assert notifications.count() == 1
    notification = notifications.get()
    assert notification.category == Notification.Category.ELIGIBILITY
    assert notification.title == "Internship eligibility verified"
    assert "ELIGIBLE" in notification.message
    assert notification.is_read is False
    assert notification.read_at is None


@pytest.mark.django_db
def test_ineligible_requires_note_and_reclassification_is_audited_and_notified(
    api_client, coordinator, student
):
    profile = student.student_profile
    login(api_client, "coordinator")

    first = post(
        api_client,
        _eligibility_url(profile),
        {"status": "ELIGIBLE", "note": "  Cleared by department  "},
    )
    assert first.status_code == 200, first.content
    assert first.json()["eligibility_note"] == "Cleared by department"

    missing_note = post(api_client, _eligibility_url(profile), {"status": "INELIGIBLE"})
    assert missing_note.status_code == 400
    assert "note" in missing_note.json()
    whitespace_note = post(
        api_client, _eligibility_url(profile), {"status": "INELIGIBLE", "note": "   "}
    )
    assert whitespace_note.status_code == 400
    assert "note" in whitespace_note.json()
    profile.refresh_from_db()
    assert profile.eligibility_status == Student.EligibilityStatus.ELIGIBLE

    second = post(
        api_client,
        _eligibility_url(profile),
        {"status": "INELIGIBLE", "note": "  Missing prerequisite credits  "},
    )
    assert second.status_code == 200, second.content
    body = second.json()
    assert body["eligibility_status"] == "INELIGIBLE"
    assert body["eligibility_note"] == "Missing prerequisite credits"
    assert body["eligibility_verified_by_id"] == coordinator.pk

    logs = list(
        AuditLog.objects.filter(
            action="student.eligibility_verified", entity_id=profile.pk
        ).order_by("id")
    )
    assert len(logs) == 2
    assert logs[0].metadata["from"] == "PENDING"
    assert logs[0].metadata["to"] == "ELIGIBLE"
    assert logs[0].metadata["reclassified"] is False
    assert logs[0].metadata["note"] == "Cleared by department"
    assert logs[1].metadata == {
        "student_number": "AMU/1234/13",
        "from": "ELIGIBLE",
        "to": "INELIGIBLE",
        "previous_note": "Cleared by department",
        "note": "Missing prerequisite credits",
        "reclassified": True,
    }

    notifications = list(
        Notification.objects.filter(recipient=student, category="ELIGIBILITY").order_by("id")
    )
    assert len(notifications) == 2
    assert "Cleared by department" in notifications[0].message
    assert "Missing prerequisite credits" in notifications[1].message
    assert "INELIGIBLE" in notifications[1].message


@pytest.mark.django_db
def test_initial_ineligible_decision_records_note_and_is_not_a_reclassification(
    api_client, coordinator, student
):
    profile = student.student_profile
    login(api_client, "coordinator")

    response = post(
        api_client,
        _eligibility_url(profile),
        {"status": "INELIGIBLE", "note": "Not yet registered"},
    )
    assert response.status_code == 200, response.content
    log = AuditLog.objects.get(action="student.eligibility_verified", entity_id=profile.pk)
    assert log.metadata["from"] == "PENDING"
    assert log.metadata["to"] == "INELIGIBLE"
    assert log.metadata["reclassified"] is False
    assert Notification.objects.filter(recipient=student, category="ELIGIBILITY").count() == 1


@pytest.mark.django_db
def test_eligibility_validation_edges(api_client, coordinator, student):
    profile = student.student_profile
    login(api_client, "coordinator")

    for payload in (
        {"status": "PENDING"},
        {"status": "MAYBE"},
        {},
        {"status": "ELIGIBLE", "note": "x" * 2001},
    ):
        response = post(api_client, _eligibility_url(profile), payload)
        assert response.status_code == 400, payload
    profile.refresh_from_db()
    assert profile.eligibility_status == Student.EligibilityStatus.PENDING

    verified = post(api_client, _eligibility_url(profile), {"status": "ELIGIBLE"})
    assert verified.status_code == 200
    repeated = post(api_client, _eligibility_url(profile), {"status": "ELIGIBLE"})
    assert repeated.status_code == 400
    assert "status" in repeated.json()
    assert AuditLog.objects.filter(action="student.eligibility_verified").count() == 1
    assert Notification.objects.filter(recipient=student).count() == 1

    student.is_active = False
    student.save(update_fields=["is_active"])
    inactive = post(api_client, _eligibility_url(profile), {"status": "INELIGIBLE", "note": "x"})
    assert inactive.status_code == 400
    assert "detail" in inactive.json()
    profile.refresh_from_db()
    assert profile.eligibility_status == Student.EligibilityStatus.ELIGIBLE


@pytest.mark.django_db
def test_eligibility_verification_is_coordinator_only_and_department_scoped(
    api_client,
    uil_admin,
    advisor,
    supervisor,
    student,
    other_student,
    other_coordinator,
):
    own_profile = student.student_profile
    other_profile = other_student.student_profile
    payload = {"status": "ELIGIBLE"}

    for username in ("uil_admin", "advisor", "supervisor", "student"):
        client = api_client.__class__()
        login(client, username)
        response = post(client, _eligibility_url(own_profile), payload)
        assert response.status_code == 403, username

    assert post(api_client, _eligibility_url(own_profile), payload).status_code == 403

    other_client = api_client.__class__()
    login(other_client, "other_coordinator")
    assert post(other_client, _eligibility_url(own_profile), payload).status_code == 404
    assert post(other_client, "/api/students/99999/eligibility/", payload).status_code == 404
    assert (
        post(other_client, _eligibility_url(other_profile), payload).status_code == 200
    )

    own_profile.refresh_from_db()
    assert own_profile.eligibility_status == Student.EligibilityStatus.PENDING
    assert not Notification.objects.filter(recipient=student).exists()


@pytest.mark.django_db
def test_coordinator_without_profile_is_denied(api_client, student):
    User.objects.create_user(
        username="orphan_coordinator",
        email="orphan_coordinator@amu.edu.et",
        password=TEST_PASSWORD,
        full_name="Orphan Coordinator",
        role=User.Role.COORDINATOR,
        must_change_password=False,
    )
    login(api_client, "orphan_coordinator")
    response = post(
        api_client, _eligibility_url(student.student_profile), {"status": "ELIGIBLE"}
    )
    assert response.status_code == 403
