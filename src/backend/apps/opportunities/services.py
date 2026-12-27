"""Internship-position lifecycle services (FR-05).

Positions are created/edited/retired/activated only by the UIL Admin. Status changes
never happen through generic updates; they go through explicit service actions that
lock the position row, validate guards, and write an audit entry in the same transaction.
"""

from django.db import transaction
from rest_framework.exceptions import PermissionDenied
from rest_framework.exceptions import ValidationError as DRFValidationError

from apps.accounts.models import User
from apps.audit.services import record_audit

from .models import Position
from .selectors import reserved_slots_for


def _require_uil_admin(actor):
    if getattr(actor, "role", None) != User.Role.UIL_ADMIN:
        raise PermissionDenied("Only the UIL Administrator can manage internship positions.")


def _iso_date(value):
    return value.isoformat() if value else None


def _clean_text_fields(data):
    values = {}
    errors = {}
    for field in ("title", "description", "requirements"):
        if field in data:
            value = (data.get(field) or "").strip()
            if not value:
                errors[field] = ["This field may not be blank."]
            values[field] = value
    if errors:
        raise DRFValidationError(errors)
    return values


def _validate_numeric_fields(data):
    errors = {}
    duration = data.get("duration_weeks")
    if duration is not None and duration < 1:
        errors["duration_weeks"] = ["Ensure this value is greater than or equal to 1."]
    year = data.get("year")
    if year is not None and year < 1:
        errors["year"] = ["Ensure this value is greater than or equal to 1."]
    semester = data.get("semester")
    if semester is not None and semester not in Position.Semester.values:
        errors["semester"] = ["Select a valid semester (1 or 2)."]
    slots = data.get("slots")
    if slots is not None and slots < 1:
        errors["slots"] = ["Ensure this value is greater than or equal to 1."]
    if errors:
        raise DRFValidationError(errors)


def create_position(actor, data, request=None) -> Position:
    _require_uil_admin(actor)
    company = data.get("company")
    if company is None:
        raise DRFValidationError({"company": ["This field is required."]})
    if not company.is_active:
        raise DRFValidationError({"company": ["Selected company is inactive."]})

    texts = _clean_text_fields(data)
    for field in ("duration_weeks", "year", "semester"):
        if data.get(field) is None:
            raise DRFValidationError({field: ["This field is required."]})
    _validate_numeric_fields(data)

    slots = data.get("slots")
    if slots is None:
        slots = 1
    application_deadline = data.get("application_deadline")

    with transaction.atomic():
        position = Position.objects.create(
            company=company,
            title=texts["title"],
            description=texts["description"],
            requirements=texts["requirements"],
            duration_weeks=data["duration_weeks"],
            year=data["year"],
            semester=data["semester"],
            slots=slots,
            status=Position.Status.ACTIVE,
            application_deadline=application_deadline,
            created_by=actor,
        )
        record_audit(
            actor=actor,
            action="position.created",
            entity_type="opportunities.Position",
            entity_id=position.pk,
            summary=f"Created position {position.title} for {company.name}.",
            metadata={
                "company_id": company.pk,
                "title": position.title,
                "year": position.year,
                "semester": position.semester,
                "slots": position.slots,
                "status": position.status,
                "application_deadline": _iso_date(position.application_deadline),
            },
            request=request,
        )
    return position


def update_position(actor, position, data, request=None) -> Position:
    _require_uil_admin(actor)
    texts = _clean_text_fields(data)
    numeric_data = {
        key: data[key]
        for key in ("duration_weeks", "year", "semester", "slots")
        if key in data
    }
    _validate_numeric_fields(numeric_data)

    with transaction.atomic():
        locked = (
            Position.objects.select_for_update(of=("self",))
            .select_related("company", "created_by")
            .get(pk=position.pk)
        )
        changes = {}
        for field, value in texts.items():
            if value != getattr(locked, field):
                changes[field] = {"from": getattr(locked, field), "to": value}
        for field, value in numeric_data.items():
            if value != getattr(locked, field):
                changes[field] = {"from": getattr(locked, field), "to": value}
        if "application_deadline" in data:
            value = data.get("application_deadline")
            if value != locked.application_deadline:
                changes["application_deadline"] = {
                    "from": _iso_date(locked.application_deadline),
                    "to": _iso_date(value),
                }

        if not changes:
            return locked

        if "slots" in changes:
            reserved = reserved_slots_for(locked)
            if changes["slots"]["to"] < reserved:
                raise DRFValidationError(
                    {"slots": [f"Slots cannot be lower than the {reserved} reserved slot(s)."]}
                )

        for field, change in changes.items():
            setattr(locked, field, change["to"])
        locked.save(update_fields=[*changes.keys(), "updated_at"])
        record_audit(
            actor=actor,
            action="position.updated",
            entity_type="opportunities.Position",
            entity_id=locked.pk,
            summary=f"Updated position {locked.title}.",
            metadata={"changes": changes},
            request=request,
        )
    return locked


def retire_position(actor, position, request=None) -> Position:
    _require_uil_admin(actor)
    with transaction.atomic():
        locked = (
            Position.objects.select_for_update(of=("self",))
            .select_related("company", "created_by")
            .get(pk=position.pk)
        )
        if locked.status == Position.Status.RETIRED:
            raise DRFValidationError({"status": ["Position is already retired."]})
        locked.status = Position.Status.RETIRED
        locked.save(update_fields=["status", "updated_at"])
        record_audit(
            actor=actor,
            action="position.retired",
            entity_type="opportunities.Position",
            entity_id=locked.pk,
            summary=f"Retired position {locked.title}.",
            metadata={"from": Position.Status.ACTIVE, "to": Position.Status.RETIRED},
            request=request,
        )
    return locked


def activate_position(actor, position, request=None) -> Position:
    _require_uil_admin(actor)
    with transaction.atomic():
        locked = (
            Position.objects.select_for_update(of=("self",))
            .select_related("company", "created_by")
            .get(pk=position.pk)
        )
        if locked.status == Position.Status.ACTIVE:
            raise DRFValidationError({"status": ["Position is already active."]})
        if not locked.company.is_active:
            raise DRFValidationError(
                {"company": ["Cannot activate a position for an inactive company."]}
            )
        reserved = reserved_slots_for(locked)
        if locked.slots < reserved:
            raise DRFValidationError(
                {"slots": [f"Slots cannot be lower than the {reserved} reserved slot(s)."]}
            )
        locked.status = Position.Status.ACTIVE
        locked.save(update_fields=["status", "updated_at"])
        record_audit(
            actor=actor,
            action="position.activated",
            entity_type="opportunities.Position",
            entity_id=locked.pk,
            summary=f"Activated position {locked.title}.",
            metadata={"from": Position.Status.RETIRED, "to": Position.Status.ACTIVE},
            request=request,
        )
    return locked
