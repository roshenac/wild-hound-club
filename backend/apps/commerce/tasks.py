"""Background jobs for bookings and payments (Celery worker, started by beat; see config/celery.py)."""
import logging

from celery import shared_task
from django.db import OperationalError

from apps.core.jobs import single_run

logger = logging.getLogger(__name__)
RETRY = dict(bind=True, autoretry_for=(OperationalError, ConnectionError), retry_backoff=60, retry_backoff_max=1800,
             max_retries=5, acks_late=True)


@shared_task(**RETRY)
def send_reminders(self):
    """In-app booking reminders for walks/assessments starting in 20–30 hours."""
    from apps.commerce.reminders import send_due_reminders
    with single_run("send_reminders") as mine:
        if not mine:
            return {"skipped": True}
        n = send_due_reminders()
        if n:
            logger.info("reminders: created %d notifications", n)
        return {"sent": n}


@shared_task(**RETRY)
def retry_stuck_payments(self):
    """Paid checkouts whose hand-over failed: retried every 10 minutes, up to the automatic limit."""
    from apps.commerce.payments import retry_stuck_payments as run
    with single_run("retry_stuck_payments", ttl=900) as mine:
        if not mine:
            return {"skipped": True}
        return {"fulfilled": run()}


@shared_task(**RETRY)
def send_receipts(self):
    from apps.commerce.receipts import deliver_batch
    return deliver_batch()
