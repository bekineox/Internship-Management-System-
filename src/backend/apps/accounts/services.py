"""Authentication and user-account business logic.

All account creation, deactivation and password changes go through these functions so
role-scope rules, audit records, and `must_change_password` behavior stay consistent.
"""

import secrets
import string

from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from rest_framework.exceptions import PermissionDenied
from rest_framework.exceptions import ValidationError as DRFValidationError

from apps.audit.services import record_audit

from .models import Advisor, Coordinator, Student, Supervisor, User
from .selectors import get_profile

TEMP_PASSWORD_ALPHABET = string.ascii_letters + string.digits
TEMP_PASSWORD_LENGTH = 14


def _django_request(request):
    """Return the underlying HttpRequest when called with a DRF Request."""
    return getattr(request, "_request", request)


def generate_temporary_password(length: int = TEMP_PASSWORD_LENGTH) -> str:
    """Generate a strong one-time password shown once to the creating administrator."""
    while True:
        candidate = "".join(secrets.choice(TEMP_PASSWORD_ALPHABET) for _ in range(length))
        if (
            any(char.islower() for char in candidate)
            and any(char.isupper() for char in candidate)
            and any(char.isdigit() for char in candidate)
        ):
            return candidate


def authenticate_user(request, *, username: str, password: str):
    """Authenticate and start a server-side session. Returns the user or None."""
    username = (username or "").strip()
    user = authenticate(request=_django_request(request), username=username, password=password)
    if user is None:
        record_audit(
            actor=None,
            action="auth.login_failed",
            entity_type="accounts.User",
            entity_id="",
            summary="Failed login attempt.",
            metadata={"username": username[:150]},
            request=request,
            actor_role="ANONYMOUS",
        )
        return None

    login(_django_request(request), user)
    record_audit(
        actor=user,
        action="auth.login",
        entity_type="accounts.User",
        entity_id=user.pk,
        summary="User signed in.",
        request=request,
    )
    return user


def logout_user(request, user) -> None:
    record_audit(
        actor=user,
        action="auth.logout",
        entity_type="accounts.User",
        entity_id=user.pk,
        summary="User signed out.",
        request=request,
    )
    logout(_django_request(request))


def change_password(user, *, current_password: str, new_password: str, request=None) -> User:
    """Change the signed-in user's password and clear the first-login flag."""
    if not user.check_password(current_password):
        raise DRFValidationError({"current_password": ["Current password is incorrect."]})

    try:
        validate_password(new_password, user)
    except DjangoValidationError as exc:
        raise DRFValidationError({"new_password": list(exc.messages)}) from exc

    if user.check_password(new_password):
        raise DRFValidationError(
            {"new_password": ["New password must be different from the current password."]}
        )

    with transaction.atomic():
        user.set_password(new_password)
        user.must_change_password = False
        user.save(update_fields=["password", "must_change_password"])
        record_audit(
            actor=user,
            action="auth.password_changed",
            entity_type="accounts.User",
            entity_id=user.pk,
            summary="User changed their password.",
            request=request,
        )
    return user


def _clean_username(value: str) -> str:
    username = (value or "").strip()
    if not username:
        raise DRFValidationError({"username": ["This field may not be blank."]})
    return username


def _clean_email(value: str) -> str:
    email = User.objects.normalize_email((value or "").strip())
    if not email:
        raise DRFValidationError({"email": ["This field may not be blank."]})
    return email


def _ensure_unique_identity(username: str, email: str, *, exclude_pk=None) -> None:
    users = User.objects.all()
    if exclude_pk is not None:
        users = users.exclude(pk=exclude_pk)
    errors = {}
    if users.filter(username__iexact=username).exists():
        errors["username"] = ["A user with this username already exists."]
    if users.filter(email__iexact=email).exists():
        errors["email"] = ["A user with this email already exists."]
    if errors:
        raise DRFValidationError(errors)


def _coordinator_actor(actor):
    if actor.role != User.Role.COORDINATOR:
        return None
    coordinator = get_profile(actor, "coordinator_profile")
    if coordinator is None:
        raise PermissionDenied("Your coordinator profile is not configured.")
    return coordinator


