"""
Django settings for the TRACE (مفقود) project.

Sensitive values are read from a local `.env` file through python-dotenv.
See `.env.example` for every supported variable.
"""

import os
import sys
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent

load_dotenv(BASE_DIR / ".env")


def env_bool(name: str, default: bool = False) -> bool:
    """Read a boolean flag from the environment ("1", "true", "yes", "on")."""
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def env_list(name: str, default: str = "") -> list[str]:
    """Read a comma separated list from the environment."""
    return [item.strip() for item in os.getenv(name, default).split(",") if item.strip()]


# --------------------------------------------------------------------------
# Core
# --------------------------------------------------------------------------
DEBUG = env_bool("DJANGO_DEBUG", False)

SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "")
if not SECRET_KEY:
    if DEBUG:
        # Development only fallback so a fresh clone can boot. Never used in production.
        SECRET_KEY = "dev-only-insecure-key-change-me"
    else:
        raise RuntimeError("DJANGO_SECRET_KEY is missing. Copy .env.example to .env and set it.")

ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "127.0.0.1,localhost,testserver")
CSRF_TRUSTED_ORIGINS = env_list("DJANGO_CSRF_TRUSTED_ORIGINS", "")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.humanize",
    # Project apps (traceplatform itself is the settings package, not an app)
    "main.apps.MainConfig",
    "accounts.apps.AccountsConfig",
    "reports.apps.ReportsConfig",
    "matching.apps.MatchingConfig",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    # Resolves request.organization / request.membership for the signed-in user.
    "accounts.middleware.ActiveOrganizationMiddleware",
]

ROOT_URLCONF = "traceplatform.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        # App-based templates: each app keeps its own in <app>/templates/<app>/ (shared layout lives in accounts).
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "main.context_processors.site",
                "accounts.context_processors.platform",
            ],
            "builtins": ["main.templatetags.trace_tags"],
        },
    },
]

WSGI_APPLICATION = "traceplatform.wsgi.application"

# --------------------------------------------------------------------------
# Database — SQLite for development; models are PostgreSQL-ready.
# --------------------------------------------------------------------------
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / os.getenv("SQLITE_NAME", "db.sqlite3"),
    }
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# --------------------------------------------------------------------------
# Authentication
# --------------------------------------------------------------------------
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 8}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LOGIN_URL = "accounts:login"
LOGIN_REDIRECT_URL = "accounts:dashboard"
LOGOUT_REDIRECT_URL = "main:landing"

# --------------------------------------------------------------------------
# Internationalisation — Arabic first, RTL.
# --------------------------------------------------------------------------
LANGUAGE_CODE = "ar"
TIME_ZONE = os.getenv("DJANGO_TIME_ZONE", "Asia/Riyadh")
USE_I18N = True
USE_TZ = True

# --------------------------------------------------------------------------
# Static & media
# --------------------------------------------------------------------------
STATIC_URL = "static/"
# App-based static: each app keeps its files in <app>/static/<app>/ (found by AppDirectoriesFinder).
STATICFILES_DIRS = []
STATIC_ROOT = BASE_DIR / "staticfiles"

