"""Automated tests: a throwaway database (pytest-django creates test_<NAME> and drops it afterwards)."""
from .base import *  # noqa: F401,F403
from .base import env

DEBUG = False
SECRET_KEY = "test-only-key"
ALLOWED_HOSTS = ["*"]
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
LOGGING["root"]["level"] = env("LOG_LEVEL", "WARNING")  # noqa: F405

CELERY_TASK_ALWAYS_EAGER = True  # jobs run inline in tests
