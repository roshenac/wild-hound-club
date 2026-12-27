"""Settings shared by every environment. Everything secret or host-specific comes from environment variables
(environment variables supplied by Docker or the server)."""
import os
from pathlib import Path
from urllib.parse import unquote, urlparse

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent.parent
load_dotenv(BASE_DIR / ".env", override=False)


def env(name: str, default: str = "") -> str:
    return os.environ.get(name, default)


def env_bool(name: str, default: bool = False) -> bool:
    return env(name, str(default)).strip().lower() in ("1", "true", "yes", "on")


def env_list(name: str, default: str = "") -> list[str]:
    return [x.strip() for x in env(name, default).split(",") if x.strip()]


def database_from_url(url: str) -> dict:
    """Accept standard PostgreSQL URLs, including the asyncpg scheme used in older deployment settings."""
    u = urlparse(url)
    if not u.scheme.startswith("postgres"):
        raise ValueError("DATABASE_URL must be a PostgreSQL URL")
    options = dict(p.split("=", 1) for p in u.query.split("&") if "=" in p)
    if "ssl" in options:  # asyncpg spelling -> libpq spelling
        options["sslmode"] = options.pop("ssl")
    return {
        "ENGINE": "apps.core.db.backend",  # Django's PostgreSQL backend + the original constraint naming
        "NAME": unquote(u.path.lstrip("/")),
        "USER": unquote(u.username or ""),
        "PASSWORD": unquote(u.password or ""),
        "HOST": u.hostname or "",
        "PORT": str(u.port or 5432),
        "CONN_MAX_AGE": int(env("DB_CONN_MAX_AGE", "60")),
        "CONN_HEALTH_CHECKS": True,
        "OPTIONS": options,
    }


SECRET_KEY = env("DJANGO_SECRET_KEY")
DEBUG = False
ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.postgres",
    "rest_framework",
    "apps.core",
    "apps.data",
    "apps.accounts",
    "apps.training",
    "apps.pods",
    "apps.community",
    "apps.explore",
    "apps.commerce",
    "apps.content",
]

MIDDLEWARE = [
    "apps.core.middleware.ApiMiddleware",  # rate limits, security headers, no-store and CORS
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "apps.core.admin_auth.AdminAccessMiddleware",  # Django Admin: still a Wild Hound admin on every request
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "DIRS": [],
    "APP_DIRS": True,
    "OPTIONS": {"context_processors": [
        "django.template.context_processors.request",
        "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages",
    ]},
}]

DATABASES = {"default": database_from_url(env("DATABASE_URL"))}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 10}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# Index names in the existing schema are longer than Django's portable 30-character limit (PostgreSQL allows 63).
SILENCED_SYSTEM_CHECKS = ["models.E034"]

LANGUAGE_CODE = "en-gb"
TIME_ZONE = env("APP_TZ", "Europe/London")
USE_I18N = True
USE_TZ = True

STATIC_URL = "/django-static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

REST_FRAMEWORK = {
    # Sign-in and access levels are applied per endpoint (apps.core.access); API responses are JSON.
    "DEFAULT_AUTHENTICATION_CLASSES": [],
    "DEFAULT_PERMISSION_CLASSES": [],
    "UNAUTHENTICATED_USER": None,
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser", "rest_framework.parsers.MultiPartParser", "rest_framework.parsers.FormParser"],
    "EXCEPTION_HANDLER": "apps.core.api.exception_handler",
}
APPEND_SLASH = False
SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"
DATA_UPLOAD_MAX_MEMORY_SIZE = 110 * 1024 * 1024  # largest upload (training videos) + margin; nginx enforces too
FILE_UPLOAD_MAX_MEMORY_SIZE = 10 * 1024 * 1024
REDIS_URL = env("REDIS_URL")

# Celery (background jobs; config/celery.py). Broker = Redis; results are not stored (jobs log what they did).
CELERY_BROKER_URL = REDIS_URL or "redis://127.0.0.1:6379/0"
CELERY_TASK_IGNORE_RESULT = True
CELERY_TASK_ACKS_LATE = True             # a job interrupted by a restart runs again (jobs are idempotent)
CELERY_TASK_REJECT_ON_WORKER_LOST = True
CELERY_WORKER_PREFETCH_MULTIPLIER = 1
CELERY_TASK_TIME_LIMIT = 1800
CELERY_BROKER_CONNECTION_RETRY_ON_STARTUP = True
CELERY_TIMEZONE = TIME_ZONE

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    # HTTPX request URLs can contain single-use Authentik invitation tokens.
    "filters": {"summary": {"()": "apps.core.request_log.RequestSummary"}},
    "loggers": {
        "httpx": {"level": "WARNING"},
        **{name: {"handlers": ["requests"], "level": "WARNING", "propagate": False}
           for name in ("django.request", "django.security", "django.server")},
    },
    "formatters": {"plain": {"format": "%(asctime)s %(levelname)s %(name)s: %(message)s"}},
    "handlers": {"requests": {"class": "logging.StreamHandler", "formatter": "plain", "filters": ["summary"]},
                 "console": {"class": "logging.StreamHandler", "formatter": "plain"}},
    "root": {"handlers": ["console"], "level": env("LOG_LEVEL", "INFO")},
}

# Django Admin sessions (the only Django session use): 8 hours, ended when the browser closes; the admin role is
# re-checked on every request (apps/core/admin_auth.py).
SESSION_COOKIE_AGE = 8 * 3600
SESSION_EXPIRE_AT_BROWSER_CLOSE = True
DJANGO_ADMIN_PREFIX = "/django-admin/"  # hosted: /api/django-admin/ (config/settings/hosted.py)
LOGIN_URL = "/django-admin/login/"

# Non-container deployments supply a dedicated Fernet key or an existing secret file.
MEMBER_DATA_KEY = env("MEMBER_DATA_KEY", "")
MEMBER_KEY_FILE = env("MEMBER_KEY_FILE", "")


# Dedicated transactional mail. Never fall back to an unauthenticated local relay.
RECEIPTS_ENABLED = env_bool("WH_RECEIPTS_ENABLED")
AUTHENTIK_INVITATION_EMAIL_ENABLED = env_bool("WH_AUTHENTIK_INVITATIONS_ENABLED")
if RECEIPTS_ENABLED or AUTHENTIK_INVITATION_EMAIL_ENABLED:
    from django.core.exceptions import ImproperlyConfigured, ValidationError
    from django.core.validators import validate_email

    EMAIL_HOST = env("WH_SMTP_HOST").strip()
    EMAIL_HOST_USER = env("WH_SMTP_USER").strip()
    EMAIL_HOST_PASSWORD = env("WH_SMTP_PASSWORD")
    DEFAULT_FROM_EMAIL = env("WH_SMTP_FROM").strip()
    EMAIL_TIMEOUT = 12
    EMAIL_USE_SSL = env("WH_SMTP_SECURITY", "starttls").lower() == "ssl"
    EMAIL_USE_TLS = env("WH_SMTP_SECURITY", "starttls").lower() == "starttls"
    try:
        EMAIL_PORT = int(env("WH_SMTP_PORT", "465" if EMAIL_USE_SSL else "587"))
        validate_email(DEFAULT_FROM_EMAIL)
        if (not 0 < EMAIL_PORT < 65536 or not (EMAIL_USE_TLS or EMAIL_USE_SSL)
                or not all((EMAIL_HOST, EMAIL_HOST_USER, EMAIL_HOST_PASSWORD))):
            raise ValueError
    except (ValidationError, ValueError):
        raise ImproperlyConfigured("Check WH_SMTP settings, including sender and starttls or ssl.") from None