# Private uploads live with the app that owns them (storage classes in <app>/storage.py):
#   accounts/media/ (logos, avatars) · reports/media/ (report images) · matching/media/ (ownership proofs)
# Set MEDIA_DIR to keep them outside the code folder instead (MEDIA_DIR/<app>/), e.g. on a server.
# MEDIA_URL is intentionally NOT routed in urls.py — every private file is
# streamed by a view that checks organization membership first.
_MEDIA_DIR = os.getenv("MEDIA_DIR", "")
APP_MEDIA_ROOTS = {
    app: (BASE_DIR / _MEDIA_DIR / app) if _MEDIA_DIR else (BASE_DIR / app / "media")
    for app in ("accounts", "reports", "matching")
}
# Cloud uploads (django-storages → Cloudflare R2, S3-compatible). Off until all four media values are set,
# and always off in the test runner. Keys live in .env only — never in code or logs.
R2_ACCOUNT_ID = os.getenv("R2_ACCOUNT_ID", "")
R2_ACCESS_KEY_ID = os.getenv("R2_ACCESS_KEY_ID", "")
R2_SECRET_ACCESS_KEY = os.getenv("R2_SECRET_ACCESS_KEY", "")
R2_MEDIA_BUCKET = os.getenv("R2_MEDIA_BUCKET", "")    # PRIVATE bucket: report images, proofs, logos, avatars
R2_PUBLIC_BUCKET = os.getenv("R2_PUBLIC_BUCKET", "")  # PUBLIC bucket: landing videos only
R2_PUBLIC_URL = os.getenv("R2_PUBLIC_URL", "").rstrip("/")  # e.g. https://pub-xxxx.r2.dev
_TESTING = len(sys.argv) > 1 and sys.argv[1] == "test"
CLOUD_MEDIA = all([R2_ACCOUNT_ID, R2_ACCESS_KEY_ID, R2_SECRET_ACCESS_KEY, R2_MEDIA_BUCKET]) and not _TESTING
MEDIA_URL = "/media/"
MEDIA_ROOT = APP_MEDIA_ROOTS["accounts"]  # default storage (unused by the models, kept for Django internals)

# Optional CDN base for large public assets (hero video, marketing photos).
# Example: https://my-zone.b-cdn.net/trace  — used by the {% asset %} template tag.
ASSET_CDN_URL = os.getenv("ASSET_CDN_URL", "").rstrip("/")
HERO_VIDEO_URL = os.getenv("HERO_VIDEO_URL", "")
EXPLAINER_VIDEO_URL = os.getenv("EXPLAINER_VIDEO_URL", "")
INTRO_VIDEO_URL = os.getenv("INTRO_VIDEO_URL", "")
JOURNEY_VIDEO_URL = os.getenv("JOURNEY_VIDEO_URL", "")

# Upload rules (validated server side in reports/validators.py)
MAX_UPLOAD_SIZE_MB = int(os.getenv("MAX_UPLOAD_SIZE_MB", "5"))
MAX_IMAGES_PER_REPORT = int(os.getenv("MAX_IMAGES_PER_REPORT", "6"))
DATA_UPLOAD_MAX_MEMORY_SIZE = 40 * 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = 5 * 1024 * 1024

# --------------------------------------------------------------------------
# Messages → CSS classes used by the toast component
# --------------------------------------------------------------------------
from django.contrib.messages import constants as message_constants  # noqa: E402

MESSAGE_TAGS = {
    message_constants.DEBUG: "info",
    message_constants.INFO: "info",
    message_constants.SUCCESS: "success",
    message_constants.WARNING: "warning",
    message_constants.ERROR: "danger",
}

# --------------------------------------------------------------------------
# Security hardening (enabled automatically when DEBUG is off)
# --------------------------------------------------------------------------
SESSION_COOKIE_HTTPONLY = True
CSRF_COOKIE_HTTPONLY = False  # the CSRF token is read from the form, not JS
X_FRAME_OPTIONS = "DENY"
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
if not DEBUG:
    SESSION_COOKIE_SECURE = env_bool("DJANGO_SECURE_COOKIES", True)
    CSRF_COOKIE_SECURE = env_bool("DJANGO_SECURE_COOKIES", True)
    # Behind HTTPS in production; both can be disabled for a plain-HTTP local "production" test.
    SECURE_SSL_REDIRECT = env_bool("DJANGO_SSL_REDIRECT", True)
    SECURE_HSTS_SECONDS = int(os.getenv("DJANGO_HSTS_SECONDS", "3600"))
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https") if env_bool("DJANGO_BEHIND_PROXY", False) else None

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "loggers": {
        "trace": {"handlers": ["console"], "level": os.getenv("TRACE_LOG_LEVEL", "INFO")},
    },
}

# Faster password hashing in the test runner only (never used by the running site).
if len(sys.argv) > 1 and sys.argv[1] == "test":
    PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
