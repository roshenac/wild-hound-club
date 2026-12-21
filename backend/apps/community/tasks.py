"""Background jobs for pods and Find Your Pack (Celery worker, started by beat; see config/celery.py)."""
import logging

from celery import shared_task
from django.db import OperationalError

from apps.core.jobs import single_run

logger = logging.getLogger(__name__)
RETRY = dict(bind=True, autoretry_for=(OperationalError, ConnectionError), retry_backoff=60, retry_backoff_max=1800,
             max_retries=5, acks_late=True)


@shared_task(**RETRY)
def pod_housekeeping(self):
    """Hourly: cancel under-filled pods at their start (members moved on) and keep one open pod per skill."""
    from apps.community.housekeeping import pod_housekeeping as run
    with single_run("pod_housekeeping") as mine:
        if not mine:
            return {"skipped": True}
        return run()


@shared_task(**RETRY)
def pack_matching(self):
    """Drafts packs on the 1st of each month (UTC), once per month (admins still approve before anyone is told)."""
    from apps.community.pack_admin import month_key, now, run_matching
    from apps.training.catalogue import get_config
    with single_run("pack_matching") as mine:
        if not mine:
            return {"skipped": True}
        if now().day != 1 or get_config().get("last_pack_run") == month_key():
            return {"ran": False}
        r = run_matching(month_key())
        logger.info("pack matching: %s", r)
        return {"ran": True, **(r.model_dump() if hasattr(r, "model_dump") else dict(r))}
