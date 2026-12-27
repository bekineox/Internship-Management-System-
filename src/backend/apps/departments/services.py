"""Master-data writes for departments and academic programs (UIL Admin only).

Every write is transactional, validated case-insensitively before saving, and audited.
Deactivation uses `is_active`; records are never hard-deleted (A-22).
"""

from django.db import transaction
from rest_framework.exceptions import PermissionDenied
from rest_framework.exceptions import ValidationError as DRFValidationError

from apps.accounts.models import User
from apps.audit.services import record_audit

from .models import AcademicProgram, Department


def _require_uil_admin(actor):
    if getattr(actor, "role", None) != User.Role.UIL_ADMIN:
        raise PermissionDenied("Only the UIL Administrator can manage master data.")


def _clean_required(errors, data, key, label):
    value = (data.get(key) or "").strip()
    if not value:
        errors[key] = [f"{label} may not be blank."]
    return value


def _ensure_department_unique(*, name, code, exclude_pk=None):
    queryset = Department.objects.all()
    if exclude_pk is not None:
        queryset = queryset.exclude(pk=exclude_pk)
    errors = {}
    if queryset.filter(name__iexact=name).exists():
        errors["name"] = ["A department with this name already exists."]
    if queryset.filter(code__iexact=code).exists():
        errors["code"] = ["A department with this code already exists."]
    if errors:
        raise DRFValidationError(errors)


def _ensure_program_unique(*, name, code, department_id, exclude_pk=None):
    queryset = AcademicProgram.objects.all()
    if exclude_pk is not None:
        queryset = queryset.exclude(pk=exclude_pk)
    errors = {}
    if queryset.filter(code__iexact=code).exists():
        errors["code"] = ["An academic program with this code already exists."]
    if queryset.filter(department_id=department_id, name__iexact=name).exists():
        errors["name"] = ["This department already has a program with this name."]
    if errors:
        raise DRFValidationError(errors)


def create_department(actor, data, request=None) -> Department:
    _require_uil_admin(actor)
    errors = {}
    name = _clean_required(errors, data, "name", "Name")
    code = _clean_required(errors, data, "code", "Code")
    if errors:
        raise DRFValidationError(errors)
    description = (data.get("description") or "").strip()
    is_active = bool(data.get("is_active", True))

    _ensure_department_unique(name=name, code=code)
    with transaction.atomic():
        department = Department.objects.create(
            name=name,
            code=code,
            description=description,
            is_active=is_active,
        )
        record_audit(
            actor=actor,
            action="department.created",
            entity_type="departments.Department",
            entity_id=department.pk,
            summary=f"Created department {name} ({code}).",
            metadata={"name": name, "code": code, "is_active": is_active},
            request=request,
        )
    return department


def update_department(actor, department, data, request=None) -> Department:
    _require_uil_admin(actor)
    changes = {}

    if "name" in data:
        name = (data.get("name") or "").strip()
        if not name:
            raise DRFValidationError({"name": ["Name may not be blank."]})
        if name != department.name:
            changes["name"] = {"from": department.name, "to": name}
    if "code" in data:
        code = (data.get("code") or "").strip()
        if not code:
            raise DRFValidationError({"code": ["Code may not be blank."]})
        if code != department.code:
            changes["code"] = {"from": department.code, "to": code}
    if "description" in data:
        description = (data.get("description") or "").strip()
        if description != department.description:
            changes["description"] = {"from": department.description, "to": description}
    if "is_active" in data:
        is_active = bool(data.get("is_active"))
        if is_active != department.is_active:
            changes["is_active"] = {"from": department.is_active, "to": is_active}

    if not changes:
        return department

    _ensure_department_unique(
        name=changes.get("name", {}).get("to", department.name),
        code=changes.get("code", {}).get("to", department.code),
        exclude_pk=department.pk,
    )

    with transaction.atomic():
        for field, change in changes.items():
            setattr(department, field, change["to"])
        department.save(update_fields=[*changes.keys(), "updated_at"])
        record_audit(
            actor=actor,
            action="department.updated",
            entity_type="departments.Department",
            entity_id=department.pk,
            summary=f"Updated department {department.name} ({department.code}).",
            metadata={"changes": changes},
            request=request,
        )
    return department


def create_program(actor, data, request=None) -> AcademicProgram:
    _require_uil_admin(actor)
    errors = {}
    name = _clean_required(errors, data, "name", "Name")
    code = _clean_required(errors, data, "code", "Code")
    department = data.get("department")
    if department is None:
        errors["department"] = ["This field is required."]
    if errors:
        raise DRFValidationError(errors)
    if not department.is_active:
        raise DRFValidationError({"department": ["Selected department is inactive."]})

    is_active = bool(data.get("is_active", True))
    _ensure_program_unique(name=name, code=code, department_id=department.pk)

    with transaction.atomic():
        program = AcademicProgram.objects.create(
            department=department,
            name=name,
            code=code,
            is_active=is_active,
        )
        record_audit(
            actor=actor,
            action="program.created",
            entity_type="departments.AcademicProgram",
            entity_id=program.pk,
            summary=f"Created academic program {name} ({code}) in {department.code}.",
            metadata={
                "name": name,
                "code": code,
                "department_id": department.pk,
                "is_active": is_active,
            },
            request=request,
        )
    return program


def update_program(actor, program, data, request=None) -> AcademicProgram:
    _require_uil_admin(actor)

    if "department" in data and data["department"] is not None:
        if data["department"].pk != program.department_id:
            raise DRFValidationError(
                {"department": ["Department cannot be changed after creation."]}
            )

    changes = {}
    if "name" in data:
        name = (data.get("name") or "").strip()
        if not name:
            raise DRFValidationError({"name": ["Name may not be blank."]})
        if name != program.name:
            changes["name"] = {"from": program.name, "to": name}
    if "code" in data:
        code = (data.get("code") or "").strip()
        if not code:
            raise DRFValidationError({"code": ["Code may not be blank."]})
        if code != program.code:
            changes["code"] = {"from": program.code, "to": code}
    if "is_active" in data:
        is_active = bool(data.get("is_active"))
        if is_active != program.is_active:
            if is_active and not program.department.is_active:
                raise DRFValidationError(
                    {"is_active": ["Cannot activate a program in an inactive department."]}
                )
            changes["is_active"] = {"from": program.is_active, "to": is_active}

    if not changes:
        return program

    _ensure_program_unique(
        name=changes.get("name", {}).get("to", program.name),
        code=changes.get("code", {}).get("to", program.code),
        department_id=program.department_id,
        exclude_pk=program.pk,
    )

    with transaction.atomic():
        for field, change in changes.items():
            setattr(program, field, change["to"])
        program.save(update_fields=[*changes.keys(), "updated_at"])
        record_audit(
            actor=actor,
            action="program.updated",
            entity_type="departments.AcademicProgram",
            entity_id=program.pk,
            summary=f"Updated academic program {program.name} ({program.code}).",
            metadata={"changes": changes},
            request=request,
        )
    return program
