"""Stage 5: payments, bookings and shop (apps/commerce). Offline: Stripe is never called here (checkout sessions and
the webhook signature are exercised against Stripe's test mode by the parity run). Everything lives in pytest's own
database."""
import datetime as dt
import hashlib
import hmac
import json
import re
import time
from pathlib import Path
from threading import Thread  # the real class: the fakes fixture swaps threading.Thread for an inline one

import pytest

from apps.accounts.tests.test_stage2 import new_dog, signin
from apps.commerce import payments, shop
from apps.commerce.bookings import hold_place
from apps.core.tests.test_stage1 import H, fakes  # noqa: F401
from apps.data.management.commands.seed import seed_all
from apps.data.models import (Event, EventBooking, Notification, PaymentTransaction, PointsEntry, ShopOrder, ShopProduct,
                              ShopProductSize, SkillUnlock, User)

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("fakes")]
J = "application/json"
NOW = dt.datetime.now(dt.timezone.utc)


@pytest.fixture(autouse=True)
def test_origin(monkeypatch):
    monkeypatch.setenv("APP_URL", "http://testserver")



def test_terms_version_matches_react():
    source = Path("/app/frontend/src/pages/Legal.tsx")
    if source.exists():
        bundle_text = source.read_text()
    else:
        bundle_text = "\n".join(path.read_text(errors="ignore") for path in Path("/usr/share/nginx/html/assets").glob("*.js"))
    assert payments.TERMS_VERSION in bundle_text


def paid_tx(sid, uid, **kw):
    payments.tx_create({"session_id": sid, "user_id": uid, "amount_cents": 499, "currency": "gbp", "status": "initiated",
                        "payment_status": "pending", "fulfilled": False, **kw})


