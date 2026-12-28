"""Role-scoped document reads and current-document lookups (NFR-08)."""

from django.db.models import OuterRef, Q, Subquery
from django.shortcuts import get_object_or_404
from rest_framework.exceptions import PermissionDenied

from apps.accounts.models import User
from apps.accounts.selectors import get_profile

from .models import Document


def documents_queryset():
    return Document.objects.select_related(
        "uploaded_by",
        "application",
        "placement",
        "change_request",
    )


def documents_visible_to(actor):
    """UIL Admin: all; Coordinator: own department; Student: own; Advisor: assigned.

    Advisors read documents belonging to placements with an advisor assignment row
    (active or historical) for their advisor profile (A-33). Supervisors never read
    application documents (C-03).
    """
    queryset = documents_queryset()
    role = getattr(actor, "role", None)

    if role == User.Role.UIL_ADMIN:
        return queryset
    if role == User.Role.COORDINATOR:
        profile = get_profile(actor, "coordinator_profile")
        if profile is None:
            return queryset.none()
        department_id = profile.department_id
        return queryset.filter(
            Q(application__student__program__department_id=department_id)
            | Q(placement__application__student__program__department_id=department_id)
            | Q(
                change_request__placement__application__student__program__department_id=(
                    department_id
                )
            )
        )
    if role == User.Role.STUDENT:
        return queryset.filter(
            Q(application__student__user_id=actor.pk)
            | Q(placement__application__student__user_id=actor.pk)
            | Q(change_request__placement__application__student__user_id=actor.pk)
        )
    if role == User.Role.ADVISOR:
        advisor = get_profile(actor, "advisor_profile")
        if advisor is None:
            return queryset.none()
        return queryset.filter(
            Q(placement__advisor_assignments__advisor_id=advisor.pk)
            | Q(
                application__placement__advisor_assignments__advisor_id=advisor.pk
            )
            | Q(
                change_request__placement__advisor_assignments__advisor_id=advisor.pk
            )
        ).distinct()
    if role == User.Role.SUPERVISOR:
        return queryset.none()
    raise PermissionDenied("You do not have permission to access documents.")


def get_visible_document(actor, document_id):
    return get_object_or_404(documents_visible_to(actor), pk=document_id)


def current_document_for(*, application, document_type):
    """Return the current (non-superseded) document of a type for an application, or None."""
    return (
        Document.objects.filter(
            application=application,
            document_type=document_type,
            superseded_at__isnull=True,
        )
        .order_by("-id")
        .first()
    )


def annotate_current_documents(queryset):
    """Annotate an Application queryset with current request/acceptance document ids."""
    base = Document.objects.filter(application=OuterRef("pk")).order_by("-id")
    return queryset.annotate(
        request_letter_document_id=Subquery(
            base.filter(
                document_type=Document.DocumentType.REQUEST_LETTER,
                superseded_at__isnull=True,
            ).values("id")[:1]
        ),
        acceptance_letter_document_id=Subquery(
            base.filter(
                document_type=Document.DocumentType.ACCEPTANCE_LETTER,
                superseded_at__isnull=True,
            ).values("id")[:1]
        ),
    )
