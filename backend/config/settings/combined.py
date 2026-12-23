"""Single-server Docker defaults. Configure the environment before prod imports base."""
import os
import secrets
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import quote, urlsplit

from django.core.exceptions import ImproperlyConfigured

import stripe_config


def _secret(path):
    supplied = os.environ.get("DJANGO_SECRET_KEY")
    if supplied and len(supplied) < 40:
        raise ImproperlyConfigured("Existing DJANGO_SECRET_KEY is too short")
    if not path.exists():
        # Publish only a complete 0600 file. Concurrent starts cannot overwrite the winner.
        with NamedTemporaryFile(dir=path.parent, mode="w") as temp:
            temp.write(supplied or secrets.token_hex(64))
            temp.flush()
            os.fsync(temp.fileno())
            try:
                os.link(temp.name, path)
            except FileExistsError:
                pass
    saved = path.read_text()
    if len(saved) < 40 or (supplied and saved != supplied):
        raise ImproperlyConfigured("Check the persisted Django secret and existing DJANGO_SECRET_KEY")
    return saved


def _configure():
    env = os.environ
    origin = env.get("APP_URL", "").strip().rstrip("/")
    url = urlsplit(origin)
    local = url.hostname in ("localhost", "127.0.0.1", "::1")
    if (not url.hostname or url.username is not None or url.path or url.query or url.fragment
            or "*" in origin or any(c.isspace() for c in origin)
            or not (url.scheme == "https" or (local and url.scheme == "http"))):
        raise ImproperlyConfigured("APP_URL must be an HTTPS origin or a local HTTP origin")
    if url.port == 0:
        raise ImproperlyConfigured("Invalid APP_URL port")
    env["APP_URL"] = origin
    env.setdefault("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1,[::1]" if local else url.hostname)
    env.setdefault("CSRF_TRUSTED_ORIGINS", origin)
    env.setdefault("CORS_ORIGINS", origin)
    env.setdefault("AUTHENTIK_REDIRECT_URI", origin + "/api/auth/callback")
    env.setdefault("AUTHENTIK_LOGOUT_REDIRECT_URI", origin + "/sign-in")
    if local and url.scheme == "http":
        env.setdefault("DJANGO_SECURE_SSL_REDIRECT", "false")
    env.setdefault("STORAGE_BACKEND", "local")
    env.setdefault("STORAGE_LOCAL_DIR", "/data/storage")

    if not env.get("DATABASE_URL"):
        if not env.get("POSTGRES_PASSWORD"):
            raise ImproperlyConfigured("Set POSTGRES_PASSWORD or DATABASE_URL")
        user = quote(env.get("POSTGRES_USER") or "wildhound", safe="")
        password = quote(env["POSTGRES_PASSWORD"], safe="")
        database = quote(env.get("POSTGRES_DB") or "wildhound", safe="")
        env["DATABASE_URL"] = f"postgresql://{user}:{password}@postgres:5432/{database}"
    redis_id = env.get("REDIS_ID") or "0"
    if redis_id not in {str(i) for i in range(16)}:
        raise ImproperlyConfigured("REDIS_ID must be 0 through 15")
    env["REDIS_URL"] = f"redis://redis:6379/{redis_id}"
    env["DJANGO_SECRET_KEY"] = _secret(Path("/data/.django-secret"))
    stripe_config.load()


_configure()
from .prod import *  # noqa: E402,F401,F403

MEMBER_KEY_FILE = MEMBER_KEY_FILE or "/data/.member-key"
