"""Login throttles keyed independently by client IP and by attempted username."""

from django.core.exceptions import ImproperlyConfigured
from rest_framework.settings import api_settings
from rest_framework.throttling import SimpleRateThrottle


class LoginRateThrottle(SimpleRateThrottle):
    scope = "login"

    def get_rate(self):
        """Read the rate from live DRF settings so tests can override it cleanly."""
        rates = api_settings.DEFAULT_THROTTLE_RATES or {}
        rate = rates.get(self.scope)
        if rate is None:
            raise ImproperlyConfigured(
                f"No throttle rate configured for scope {self.scope!r}."
            )
        return rate

    def get_cache_key(self, request, view):
        raise NotImplementedError


class LoginIPThrottle(LoginRateThrottle):
    def get_cache_key(self, request, view):
        return self.cache_format % {
            "scope": self.scope,
            "ident": f"ip:{self.get_ident(request)}",
        }


class LoginUsernameThrottle(LoginRateThrottle):
    def get_cache_key(self, request, view):
        data = getattr(request, "data", None) or {}
        username = str(data.get("username", "")).strip().lower()
        if not username:
            return None
        return self.cache_format % {
            "scope": self.scope,
            "ident": f"user:{username}",
        }
