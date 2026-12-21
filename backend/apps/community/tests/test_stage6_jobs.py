"""Stage 6 jobs on Celery: reminders, fulfilment retry, pod housekeeping and monthly pack matching. Each is registered and
scheduled like FastAPI's loop it replaces, runs through Celery (eager in tests) and is safe to run twice."""
import datetime as dt

import pytest

from apps.accounts.tests.test_stage2 import new_dog, signin
from apps.commerce import payments, tasks as commerce_tasks
from apps.community import tasks as community_tasks
from apps.core import mailer
from apps.core.tests.test_stage1 import H, fakes  # noqa: F401
from apps.data.management.commands.seed import seed_all
from apps.data.models import Event, EventBooking, Pod, PodMember, Skill
from config.celery import app

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("fakes")]
NOW = dt.datetime.now(dt.timezone.utc)


def test_jobs_registered_and_scheduled_like_fastapi_loops():
    app.loader.import_default_modules()
    want = {"booking-reminders-hourly": ("apps.commerce.tasks.send_reminders", {5}, set(range(24))),
            "retry-stuck-payments-every-10-min": ("apps.commerce.tasks.retry_stuck_payments", set(range(0, 60, 10)), set(range(24))),
            "pod-housekeeping-hourly": ("apps.community.tasks.pod_housekeeping", {25}, set(range(24))),
            "pack-matching-every-3-hours": ("apps.community.tasks.pack_matching", {40}, set(range(0, 24, 3)))}
    for name, (task, minutes, hours) in want.items():
        entry = app.conf.beat_schedule[name]
        assert entry["task"] == task and task in app.tasks
        assert entry["schedule"].minute == minutes and entry["schedule"].hour == hours
        assert app.tasks[task].acks_late and app.tasks[task].max_retries == 5


def test_reminders_once_per_booking_only_in_the_window(client, monkeypatch):
    monkeypatch.setattr("apps.commerce.reminders.PAUSE_S", 0)
    signin(client, "user_member")
    dog = new_dog(client, "user_member")
    soon = Event.objects.create(kind="walk", title="Pendle", start_at=NOW + dt.timedelta(hours=25), duration_min=90, capacity=4)
    far = Event.objects.create(kind="walk", title="Far", start_at=NOW + dt.timedelta(hours=40), duration_min=90, capacity=4)
    off = Event.objects.create(kind="walk", title="Off", start_at=NOW + dt.timedelta(hours=24), duration_min=90, capacity=4, cancelled=True)
    for ev, status in ((soon, "confirmed"), (far, "confirmed"), (off, "confirmed"), (soon, "cancelled")):
        EventBooking.objects.create(kind="walk", event=ev, dog_id=dog["id"], owner_id="user_member", status=status)
    mailer.outbox.clear()
    assert commerce_tasks.send_reminders.apply().get() == {"sent": 1}
    assert commerce_tasks.send_reminders.apply().get() == {"sent": 0}  # the next hourly tick sends nothing again
    assert [m["subject"] for m in mailer.outbox] == ["Reminder: Pendle tomorrow"]
    assert EventBooking.objects.filter(event=soon, status="confirmed", reminder_sent=True).count() == 1


def test_failed_reminder_is_released_for_the_next_tick(client, monkeypatch):
    monkeypatch.setattr("apps.commerce.reminders.PAUSE_S", 0)
    signin(client, "user_member")
    dog = new_dog(client, "user_member")
    ev = Event.objects.create(kind="assessment", title="Day", start_at=NOW + dt.timedelta(hours=22), duration_min=60, capacity=1)
    EventBooking.objects.create(kind="assessment", event=ev, dog_id=dog["id"], owner_id="user_member", status="confirmed")

    def boom(**kw):
        raise RuntimeError("provider down")
    monkeypatch.setattr("apps.commerce.reminders.send_email", boom)
    assert commerce_tasks.send_reminders.apply().get() == {"sent": 0}
    assert EventBooking.objects.get(event=ev).reminder_sent is False


def test_retry_job_hands_over_a_stuck_payment_once(client):
    seed_all()
    signin(client, "user_member")
    dog = new_dog(client, "user_member")
    payments.tx_create({"session_id": "admin-stuck-1", "user_id": "user_member", "amount_cents": 0, "currency": "gbp", "status": "completed",
                        "payment_status": "paid", "fulfilled": False, "kind": "skill_unlock", "dog_id": dog["id"],
                        "skill_slug": "reliable-recalls", "description": "x"})
    from apps.data.models import PaymentTransaction, SkillUnlock
    PaymentTransaction.objects.filter(session_id="admin-stuck-1").update(updated_at=NOW - dt.timedelta(minutes=5))
    assert commerce_tasks.retry_stuck_payments.apply().get() == {"fulfilled": 1}
    assert commerce_tasks.retry_stuck_payments.apply().get() == {"fulfilled": 0}
    assert SkillUnlock.objects.filter(dog_id=dog["id"], skill_slug_id="reliable-recalls").count() == 1


def test_housekeeping_opens_one_upcoming_monday_pod_per_skill_and_is_idempotent():
    seed_all()
    Pod.objects.all().delete()
    community_tasks.pod_housekeeping.apply().get()
    skills = Skill.objects.filter(active=True).count()
    pods = list(Pod.objects.all())
    assert len(pods) == skills and all(p.auto_created and p.start_date.weekday() == 0 for p in pods)
    assert all(p.start_date >= dt.date.today() + dt.timedelta(days=7) for p in pods)
    community_tasks.pod_housekeeping.apply().get()
    assert Pod.objects.count() == skills  # a second run creates nothing more


def test_housekeeping_moves_the_only_member_of_an_underfilled_pod(client):
    seed_all()
    signin(client, "user_member")
    dog = new_dog(client, "user_member")
    community_tasks.pod_housekeeping.apply().get()
    skill = Skill.objects.filter(active=True).first()
    pod = Pod.objects.create(name="Tiny", category="Recall", skill_slug_id=skill.slug, start_date=dt.date.today(), duration_weeks=4,
                             capacity=5, weekly_target_sessions=3)
    PodMember.objects.create(pod=pod, user_id="user_member", dog_id=dog["id"], status="active")
    assert community_tasks.pod_housekeeping.apply().get() == {"cancelled": 1, "moved": 1}
    assert community_tasks.pod_housekeeping.apply().get() == {"cancelled": 0, "moved": 0}
    pod.refresh_from_db()
    assert (pod.cancelled, pod.cancel_reason) == (True, "not_enough_members")
    assert PodMember.objects.filter(user_id="user_member", status="active").exclude(pod=pod).count() == 1


def test_pack_matching_only_on_the_first_and_once_a_month(monkeypatch):
    from apps.community import pack_admin
    calls = []
    monkeypatch.setattr(pack_admin, "run_matching", lambda month: calls.append(month) or pack_admin.set_config(last_pack_run=month) or {"drafts": 0})
    monkeypatch.setattr(pack_admin, "now", lambda: dt.datetime(2027, 3, 2, 9, tzinfo=dt.timezone.utc))
    assert community_tasks.pack_matching.apply().get() == {"ran": False}
    monkeypatch.setattr(pack_admin, "now", lambda: dt.datetime(2027, 3, 1, 9, tzinfo=dt.timezone.utc))
    monkeypatch.setattr(pack_admin, "month_key", lambda d=None: "2027-03")
    assert community_tasks.pack_matching.apply().get() == {"ran": True, "drafts": 0}
    assert community_tasks.pack_matching.apply().get() == {"ran": False}  # later ticks that day do nothing
    assert calls == ["2027-03"]
