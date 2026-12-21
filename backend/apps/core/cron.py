"""Platform cron webhooks for the hosted app (Emergent: `.emergent/crons.yml`), which has no Celery worker.

POST /api/cron/<job> with `Authorization: Bearer $WEBHOOK_CRON_SECRET`. The request is acknowledged at once (202) and
the job runs in the background: the same Celery task as Docker's beat timetable, run in-process here (or queued to
Celery when JOBS_RUNNER=celery). Every job holds a single-run lock and claims its rows, so a repeated or overlapping
delivery can never double-send or double-act; deliveries are also de-duplicated by X-Webhook-Id."""
import hmac
import json
import logging
import os
import threading
from collections import OrderedDict

from django.db import connection

from apps.core.api import ApiError, api_path, endpoint

logger = logging.getLogger(__name__)
JOBS = {
    "purge": "apps.accounts.tasks.purge_accounts",
    "reminders": "apps.commerce.tasks.send_reminders",
    "payments": "apps.commerce.tasks.retry_stuck_payments",
    "pods": "apps.community.tasks.pod_housekeeping",
    "matching": "apps.community.tasks.pack_matching",
}
_seen: "OrderedDict[str, None]" = OrderedDict()
_seen_lock = threading.Lock()


def _task(name: str):
    from importlib import import_module
    mod, fn = JOBS[name].rsplit(".", 1)
    return getattr(import_module(mod), fn)


def _first_delivery(run_id: str) -> bool:
    if not run_id:
        return True
    with _seen_lock:
        if run_id in _seen:
            return False
        _seen[run_id] = None
        while len(_seen) > 500:
            _seen.popitem(last=False)
        return True


def _run(name: str) -> None:
    try:
        result = _task(name).apply().get()
        logger.info("cron %s: %s", name, result)
    except Exception:
        logger.exception("cron %s failed", name)
    finally:
        connection.close()


@endpoint("POST", status=202)
def cron(request, job: str):
    # Cron endpoints must ack 2xx immediately; enqueue/background the actual work.
    secret = os.environ.get("WEBHOOK_CRON_SECRET", "")
    auth = request.headers.get("authorization", "")
    given = auth[7:] if auth.lower().startswith("bearer ") else ""
    if not secret or not given or not hmac.compare_digest(given.encode(), secret.encode()):
        raise ApiError(401, "Unauthorized")
    if job not in JOBS:
        raise ApiError(404, "Unknown job")
    try:
        envelope = json.loads(request.body or b"{}")
        if not isinstance(envelope, dict):
            raise ValueError
    except ValueError:
        raise ApiError(400, "Invalid body")
    run_id = request.headers.get("x-webhook-id") or str(envelope.get("run_id") or "")
    if not _first_delivery(run_id):
        return {"accepted": True, "duplicate": True}
    if os.environ.get("JOBS_RUNNER", "").lower() == "celery":
        _task(job).delay()
    else:
        threading.Thread(target=_run, args=(job,), daemon=True, name=f"cron-{job}").start()
    return {"accepted": True, "duplicate": False}


urlpatterns = [api_path("cron/<str:job>", cron)]
