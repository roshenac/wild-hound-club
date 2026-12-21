"""Celery wiring: the purge job is registered and scheduled, runs through Celery, and never overlaps itself."""
import pytest

from apps.accounts import tasks
from apps.core.jobs import single_run
from apps.core.tests.test_stage1 import fakes  # noqa: F401
from config.celery import app

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("fakes")]


def test_purge_job_registered_and_scheduled():
    app.loader.import_default_modules()
    assert "apps.accounts.tasks.purge_accounts" in app.tasks
    entry = app.conf.beat_schedule["purge-accounts-every-6-hours"]
    assert entry["task"] == "apps.accounts.tasks.purge_accounts"
    assert sorted(entry["schedule"].hour) == [0, 6, 12, 18] and entry["schedule"].minute == {17}
    assert tasks.purge_accounts.acks_late and tasks.purge_accounts.max_retries == 5


def test_purge_job_runs_and_reports():
    result = tasks.purge_accounts.apply().get()  # through Celery (eager in tests)
    assert {"due", "removed", "files_retried", "payments_anonymised", "orders_anonymised", "on_hold"} <= set(result)


def test_purge_job_never_overlaps(monkeypatch):
    monkeypatch.setenv("REDIS_URL", "redis://127.0.0.1:6379/15")
    try:
        import redis
        redis.Redis.from_url("redis://127.0.0.1:6379/15").ping()
    except Exception:
        pytest.skip("no local Redis")
    with single_run("purge_accounts") as first:
        assert first
        assert tasks.purge_accounts.apply().get() == {"skipped": True}  # a second run while the first holds the lock
    assert "skipped" not in tasks.purge_accounts.apply().get()  # lock released afterwards
