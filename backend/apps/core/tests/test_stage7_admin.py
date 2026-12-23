"""Stage 7: Django Admin uses the local account session; role is rechecked on every request."""
import pytest

from apps.accounts.tests.test_stage2 import new_dog, signin
from apps.core.tests.test_stage1 import H, fakes  # noqa: F401
from apps.data.models import Adventure, AdventureReview, Notification, ShopOrder, User, WaitlistEntry

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("fakes")]


def admin_session(client, who="user_admin"):
    from django.contrib.auth import get_user_model
    client.force_login(get_user_model().objects.get(username=who))
    from time import time
    session = client.session
    session["whc_verified_at"] = int(time())
    session.save()
    return client.get("/django-admin/login/?next=/django-admin/data/user/")


def test_sign_in_needs_a_local_admin_session(client):
    signin(client, "user_admin"), signin(client, "user_member")
    r = client.get("/django-admin/")
    assert r.status_code == 302 and r["Location"].startswith("/django-admin/login/")
    r = client.get("/django-admin/login/")
    assert r.status_code == 200 and b"Sign in first" in r.content and b"/sign-in?redirect_url=" in r.content
    assert b"Sign in first" in client.get("/django-admin/login/").content
    assert client.get("/django-admin/login/", **H("user_member")).status_code == 403
    assert client.get("/django-admin/data/user/").status_code == 302  # still not in
    r = admin_session(client)
    assert (r.status_code, r["Location"]) == (302, "/django-admin/data/user/")
    assert client.get("/django-admin/data/user/").status_code == 200
    from django.contrib.auth import get_user_model
    u = get_user_model().objects.get(username="user_admin")
    assert u.is_staff and u.has_usable_password()


def test_open_redirects_are_refused(client):
    signin(client, "user_admin")
    for bad in ("https://evil.example/", "//evil.example/x", "/api/me"):
        assert client.get(f"/django-admin/login/?next={bad}", **H("user_admin"))["Location"] == "/django-admin/"


def test_demotion_or_pending_deletion_ends_access_on_the_next_request(client):
    signin(client, "user_admin")
    admin_session(client)
    assert client.get("/django-admin/").status_code == 200
    User.objects.filter(user_id="user_admin").update(role="member")
    assert client.get("/django-admin/").status_code == 302
    User.objects.filter(user_id="user_admin").update(role="admin")
    admin_session(client)
    from django.utils import timezone
    User.objects.filter(user_id="user_admin").update(deletion_scheduled_for=timezone.now())
    assert client.get("/django-admin/data/dog/").status_code == 302


def test_nothing_can_be_deleted_or_added_and_money_is_read_only(client):
    signin(client, "user_admin"), signin(client, "user_member")
    dog = new_dog(client, "user_member")
    admin_session(client)
    assert client.get(f"/django-admin/data/dog/{dog['id']}/delete/").status_code in (302, 403)
    assert client.get("/django-admin/data/dog/add/").status_code == 403
    r = client.post("/django-admin/data/dog/", {"action": "delete_selected", "_selected_action": [dog["id"]]})
    assert r.status_code in (200, 302)
    from apps.data.models import Dog
    assert Dog.objects.filter(id=dog["id"]).exists()
    from apps.commerce import payments
    payments.tx_create({"session_id": "cs_test_ro", "user_id": "user_member", "amount_cents": 499, "currency": "gbp",
                        "status": "completed", "payment_status": "paid", "fulfilled": True, "kind": "membership"})
    from apps.data.models import PaymentTransaction
    tx = PaymentTransaction.objects.get(session_id="cs_test_ro")
    page = client.get(f"/django-admin/data/paymenttransaction/{tx.id}/change/")
    assert page.status_code == 200 and b'name="_save"' not in page.content  # view only
    assert client.post(f"/django-admin/data/paymenttransaction/{tx.id}/change/", {"amount_cents": 1}).status_code == 403
    r = client.post(f"/django-admin/data/dog/{dog['id']}/change/", {"name": "Renamed", "breed": "Collie", "date_of_birth": ""})
    assert r.status_code == 302 and Dog.objects.get(id=dog["id"]).name == "Renamed"