@pytest.mark.django_db(transaction=True)
def test_unlock_is_handed_over_exactly_once_even_when_concurrent(client):
    seed_all()
    signin(client, "user_member")
    dog = new_dog(client, "user_member")
    paid_tx("cs_test_1", "user_member", kind="skill_unlock", dog_id=dog["id"], skill_slug="reliable-recalls", description="x")
    s = {"id": "cs_test_1", "payment_status": "paid", "amount_total": 499, "payment_intent": "pi_1"}
    results = []
    threads = [Thread(target=lambda: results.append(payments.mark_paid(s))) for _ in range(4)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert payments.mark_paid(s) is False  # a redelivered webhook later on does nothing
    assert results.count(True) == 1
    assert SkillUnlock.objects.filter(dog_id=dog["id"], skill_slug_id="reliable-recalls").count() == 1
    assert PointsEntry.objects.filter(source_key=f"unlock:{dog['id']}:reliable-recalls").count() == 1
    tx = PaymentTransaction.objects.get(session_id="cs_test_1")
    assert (tx.fulfilled, tx.status, tx.amount_paid_cents, tx.stripe_payment_intent_id) == (True, "completed", 499, "pi_1")


def test_failed_hand_over_is_recorded_and_retried(client, monkeypatch):
    seed_all()
    signin(client, "user_member"), signin(client, "user_admin")
    dog = new_dog(client, "user_member")
    paid_tx("admin-retry", "user_member", kind="skill_unlock", dog_id=dog["id"], skill_slug="reliable-recalls", description="TEST")
    real = payments.fulfil
    monkeypatch.setattr(payments, "fulfil", lambda tx, s: (_ for _ in ()).throw(RuntimeError("storage down")))
    assert payments.mark_paid({"id": "admin-retry"}) is False
    stuck = client.get("/api/admin/payments/stuck", **H("user_admin")).json()
    assert [(x["session_id"], x["attempts"], x["error"]) for x in stuck] == [("admin-retry", 1, "storage down")]
    assert client.post("/api/admin/payments/admin-retry/retry", **H("user_admin")).json() == {"detail": "Still not fulfilled: storage down"}
    monkeypatch.setattr(payments, "fulfil", real)
    r = client.post("/api/admin/payments/admin-retry/retry", **H("user_admin"))
    assert r.status_code == 200 and r.json()["fulfilled"] is True
    assert client.get("/api/admin/payments/stuck", **H("user_admin")).json() == []
    url = "/api/payments/status/admin-retry"
    assert client.get(url).status_code == 401
    assert client.get(url, **H("user_admin")).status_code == 404
    assert client.get(url, **H("user_member")).json()["fulfilled"] is True


def signed(body: dict, secret="whsec_test"):
    payload, t = json.dumps(body), int(time.time())
    return payload, f"t={t},v1={hmac.new(secret.encode(), f'{t}.{payload}'.encode(), hashlib.sha256).hexdigest()}"


def test_webhook_signature_expiry_and_refund_restock(client, monkeypatch):
    seed_all()
    monkeypatch.setenv("STRIPE_SECRET_KEY", "sk_test_fake")
    monkeypatch.setenv("STRIPE_WEBHOOK_SECRET", "whsec_test")
    signin(client, "user_member")
    hook = lambda body, sig=None: client.post("/api/stripe/webhook", data=signed(body)[0], content_type=J,  # noqa: E731
                                              HTTP_STRIPE_SIGNATURE=sig or signed(body)[1])
    ev = {"id": "evt_1", "object": "event", "type": "checkout.session.completed", "data": {"object": {"id": "cs_x"}}}
    assert hook(ev, sig="t=1,v1=forged").json() == {"detail": "Invalid event"}
    # a sized shop order: stock comes off once; a full refund in Stripe puts it back and tells the member once
    lines = [{"product_id": "whc-hoodie", "size": "M", "name": "Wild Hound Hoodie (M)", "quantity": 2, "unit_gbp": 45.0}]
    paid_tx("cs_shop", "user_member", kind="shop", lines=lines, subtotal_pence=9000, delivery_pence=395, description="2× hoodie")
    before = ShopProductSize.objects.get(product_id="whc-hoodie", size="M").stock
    done = {**ev, "data": {"object": {"id": "cs_shop", "payment_status": "paid", "amount_total": 9395, "payment_intent": "pi_shop",
                                      "customer_details": {"email": "member@example.com"},
                                      "collected_information": {"shipping_details": {"name": "Ann T", "address": {"line1": "1 Fell Lane", "postal_code": "BB7 1AA", "country": "GB"}}}}}}
    for _ in range(2):
        assert hook(done).json() == {"received": True}
    order = ShopOrder.objects.get(session_id="cs_shop")
    assert (order.total_pence, order.address, order.status) == (9395, "Ann T, 1 Fell Lane, BB7 1AA, GB", "paid")
    assert ShopProductSize.objects.get(product_id="whc-hoodie", size="M").stock == before - 2
    refund = {"id": "evt_2", "object": "event", "type": "charge.refunded",
              "data": {"object": {"payment_intent": "pi_shop", "refunded": True, "amount_refunded": 9395}}}
    for _ in range(2):
        hook(refund)
    order.refresh_from_db()
    assert (order.status, order.stock_restored) == ("refunded", True)
    assert ShopProductSize.objects.get(product_id="whc-hoodie", size="M").stock == before
    assert Notification.objects.filter(user_id="user_member", text__contains="refund for your Wild Hound order").count() == 1
    # an expired checkout releases the booking hold, never a paid one
    e = Event.objects.create(kind="assessment", title="TEST", start_at=NOW + dt.timedelta(days=5), duration_min=60, capacity=1)
    dog = new_dog(client, "user_member")
    assert hold_place(e.id, "assessment", dog["id"], "user_member", "7f0c6a2e-0000-4c39-9b1a-1a2b3c4d5e61", 4000) == "ok"
    paid_tx("cs_hold", "user_member", kind="assessment", booking_id="7f0c6a2e-0000-4c39-9b1a-1a2b3c4d5e61")
    hook({**ev, "type": "checkout.session.expired", "data": {"object": {"id": "cs_hold"}}})
    b = EventBooking.objects.get(id="7f0c6a2e-0000-4c39-9b1a-1a2b3c4d5e61")
    assert (b.status, b.cancel_reason) == ("cancelled", "checkout_expired")
    # subscription updates keep the membership in step
    User.objects.filter(user_id="user_member").update(stripe_subscription_id="sub_1")
    hook({**ev, "type": "customer.subscription.updated", "data": {"object": {"id": "sub_1", "status": "past_due"}}})
    assert User.objects.get(user_id="user_member").membership_status == "past_due"


@pytest.mark.django_db(transaction=True)
def test_stock_never_goes_below_zero_and_holds_respect_capacity(client):
    seed_all()
    ShopProduct.objects.filter(id="whc-mug").update(stock=3)
    results = []
    threads = [Thread(target=lambda: results.append(shop.take_stock("whc-mug", "", 1))) for _ in range(6)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert results.count(True) == 3 and ShopProduct.objects.get(id="whc-mug").stock == 0
    signin(client, "user_member"), signin(client, "user_other")
    d1, d2 = new_dog(client, "user_member"), new_dog(client, "user_other")
    e = Event.objects.create(kind="walk", title="TEST", start_at=NOW + dt.timedelta(days=5), duration_min=60, capacity=1)
    assert hold_place(e.id, "walk", d1["id"], "user_member", "7f0c6a2e-0000-4c39-9b1a-1a2b3c4d5e62", 2500) == "ok"
    assert hold_place(e.id, "walk", d1["id"], "user_member", "7f0c6a2e-0000-4c39-9b1a-1a2b3c4d5e63", 2500) == "duplicate"
    assert hold_place(e.id, "walk", d2["id"], "user_other", "7f0c6a2e-0000-4c39-9b1a-1a2b3c4d5e64", 2500) == "full"
    # an abandoned checkout hold frees the place after 35 minutes
    EventBooking.objects.filter(event_id=e.id).update(created_at=NOW - dt.timedelta(minutes=36))
    assert hold_place(e.id, "walk", d2["id"], "user_other", "7f0c6a2e-0000-4c39-9b1a-1a2b3c4d5e65", 2500) == "ok"


def test_free_member_walk_booking_cancel_and_refund_window(client):
    seed_all()
    signin(client, "user_member"), signin(client, "user_admin")
    User.objects.filter(user_id="user_member").update(membership_status="active")
    dog = new_dog(client, "user_member")
    body = {"dog_id": dog["id"], "origin_url": "http://testserver", "terms_version": payments.TERMS_VERSION}
    soon = Event.objects.create(kind="walk", title="Soon", start_at=NOW + dt.timedelta(hours=30), duration_min=60, capacity=5)
    r = client.post(f"/api/events/{soon.id}/book", body, content_type=J, **H("user_member"))
    assert r.json().get("status") == "confirmed", r.json()
    bid = r.json()["booking_id"]
    assert PointsEntry.objects.get(source_key=f"booking:{bid}").points == 12
    # paid bookings inside 48 hours are cancelled without a refund (no Stripe call)
    EventBooking.objects.filter(id=bid).update(paid=True, payment_intent="pi_x")
    r = client.post(f"/api/bookings/walk/{bid}/cancel", **H("user_member"))
    assert r.json() == {"refunded": False, "message": "Booking cancelled. Cancellations within 48 hours of the start aren't refunded."}
    assert PointsEntry.objects.get(source_key=f"booking-cancel:{bid}").points == -12  # booking points taken back
    assert client.post(f"/api/bookings/walk/{bid}/cancel", **H("user_member")).json() == {"detail": "Booking not found"}
    # terms must be accepted; the origin must be this site
    assert client.post(f"/api/events/{soon.id}/book", {**body, "terms_version": ""}, content_type=J, **H("user_member")).json() == {
        "detail": "Please accept the Terms & Conditions to continue"}
    assert client.post(f"/api/events/{soon.id}/book", {**body, "origin_url": "https://evil.example"}, content_type=J,
                       **H("user_member")).json() == {"detail": "Invalid origin_url"}


@pytest.mark.parametrize("kind,field", [("membership", "immediate_service"), ("skill_unlock", "digital_consent")])
def test_checkout_requires_specific_consent(client, kind, field, monkeypatch):
    from types import SimpleNamespace as NS
    cookie = H("user_member")
    path = "/api/payments/checkout"
    body = {"kind": kind, "terms_version": payments.TERMS_VERSION, "origin_url": "http://testserver"}
    assert client.post(path, body, content_type=J, **cookie).status_code == 400
    wrong = "digital_consent" if kind == "membership" else "immediate_service"
    assert client.post(path, {**body, wrong: True}, content_type=J, **cookie).status_code == 400
    assert client.post(path, {**body, field: "yes"}, content_type=J, **cookie).status_code == 422
    assert not PaymentTransaction.objects.exists()
    body[field] = True
    assert client.post(path, {**body, "origin_url": "http://testserver:9090"}, content_type=J, **cookie).status_code == 400
    monkeypatch.setenv("STRIPE_SECRET_KEY", "test-only")
    sessions = []

    def capture_session(kwargs, tax_mode):
        sessions.append(kwargs)
        return NS(id="receipt", url="https://example.org/pay")

    monkeypatch.setattr(payments, "create_session", capture_session)
    if kind == "membership":
        def unexpected_lookup(**kwargs):
            pytest.fail("Membership checkout must use inline recurring pricing")
        monkeypatch.setattr(payments.stripe.Price, "list", unexpected_lookup)
    else:
        price = NS(product=NS(name=payments.CATALOG[1]["name"]), currency="gbp",
                   unit_amount=1, id="price", recurring=None)
        monkeypatch.setattr(payments.stripe.Price, "list", lambda **kw: NS(data=[price]))
        assert client.post(path, body, content_type=J, **cookie).status_code == 503
        assert not sessions and not PaymentTransaction.objects.exists()
        price.unit_amount = payments.PRICE_PENCE[kind]
        seed_all()
        body.update(dog_id=new_dog(client, "user_member")["id"], skill_slug="reliable-recalls")
    assert client.post(path, body, content_type=J, **cookie).status_code == 200
    payment = PaymentTransaction.objects.get(session_id="receipt")
    assert len(sessions) == 1
    assert payment.amount_cents == payments.PRICE_PENCE[kind]
    if kind == "membership":
        assert sessions[0]["mode"] == "subscription"
        item, = sessions[0]["line_items"]
        assert item["quantity"] == 1
        inline = item["price_data"]
        assert inline["currency"] == "gbp" and inline["unit_amount"] == payment.amount_cents == 1500
        assert inline["recurring"] == {"interval": "month"}
        assert inline["product_data"]["name"] == payments.CATALOG[0]["name"]
    else:
        assert sessions[0]["line_items"] == [{"price": price.id, "quantity": 1}]
    assert payment.meta["acceptance"]["request"] == payments.IMMEDIATE[kind]
    assert payment.meta["acceptance"]["terms_version"] == payments.TERMS_VERSION
    url = "/api/payments/confirmations"
    assert client.get(url, **cookie).status_code == 404
    PaymentTransaction.objects.filter(pk=payment.pk).update(payment_status="paid", paid_at=NOW,
        amount_paid_cents=payment.amount_cents, fulfilled=True)
    response = client.get(url, **cookie)
    assert response.status_code == 200 and payments.IMMEDIATE[kind] in response.content.decode()
    assert client.get(url, **H("user_other")).status_code == 404
    assert client.get("/api/payments/status/receipt", **cookie).json()["confirmation"] in response.content.decode()
