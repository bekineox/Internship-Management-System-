"""
Base Django settings shared by every environment.

Environment-specific modules (dev, prod, test) import from here and override
only what differs. Secrets and environment-specific values come from the
process environment or a git-ignored `.env` file at the repository root.
"""

from pathlib import Path

import dj_database_url
from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

from config.env import env, env_bool, env_list

# src/backend/config/settings/base.py -> src/backend
BASE_DIR = Path(__file__).resolve().parents[2]
# src/backend -> src -> repository root
REPO_ROOT = BASE_DIR.parents[1]

# Root `.env` is the single documented location. A backend-local `.env` overrides it for
# developers who prefer to keep services isolated. Neither file is ever committed.
load_dotenv(REPO_ROOT / ".env")
load_dotenv(BASE_DIR / ".env", override=True)

IMS_VERSION = "0.1.0"

# SECRET_KEY is intentionally read without a default. Each environment module decides
# whether a missing value is fatal (prod) or substitutes an explicitly insecure dev value.
SECRET_KEY = env("DJANGO_SECRET_KEY", default="")

DEBUG = env_bool("DJANGO_DEBUG", default=False)

ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", default=[])

# Application definition -------------------------------------------------------

DJANGO_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
]

THIRD_PARTY_APPS = [
    "corsheaders",
    "rest_framework",
    "drf_spectacular",
]

LOCAL_APPS = [
    "apps.common",
    "apps.departments",
    "apps.companies",
    "apps.notifications",
    "apps.accounts",
    "apps.audit",
    "apps.students",
    "apps.opportunities",
    "apps.applications",
    "apps.placements",
    "apps.documents",
    "apps.logbooks",
    "apps.evaluations",
    "apps.reports",
    "apps.defenses",
    "apps.grading",
]

INSTALLED_APPS = DJANGO_APPS + THIRD_PARTY_APPS + LOCAL_APPS

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "apps.common.middleware.PasswordChangeGateMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

# Database ---------------------------------------------------------------------

DATABASE_URL = env("DATABASE_URL", default="")
DATABASES: dict = {}
if DATABASE_URL:
    DATABASES = {
        "default": dj_database_url.parse(
            DATABASE_URL,
            conn_max_age=600,
            conn_health_checks=True,
        )
    }

# Authentication ---------------------------------------------------------------

# Custom user model with five roles. It is the first project model created by migration.
AUTH_USER_MODEL = "accounts.User"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# Argon2 is the primary password hasher (NFR-02). PBKDF2/Scrypt remain available so
# legacy hashes can be verified and transparently upgraded on next login.
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2SHA1PasswordHasher",
    "django.contrib.auth.hashers.ScryptPasswordHasher",
]

# Server-side database-backed sessions. No JWT, no tokens, no credentials in localStorage.
SESSION_ENGINE = "django.contrib.sessions.backends.db"
SESSION_COOKIE_NAME = "ims_sessionid"
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_AGE = 60 * 60 * 8  # 8 hours
SESSION_SAVE_EVERY_REQUEST = False
SESSION_EXPIRE_AT_BROWSER_CLOSE = True

# CSRF cookie must be readable by Axios to echo it in the X-CSRFToken header.
CSRF_COOKIE_NAME = "csrftoken"
CSRF_COOKIE_HTTPONLY = False
CSRF_COOKIE_SAMESITE = "Lax"
CSRF_TRUSTED_ORIGINS = env_list("DJANGO_CSRF_TRUSTED_ORIGINS", default=[])
CSRF_FAILURE_VIEW = "apps.common.views.csrf_failure"

# Cache (used by DRF login throttling). Production should configure a shared cache
# backend (e.g., Redis or Memcached) so limits apply across Gunicorn workers.
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "amu-ims-cache",
    }
}

# CORS -------------------------------------------------------------------------

CORS_ALLOWED_ORIGINS = env_list("CORS_ALLOWED_ORIGINS", default=[])
CORS_ALLOW_CREDENTIALS = True
CORS_ALLOW_HEADERS = [
    "accept",
    "authorization",
    "content-type",
    "origin",
    "user-agent",
    "x-csrftoken",
    "x-requested-with",
]