def test_keep_at_least_one_admin(client):
    signin(client, "user_admin"), signin(client, "user_member")
    admin_session(client)
    client.post("/django-admin/data/user/", {"action": "make_member", "_selected_action": ["user_admin"]})
    assert User.objects.get(user_id="user_admin").role == "admin"
    client.post("/django-admin/data/user/", {"action": "make_admin", "_selected_action": ["user_member"]})
    assert User.objects.get(user_id="user_member").role == "admin"


def test_order_status_tells_the_customer_like_the_app(client):
    signin(client, "user_admin"), signin(client, "user_member")
    o = ShopOrder.objects.create(user_id="user_member", customer_name="Molly", customer_email="m@example.org", subtotal_pence=300,
                                 delivery_pence=395, total_pence=695, status="paid", address={})
    admin_session(client)
    url = f"/django-admin/data/shoporder/{o.id}/change/"
    assert client.post(url, {"status": "dispatched", "note": "  Royal Mail  "}).status_code == 302
    client.post(url, {"status": "dispatched", "note": "again"})
    o.refresh_from_db()
    assert (o.status, o.note) == ("dispatched", "again")
    assert Notification.objects.filter(user_id="user_member", text="Your Wild Hound order is dispatched.").count() == 1
    assert client.post(url, {"status": "lost"}).status_code == 200  # not a valid status: form error
    o.refresh_from_db()
    assert o.status == "dispatched"


def test_review_and_waitlist_actions_use_the_app_rules(client):
    signin(client, "user_admin"), signin(client, "user_member")
    a = Adventure.objects.create(title="Fell")
    r = AdventureReview.objects.create(adventure=a, user_id="user_member", rating=5)
    w = WaitlistEntry.objects.create(name="Ann", email="ann@example.org")
    admin_session(client)
    client.post("/django-admin/data/adventurereview/", {"action": "approve", "_selected_action": [r.id]})
    r.refresh_from_db()
    assert r.status == "approved"
    assert Notification.objects.filter(user_id="user_member", text__contains="is now live").count() == 1
    client.post("/django-admin/data/waitlistentry/", {"action": "remove", "_selected_action": [w.id]})
    w.refresh_from_db()
    assert w.removed and w.removed_at


def test_cron_webhooks_need_the_secret_ack_at_once_and_ignore_repeats(client, monkeypatch):
    from apps.core import cron
    monkeypatch.setenv("WEBHOOK_CRON_SECRET", "s" * 40)
    ran = []
    monkeypatch.setattr(cron, "_run", lambda name: ran.append(name))
    monkeypatch.setattr(cron.threading, "Thread", lambda target, args, daemon, name: type("T", (), {"start": lambda self: target(*args)})())
    cron._seen.clear()
    ok = {"HTTP_AUTHORIZATION": "Bearer " + "s" * 40, "content_type": "application/json"}
    assert client.post("/api/cron/reminders", {}, content_type="application/json").status_code == 401
    assert client.post("/api/cron/reminders", {}, content_type="application/json", HTTP_AUTHORIZATION="Bearer wrong").status_code == 401
    assert client.post("/api/cron/nope", {}, **ok).status_code == 404
    assert client.post("/api/cron/reminders", "[1]", **ok).status_code == 400
    r = client.post("/api/cron/reminders", {"run_id": "r1"}, **ok, HTTP_X_WEBHOOK_ID="r1")
    assert (r.status_code, r.json()) == (202, {"accepted": True, "duplicate": False})
    assert client.post("/api/cron/reminders", {}, **ok, HTTP_X_WEBHOOK_ID="r1").json()["duplicate"] is True
    client.post("/api/cron/pods", {}, **ok, HTTP_X_WEBHOOK_ID="r2")
    assert ran == ["reminders", "pods"]
    monkeypatch.delenv("WEBHOOK_CRON_SECRET")
    assert client.post("/api/cron/pods", {}, **ok, HTTP_X_WEBHOOK_ID="r3").status_code == 401  # no secret set: refuse


def test_every_cron_job_runs_its_celery_task(monkeypatch):
    from apps.core import cron
    for name in cron.JOBS:
        assert cron._task(name).name == cron.JOBS[name]
