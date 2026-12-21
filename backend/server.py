"""Hosted entry point. The Emergent platform starts `uvicorn server:app` on :8001; this serves the Django backend.

On start (as the FastAPI app did): apply database migrations (an existing database built by the old Alembic schema is
recorded with --fake-initial; the schema is proven identical) and the insert-only seed, then sync the Stripe test
catalogue in the background. Never blocks boot on these.

Rollback to the FastAPI backend: `cp server_fastapi.py server.py`, rename .emergent/crons.yml to crons.yml.pending
(the FastAPI app runs its own job loops), restart the backend. Both backends work on the same database.
"""
import logging
import os
import threading

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.hosted")

import django  # noqa: E402

django.setup()

from django.core.management import call_command  # noqa: E402

logger = logging.getLogger("wildhound.boot")
try:
    call_command("migrate", fake_initial=True, interactive=False, verbosity=0)
    call_command("seed", verbosity=0)
except Exception as exc:  # requests touching the database will fail loudly instead
    logger.error("migrate/seed at start-up: %s", exc)


def _stripe_sync():
    from django.db import connection

    from apps.commerce.payments import sync_catalog_on_startup
    try:
        sync_catalog_on_startup()
    except Exception as exc:
        logger.error("stripe catalog sync: %s", exc)
    finally:
        connection.close()


threading.Thread(target=_stripe_sync, daemon=True, name="stripe-catalog-sync").start()

from config.asgi import application as app  # noqa: E402,F401
