"""Local development settings. Never use these values in production."""

from django.core.exceptions import ImproperlyConfigured

from config.env import env_bool, env_list

from .base import *  # noqa: F403
from .base import SECRET_KEY, require_database_url

DEBUG = env_bool("DJANGO_DEBUG", default=True)

# Explicitly insecure fallback so `manage.py check` works before `.env` is created.
# Production settings refuse this value.
SECRET_KEY = SECRET_KEY or "django-insecure-dev-only-key-change-me"

if not DEBUG:
    raise ImproperlyConfigured("config.settings.dev must be used with DJANGO_DEBUG=true.")

require_database_url()

ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", default=["localhost", "127.0.0.1"])

# Development runs over plain HTTP on localhost (Vite proxies /api to Django).
SESSION_COOKIE_SECURE = False
CSRF_COOKIE_SECURE = False
SECURE_SSL_REDIRECT = False
