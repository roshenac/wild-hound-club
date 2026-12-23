"""Background jobs for accounts (run by the Celery worker, started by Celery beat; see config/celery.py)."""
import logging

from celery import shared_task
from django.db import OperationalError

from apps.accounts.purge import purge_due
from apps.core.jobs import single_run

logger = logging.getLogger(__name__)


@shared_task(bind=True, autoretry_for=(OperationalError, ConnectionError), retry_backoff=60, retry_backoff_max=1800,
             max_retries=5, acks_late=True)
def purge_accounts(self):
    """Accounts past their 30-day grace period, file erasures to retry, and six-year anonymisation. Idempotent."""
    with single_run("purge_accounts") as mine:
        if not mine:
            logger.info("purge_accounts: previous run still going; skipped")
            return {"skipped": True}
        from datetime import timedelta
        from django.utils import timezone
        from apps.data.models import AccountAccess
        AccountAccess.objects.filter(created_at__lt=timezone.now() - timedelta(days=90)).delete()
        result = purge_due()
        logger.info("purge_accounts: %s", " ".join(f"{k}={v}" for k, v in result.items()))
        return result
