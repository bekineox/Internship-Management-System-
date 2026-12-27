"""UIL-managed host-organization writes with case-insensitive uniqueness and audit."""

from django.db import transaction
from rest_framework.exceptions import PermissionDenied
from rest_framework.exceptions import ValidationError as DRFValidationError

from apps.accounts.models import User
from apps.audit.services import record_audit

from .models import Company

TEXT_FIELDS = (
    "name",
    "industry",
    "location",
    "contact_person",
    "contact_email",
    "contact_phone",
)


def _require_uil_admin(actor):
    if getattr(actor, "role", None) != User.Role.UIL_ADMIN:
        raise PermissionDenied("Only the UIL Administrator can manage host organizations.")


def _ensure_company_name_unique(*, name, exclude_pk=None):
    queryset = Company.objects.filter(name__iexact=name)
    if exclude_pk is not None:
        queryset = queryset.exclude(pk=exclude_pk)
    if queryset.exists():
        raise DRFValidationError(
            {"name": ["A host organization with this name already exists."]}
        )


def create_company(actor, data, request=None) -> Company:
    _require_uil_admin(actor)
    errors = {}
    values = {}
    for field in TEXT_FIELDS:
        value = (data.get(field) or "").strip()
        if not value:
            errors[field] = ["This field may not be blank."]
        values[field] = value
    if errors:
        raise DRFValidationError(errors)

    organization_type = data.get("organization_type") or Company.OrganizationType.OTHER
    if organization_type not in Company.OrganizationType.values:
        raise DRFValidationError({"organization_type": ["Select a valid choice."]})
    is_active = bool(data.get("is_active", True))

    _ensure_company_name_unique(name=values["name"])

    with transaction.atomic():
        company = Company.objects.create(
            organization_type=organization_type,
            is_active=is_active,
            **values,
        )
        record_audit(
            actor=actor,
            action="company.created",
            entity_type="companies.Company",
            entity_id=company.pk,
            summary=f"Created host organization {company.name}.",
            metadata={
                "name": company.name,
                "organization_type": company.organization_type,
                "is_active": company.is_active,
            },
            request=request,
        )
    return company


def update_company(actor, company, data, request=None) -> Company:
    _require_uil_admin(actor)
    changes = {}

    for field in TEXT_FIELDS:
        if field not in data:
            continue
        value = (data.get(field) or "").strip()
        if not value:
            raise DRFValidationError({field: ["This field may not be blank."]})
        if value != getattr(company, field):
            changes[field] = {"from": getattr(company, field), "to": value}

    if "organization_type" in data:
        value = data.get("organization_type")
        if value not in Company.OrganizationType.values:
            raise DRFValidationError({"organization_type": ["Select a valid choice."]})
        if value != company.organization_type:
            changes["organization_type"] = {"from": company.organization_type, "to": value}

    if "is_active" in data:
        value = bool(data.get("is_active"))
        if value != company.is_active:
            changes["is_active"] = {"from": company.is_active, "to": value}

    if not changes:
        return company

    if "name" in changes:
        _ensure_company_name_unique(name=changes["name"]["to"], exclude_pk=company.pk)

    with transaction.atomic():
        for field, change in changes.items():
            setattr(company, field, change["to"])
        company.save(update_fields=[*changes.keys(), "updated_at"])
        record_audit(
            actor=actor,
            action="company.updated",
            entity_type="companies.Company",
            entity_id=company.pk,
            summary=f"Updated host organization {company.name}.",
            metadata={"changes": changes},
            request=request,
        )
    return company
