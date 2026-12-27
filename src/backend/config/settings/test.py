"""Settings for pytest runs.

CI provides TEST_DATABASE_URL pointing at PostgreSQL so constraint tests exercise the
real database engine. When it is absent (e.g., a developer machine without a test
PostgreSQL instance), an in-memory SQLite database is used for fast unit tests.
"""

import os
import tempfile
from pathlib import Path

import dj_database_url

from .base import *  # noqa: F403

DEBUG = False
SECRET_KEY = "test-secret-key-not-for-production-use-only"
ALLOWED_HOSTS = ["testserver", "localhost", "127.0.0.1"]

# Uploaded/generated documents never touch the repository during tests.
MEDIA_ROOT = Path(tempfile.gettempdir()) / "amu-ims-test-media"

SESSION_COOKIE_SECURE = False
CSRF_COOKIE_SECURE = False
SECURE_SSL_REDIRECT = False

PASSWORD_HASHERS = [
    # Fast hasher for most tests; Argon2-specific tests override this setting.
    "django.contrib.auth.hashers.MD5PasswordHasher",
]

# High default login rate so unrelated tests are not throttled; throttle tests override it.
REST_FRAMEWORK = {**REST_FRAMEWORK, "DEFAULT_THROTTLE_RATES": {"login": "1000/min"}}  # noqa: F405

CACHES = {  # noqa: F405
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "amu-ims-test-cache",
    }
}

_test_database_url = os.environ.get("TEST_DATABASE_URL")
if _test_database_url:
    DATABASES = {
        "default": dj_database_url.parse(
            _test_database_url, conn_max_age=0, conn_health_checks=False
        )
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": ":memory:",
        }
    }