def create_user_account(actor, data: dict, request=None):
    """Create an account and its role profile. Returns (user, temporary_password).

    Authorization:
    - UIL Admin may create any role.
    - Coordinator may create only STUDENT and ADVISOR accounts inside their department.
    Role is immutable after creation (deactivate and recreate to change it).
    """
    role = data.get("role")
    if role not in User.Role.values:
        raise DRFValidationError({"role": ["Select a valid role."]})

    username = _clean_username(data.get("username"))
    email = _clean_email(data.get("email"))
    full_name = (data.get("full_name") or "").strip()
    if not full_name:
        raise DRFValidationError({"full_name": ["This field may not be blank."]})
    _ensure_unique_identity(username, email)

    actor_role = getattr(actor, "role", None)
    coordinator = None
    if actor_role == User.Role.UIL_ADMIN:
        pass
    elif actor_role == User.Role.COORDINATOR:
        coordinator = _coordinator_actor(actor)
        if role not in (User.Role.STUDENT, User.Role.ADVISOR):
            raise PermissionDenied(
                "Coordinators may only create student and advisor accounts."
            )
    else:
        raise PermissionDenied("You do not have permission to create user accounts.")

    profile_defaults = {}

    if role == User.Role.STUDENT:
        student_number = (data.get("student_number") or "").strip()
        program = data.get("program")
        academic_year = (data.get("academic_year") or "").strip()
        errors = {}
        if not student_number:
            errors["student_number"] = ["This field is required for students."]
        if program is None:
            errors["program"] = ["This field is required for students."]
        if not academic_year:
            errors["academic_year"] = ["This field is required for students."]
        if errors:
            raise DRFValidationError(errors)
        if not program.is_active or not program.department.is_active:
            raise DRFValidationError({"program": ["Selected program is inactive."]})
        if coordinator is not None and program.department_id != coordinator.department_id:
            raise PermissionDenied(
                "Coordinators may only create students in their own department's programs."
            )
        if Student.objects.filter(student_number__iexact=student_number).exists():
            raise DRFValidationError(
                {"student_number": ["A student with this student number already exists."]}
            )
        profile_defaults = {
            "student_number": student_number,
            "program": program,
            "academic_year": academic_year,
        }

    elif role in (User.Role.COORDINATOR, User.Role.ADVISOR):
        department = data.get("department")
        if coordinator is not None:
            if department is not None and department.pk != coordinator.department_id:
                raise PermissionDenied(
                    "Coordinators may only create advisors in their own department."
                )
            department = coordinator.department
        if department is None:
            raise DRFValidationError({"department": ["This field is required for this role."]})
        if not department.is_active:
            raise DRFValidationError({"department": ["Selected department is inactive."]})
        profile_defaults = {"department": department}

    elif role == User.Role.SUPERVISOR:
        company = data.get("company")
        if company is None:
            raise DRFValidationError({"company": ["This field is required for supervisors."]})
        if not company.is_active:
            raise DRFValidationError({"company": ["Selected company is inactive."]})
        profile_defaults = {
            "company": company,
            "job_title": (data.get("job_title") or "").strip(),
        }

    temporary_password = generate_temporary_password()

    with transaction.atomic():
        user = User.objects.create_user(
            username=username,
            email=email,
            password=temporary_password,
            full_name=full_name,
            role=role,
            must_change_password=True,
        )
        profile_id = None
        if role == User.Role.STUDENT:
            profile = Student.objects.create(user=user, **profile_defaults)
            profile_id = profile.pk
        elif role == User.Role.COORDINATOR:
            profile = Coordinator.objects.create(user=user, **profile_defaults)
            profile_id = profile.pk
        elif role == User.Role.ADVISOR:
            profile = Advisor.objects.create(user=user, **profile_defaults)
            profile_id = profile.pk
        elif role == User.Role.SUPERVISOR:
            profile = Supervisor.objects.create(user=user, **profile_defaults)
            profile_id = profile.pk

        record_audit(
            actor=actor,
            action="user.created",
            entity_type="accounts.User",
            entity_id=user.pk,
            summary=f"Created {role} account for {username}.",
            metadata={
                "role": role,
                "username": username,
                "profile_id": profile_id,
            },
            request=request,
        )
    return user, temporary_password


def _authorize_user_management(actor, target) -> None:
    """Second-layer authorization check for editing an existing account."""
    if actor.role == User.Role.UIL_ADMIN:
        return
    if actor.role != User.Role.COORDINATOR:
        raise PermissionDenied("You do not have permission to manage user accounts.")

    coordinator = _coordinator_actor(actor)
    if target.role == User.Role.STUDENT:
        profile = get_profile(target, "student_profile")
        if profile is not None and profile.program.department_id == coordinator.department_id:
            return
    elif target.role == User.Role.ADVISOR:
        profile = get_profile(target, "advisor_profile")
        if profile is not None and profile.department_id == coordinator.department_id:
            return
    raise PermissionDenied("You may only manage students and advisors in your department.")


