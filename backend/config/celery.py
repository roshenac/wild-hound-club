"""Celery: background jobs (worker) and the timetable that starts them (beat). Broker: Redis (REDIS_URL).

Run: celery -A config worker -l info   |   celery -A config beat -l info
"""
import os

from celery import Celery
from celery.schedules import crontab

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.combined")

app = Celery("wildhound")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()

# Timetable (UK time, settings.CELERY_TIMEZONE). Every job is idempotent and takes a Redis lock, so a missed or
# doubled tick is harmless. These scheduled jobs run through Celery beat, separate from the web process.
app.conf.beat_schedule = {
    "purchase-receipts": {
        "task": "apps.commerce.tasks.send_receipts",
        "schedule": crontab(minute="*"),
    },
    "purge-accounts-every-6-hours": {
        "task": "apps.accounts.tasks.purge_accounts",
        "schedule": crontab(minute=17, hour="*/6"),
    },
    "booking-reminders-hourly": {  # FastAPI: reminder_loop, hourly
        "task": "apps.commerce.tasks.send_reminders",
        "schedule": crontab(minute=5),
    },
    "retry-stuck-payments-every-10-min": {  # FastAPI: fulfilment_retry_loop, every 10 minutes
        "task": "apps.commerce.tasks.retry_stuck_payments",
        "schedule": crontab(minute="*/10"),
    },
    "pod-housekeeping-hourly": {  # FastAPI: housekeeping_loop, hourly
        "task": "apps.community.tasks.pod_housekeeping",
        "schedule": crontab(minute=25),
    },
    "pack-matching-every-3-hours": {  # FastAPI: matching_loop, every 3 hours; acts only on the 1st, once a month
        "task": "apps.community.tasks.pack_matching",
        "schedule": crontab(minute=40, hour="*/3"),
    },
}
