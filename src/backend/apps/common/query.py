"""Small helpers for validating list-endpoint query parameters consistently."""

from datetime import date

from rest_framework.exceptions import ValidationError


def parse_bool_param(query_params, name):
    """Parse a true/false query parameter; returns None when the parameter is absent."""
    raw = query_params.get(name)
    if raw is None or raw == "":
        return None
    lowered = raw.strip().lower()
    if lowered in {"true", "1"}:
        return True
    if lowered in {"false", "0"}:
        return False
    raise ValidationError({name: ["Use true or false."]})


def parse_date_param(query_params, name):
    """Parse an ISO Gregorian date (YYYY-MM-DD) query parameter; None when absent."""
    raw = query_params.get(name)
    if raw is None or raw == "":
        return None
    try:
        return date.fromisoformat(raw.strip())
    except ValueError as exc:
        raise ValidationError({name: ["Enter a valid date (YYYY-MM-DD)."]}) from exc


def parse_int_param(query_params, name):
    """Parse an integer query parameter; returns None when the parameter is absent."""
    raw = query_params.get(name)
    if raw is None or raw == "":
        return None
    try:
        return int(raw)
    except (TypeError, ValueError) as exc:
        raise ValidationError({name: ["Enter a valid integer."]}) from exc