def update_user_account(actor, target, data: dict, request=None) -> User:
    """Update editable account fields. Role and username are immutable."""
    _authorize_user_management(actor, target)

    changes = {}
    if "full_name" in data:
        full_name = (data.get("full_name") or "").strip()
        if not full_name:
            raise DRFValidationError({"full_name": ["This field may not be blank."]})
        if full_name != target.full_name:
            changes["full_name"] = {"from": target.full_name, "to": full_name}

    if "email" in data:
        email = _clean_email(data.get("email"))
        if email != target.email:
            _ensure_unique_identity(target.username, email, exclude_pk=target.pk)
            changes["email"] = {"from": target.email, "to": email}

    if "is_active" in data:
        new_active = bool(data.get("is_active"))
        if target.pk == actor.pk and not new_active:
            raise DRFValidationError({"is_active": ["You cannot deactivate your own account."]})
        if new_active != target.is_active:
            changes["is_active"] = {"from": target.is_active, "to": new_active}

    binding_keys = ("company", "job_title")
    if any(key in data for key in binding_keys):
        if target.role != User.Role.SUPERVISOR:
            errors = {}
            if "company" in data:
                errors["company"] = ["Only supervisor accounts are bound to a host organization."]
            if "job_title" in data:
                errors["job_title"] = ["Only supervisor accounts have a job title."]
            raise DRFValidationError(errors)
        supervisor = get_profile(target, "supervisor_profile")
        if supervisor is None:
            raise DRFValidationError(
                {"detail": ["Supervisor profile is missing for this account."]}
            )
        if "company" in data:
            company = data["company"]
            if company.pk != supervisor.company_id:
                if not company.is_active:
                    raise DRFValidationError({"company": ["Selected company is inactive."]})
                changes["company"] = {"from": supervisor.company_id, "to": company.pk}
        if "job_title" in data:
            job_title = (data.get("job_title") or "").strip()
            if job_title != supervisor.job_title:
                changes["job_title"] = {"from": supervisor.job_title, "to": job_title}

    if not changes:
        return target

    old_active = target.is_active
    with transaction.atomic():
        user_fields = [key for key in changes if key in ("full_name", "email", "is_active")]
        profile_fields = [key for key in changes if key in binding_keys]
        if "full_name" in changes:
            target.full_name = changes["full_name"]["to"]
        if "email" in changes:
            target.email = changes["email"]["to"]
        if "is_active" in changes:
            target.is_active = changes["is_active"]["to"]
        if user_fields:
            target.save(update_fields=user_fields)
        if profile_fields:
            supervisor = get_profile(target, "supervisor_profile")
            for field in profile_fields:
                if field == "company":
                    # `changes` stores the FK id for the audit metadata.
                    supervisor.company_id = changes["company"]["to"]
                else:
                    setattr(supervisor, field, changes[field]["to"])
            supervisor.save(update_fields=[*profile_fields, "updated_at"])

        if "is_active" in changes:
            action = "user.reactivated" if target.is_active else "user.deactivated"
            summary = (
                "User account reactivated."
                if target.is_active
                else "User account deactivated."
            )
        else:
            action = "user.updated"
            summary = "User account updated."

        record_audit(
            actor=actor,
            action=action,
            entity_type="accounts.User",
            entity_id=target.pk,
            summary=summary,
            metadata={"changes": changes, "was_active": old_active},
            request=request,
        )
    return target


def reset_user_password(actor, target, request=None) -> str:
    """UIL Admin issues a new temporary password; the user must change it at next login."""
    if actor.role != User.Role.UIL_ADMIN:
        raise PermissionDenied("Only the UIL Administrator can reset user passwords.")
    if target.pk == actor.pk:
        raise DRFValidationError(
            {"detail": ["Use the change-password endpoint to update your own password."]}
        )

    temporary_password = generate_temporary_password()
    with transaction.atomic():
        target.set_password(temporary_password)
        target.must_change_password = True
        target.save(update_fields=["password", "must_change_password"])
        record_audit(
            actor=actor,
            action="user.password_reset",
            entity_type="accounts.User",
            entity_id=target.pk,
            summary="Administrator issued a temporary password.",
            metadata={"role": target.role},
            request=request,
        )
    return temporary_password
