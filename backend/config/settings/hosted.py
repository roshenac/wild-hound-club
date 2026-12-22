"""Hosted deployment behind an HTTPS ingress. Set storage and SMTP through the environment."""
import os

os.environ.setdefault("STORAGE_BACKEND", "local")
os.environ.setdefault("EMAIL_BACKEND", "smtp")

from .base import *  # noqa: E402,F401,F403
from .base import SECRET_KEY  # noqa: E402

if not SECRET_KEY or len(SECRET_KEY) < 40:
    from django.core.exceptions import ImproperlyConfigured
    raise ImproperlyConfigured("Set DJANGO_SECRET_KEY (50+ random characters) in backend/.env")

DEBUG = False
ALLOWED_HOSTS = ["*"]  # the platform ingress decides which hosts reach the app
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
USE_X_FORWARDED_HOST = True
SECURE_SSL_REDIRECT = False  # HTTPS ends at the ingress; the platform health check calls plain http internally
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"
DJANGO_ADMIN_PREFIX = "/api/django-admin/"
STATIC_URL = "/api/django-static/"
LOGIN_URL = DJANGO_ADMIN_PREFIX + "login/"