# Django REST Framework --------------------------------------------------------

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework.authentication.SessionAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "DEFAULT_PAGINATION_CLASS": "apps.common.pagination.StandardPagination",
    "PAGE_SIZE": 20,
    "DEFAULT_RENDERER_CLASSES": [
        "rest_framework.renderers.JSONRenderer",
    ],
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "EXCEPTION_HANDLER": "apps.common.exceptions.api_exception_handler",
    "DEFAULT_THROTTLE_RATES": {
        "login": env("LOGIN_RATE_LIMIT", default="5/min"),
    },
    "TEST_REQUEST_DEFAULT_FORMAT": "json",
}

SPECTACULAR_SETTINGS = {
    "TITLE": "AMU Internship Management System API",
    "DESCRIPTION": (
        "REST API for the Arba Minch University Faculty of Computing and Software "
        "Engineering internship management workflow. Authentication uses Django "
        "server-side sessions with CSRF protection; no tokens are issued."
    ),
    "VERSION": IMS_VERSION,
    "SERVE_INCLUDE_SCHEMA": False,
    "COMPONENT_SPLIT_REQUEST": True,
    "SORT_OPERATIONS": False,
    "ENUM_NAME_OVERRIDES": {
        "PositionStatusEnum": "apps.opportunities.models.Position.Status",
        "ApplicationStatusEnum": "apps.applications.models.Application.Status",
        "PlacementStatusEnum": "apps.placements.models.Placement.Status",
        "LogEntryTypeEnum": "apps.logbooks.models.LogEntry.EntryType",
        "AttendanceStatusEnum": "apps.logbooks.models.Attendance.Status",
        "SupervisorEvaluationStatusEnum": (
            "apps.evaluations.models.SupervisorEvaluation.Status"
        ),
        "DefenseStatusEnum": "apps.defenses.models.Defense.Status",
        "DefenseOutcomeEnum": "apps.defenses.models.Defense.Outcome",
        "FinalGradeStatusEnum": "apps.grading.models.FinalGrade.Status",
        "PlacementChangeRequestStatusEnum": (
            "apps.placements.models.PlacementChangeRequest.Status"
        ),
        "PlacementChangeRequestDecisionEnum": (
            "apps.placements.models.PlacementChangeRequest.Decision"
        ),
    },
}

# Internationalization ---------------------------------------------------------

LANGUAGE_CODE = "en-us"
TIME_ZONE = "Africa/Addis_Ababa"
USE_I18N = True
USE_TZ = True

# Static and private media -----------------------------------------------------

STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

# Uploaded documents live in a private directory. MEDIA_URL is deliberately never
# added to config/urls.py: files are only served through permission-checked views.
MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"

FRONTEND_DIST_DIR = BASE_DIR / "frontend_dist"
SERVE_FRONTEND_SPA = False
WHITENOISE_ROOT = None

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Security headers / defaults --------------------------------------------------

SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"

# Business policy settings (see docs/requirements/conflict-register.md) --------

REQUIRE_UIL_PLACEMENT_ENDORSEMENT = env_bool(
    "REQUIRE_UIL_PLACEMENT_ENDORSEMENT", default=False
)
UNEXCUSED_ABSENCE_LIMIT = int(env("UNEXCUSED_ABSENCE_LIMIT", default="10"))
SUPERVISOR_EVALUATION_GRACE_DAYS = int(env("SUPERVISOR_EVALUATION_GRACE_DAYS", default="0"))
MAX_UPLOAD_SIZE_MB = int(env("MAX_UPLOAD_SIZE_MB", default="5"))

# Logging ----------------------------------------------------------------------

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "simple": {"format": "{levelname} {asctime} {name}: {message}", "style": "{"},
    },
    "handlers": {
        "console": {"class": "logging.StreamHandler", "formatter": "simple"},
    },
    "root": {"handlers": ["console"], "level": env("DJANGO_LOG_LEVEL", default="INFO")},
}


def require_database_url() -> str:
    """Return a configured database URL or fail with an actionable message."""
    if not DATABASE_URL:
        raise ImproperlyConfigured(
            "DATABASE_URL is not set. Copy .env.example to .env and configure PostgreSQL, "
            "or export DATABASE_URL in the environment."
        )
    return DATABASE_URL
