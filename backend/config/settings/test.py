"""Automated tests: a throwaway database (pytest-django creates test_<NAME> and drops it afterwards)."""
from .base import *  # noqa: F401,F403
from .base import env

DEBUG = False
SECRET_KEY = "test-only-key"
ALLOWED_HOSTS = ["*"]
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
LOGGING["root"]["level"] = env("LOG_LEVEL", "WARNING")  # noqa: F405

CELERY_TASK_ALWAYS_EAGER = True  # jobs run inline in tests

# Test databases must never use the production key.
from cryptography.fernet import Fernet
MEMBER_DATA_KEY = Fernet.generate_key()


RECEIPTS_ENABLED = False
AUTHENTIK_INVITATION_EMAIL_ENABLED = True
DEFAULT_FROM_EMAIL = "noreply@wildhound.club"
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
