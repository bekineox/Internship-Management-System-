"""Shared helpers for Milestone 4 application/placement/document tests."""

from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient

from apps.accounts.models import Student, User
from apps.accounts.tests.helpers import fetch_csrf, login
from apps.applications.models import Application
from apps.opportunities.models import Position
from conftest import TEST_PASSWORD

PDF_BYTES = (
    b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n1 0 obj\n<< /Type /Catalog >>\nendobj\n"
    b"trailer\n<< /Root 1 0 R >>\n%%EOF\n"
)
PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"\x00" * 24
JPEG_BYTES = b"\xff\xd8\xff\xe0" + b"\x00" * 24


def logged_in_client(username, password=TEST_PASSWORD) -> APIClient:
    client = APIClient()
    response = login(client, username, password)
    assert response.status_code == 200, response.content
    return client


def make_position(company, **overrides) -> Position:
    data = {
        "company": company,
        "title": "Backend Intern",
        "description": "Build and maintain Django APIs.",
        "requirements": "Python, SQL, Git",
        "duration_weeks": 12,
        "year": 2019,
        "semester": 1,
        "slots": 2,
    }
    data.update(overrides)
    return Position.objects.create(**data)


def make_student(program, *, username, student_number, **user_extra):
    user = User.objects.create_user(
        username=username,
        email=f"{username}@amu.edu.et",
        password=TEST_PASSWORD,
        full_name=f"User {username}",
        role=User.Role.STUDENT,
        must_change_password=False,
        **user_extra,
    )
    profile = Student.objects.create(
        user=user,
        program=program,
        student_number=student_number,
        academic_year="2019 E.C.",
    )
    return user, profile


def set_eligibility(user, status=Student.EligibilityStatus.ELIGIBLE):
    Student.objects.filter(user=user).update(eligibility_status=status)


def create_application(student_user, position, status=Application.Status.PENDING) -> Application:
    profile = student_user.student_profile
    return Application.objects.create(student=profile, position=position, status=status)


def upload_acceptance_letter(
    client,
    application_id,
    content=PDF_BYTES,
    *,
    filename="acceptance.pdf",
    content_type="application/pdf",
):
    token = fetch_csrf(client)
    upload = SimpleUploadedFile(filename, content, content_type=content_type)
    return client.post(
        f"/api/applications/{application_id}/acceptance-letter/",
        {"file": upload},
        format="multipart",
        HTTP_X_CSRFTOKEN=token,
    )


def approved_application(company, student_user, coordinator_client, **position_overrides):
    """Create an active position, submit an application, and approve it via the API."""
    set_eligibility(student_user)
    position = make_position(company, **position_overrides)
    student_client = logged_in_client(student_user.username)
    response = student_client.post(
        "/api/applications/", {"position": position.pk}, format="json"
    )
    assert response.status_code == 201, response.content
    application_id = response.json()["id"]
    response = coordinator_client.post(
        f"/api/applications/{application_id}/approve/", {"note": "Approved."}, format="json"
    )
    assert response.status_code == 200, response.content
    return position, application_id, student_client


def create_placement(
    company,
    student_user,
    coordinator_client,
    *,
    start_date="2027-01-04",
    end_date="2027-03-26",
    **position_overrides,
):
    position, application_id, student_client = approved_application(
        company, student_user, coordinator_client, **position_overrides
    )
    upload = upload_acceptance_letter(student_client, application_id)
    assert upload.status_code == 201, upload.content
    response = coordinator_client.post(
        f"/api/applications/{application_id}/verify-acceptance/",
        {"start_date": start_date, "end_date": end_date},
        format="json",
    )
    assert response.status_code == 201, response.content
    return {
        "position": position,
        "application_id": application_id,
        "student_client": student_client,
        "placement": response.json(),
    }
