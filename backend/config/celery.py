"""Celery: background jobs (worker) and the timetable that starts them (beat). Broker: Redis (REDIS_URL).

Run: celery -A config worker -l info   |   celery -A config beat -l info
"""
import os

from celery import Celery
from celery.schedules import crontab

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.dev")

app = Celery("wildhound")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()

# Timetable (UK time, settings.CELERY_TIMEZONE). Every job is idempotent and takes a Redis lock, so a missed or
# doubled tick is harmless. More jobs join as their stages move to Django (reminders, pack matching, ...).
app.conf.beat_schedule = {
    "purge-accounts-every-6-hours": {
        "task": "apps.accounts.tasks.purge_accounts",
        "schedule": crontab(minute=17, hour="*/6"),
    },
}
