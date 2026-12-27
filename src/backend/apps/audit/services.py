"""Audit trail helper. Callers invoke this inside the same transaction as the action."""

import ipaddress

from .models import AuditLog


def _client_ip(request):
    if request is None:
        return None
    meta = getattr(request, "META", {})
    candidate = meta.get("HTTP_X_FORWARDED_FOR", "").split(",")[0].strip()
    if not candidate:
        candidate = meta.get("REMOTE_ADDR", "").strip()
    if not candidate:
        return None
    try:
        return str(ipaddress.ip_address(candidate))
    except ValueError:
        return None


def record_audit(
    *,
    actor=None,
    action: str,
    entity_type: str,
    entity_id="",
    summary: str = "",
    metadata: dict | None = None,
    request=None,
    actor_role: str | None = None,
):
    """Create an immutable audit row.

    `actor_role` defaults to the actor's current role, or "ANONYMOUS" when no
    authenticated actor is present. System tasks should pass actor_role="SYSTEM".
    """
    authenticated_actor = None
    if actor is not None and getattr(actor, "is_authenticated", False):
        authenticated_actor = actor
    if actor_role is None:
        actor_role = authenticated_actor.role if authenticated_actor else "ANONYMOUS"

    user_agent = ""
    if request is not None:
        user_agent = getattr(request, "META", {}).get("HTTP_USER_AGENT", "")[:255]

    return AuditLog.objects.create(
        actor=authenticated_actor,
        actor_role=actor_role,
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id) if entity_id is not None else "",
        summary=summary,
        metadata=metadata or {},
        ip_address=_client_ip(request),
        user_agent=user_agent,
    )
