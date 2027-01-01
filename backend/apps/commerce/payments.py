"""Stripe Checkout, subscription and order fulfillment, billing portal and webhook handling.

Amounts are derived on the server. Payment transaction claims make fulfillment safe across retries and concurrent
webhook deliveries."""
import json
import logging
import os
from datetime import datetime, timedelta, timezone
from typing import Optional

import stripe
from django.conf import settings
from django.db import transaction
from django.db.models import F, Q

from apps.accounts import members as m
from apps.commerce import shop
from apps.commerce.mailers import send_order_confirmation
from apps.core.api import ApiError, api_path, endpoint, row
from apps.core.notify import notify
from apps.data.models import EventBooking, PaymentTransaction as T, User
from apps.training.catalogue import get_config, get_skill, list_skills
from apps.training.progress import award as _award, award_membership_points, unlock, unlocked_slugs
from models.payments import PaymentStatus, PortalIn, PortalOut, StuckPayment

logger = logging.getLogger(__name__)
PAID = ("paid", "no_payment_required")
OPEN = ["pending", "failed", "expired"]
CURRENCY = "gbp"
DEFAULT_DELIVERY_PENCE = 395
TAX_DIGITAL, TAX_PHYSICAL = "full", "calc_only"
CATALOG = [
    {"catalog_id": "whc_membership", "name": "Wild Hound Club Membership", "tax_code": "txcd_10103001",
     "prices": [{"lookup_key": "whc_membership_monthly", "amount": 1500, "currency": CURRENCY, "interval": "month"}]},
    {"catalog_id": "whc_skill_unlock", "name": "Wild Hound Skill Unlock", "tax_code": "txcd_10302000",
     "prices": [{"lookup_key": "whc_skill_unlock", "amount": 99, "currency": CURRENCY}]},
]
LOOKUP = {"membership": "whc_membership_monthly", "skill_unlock": "whc_skill_unlock"}
PRICE_PENCE = {"membership": 1500, "skill_unlock": 99}
MEMBERSHIP_STATUS = {"active": "active", "trialing": "active", "past_due": "past_due", "unpaid": "past_due",
                     "canceled": "cancelled", "incomplete_expired": "expired", "paused": "cancelled"}
TERMS_VERSION = "2026-12-29.1"
IMMEDIATE = {
    "membership": "I request immediate membership access during the 14-day cancellation period. If I cancel during that period, I may owe a proportionate amount for services provided.",
    "skill_unlock": "I consent to immediate supply of this digital skill and acknowledge that I lose my 14-day right to cancel once supply begins.",
}
PURCHASE_TERMS = {
    "membership": "Membership renews monthly at £15 until cancelled. Stop renewal in My Account. For cooling-off cancellation within 14 days of joining, contact the club.",
    "skill_unlock": "One-off skill unlock for one dog. Your statutory rights for faulty digital content are unaffected.",
    "shop": "For eligible returns, tell us within 14 days of delivery and return goods within 14 days after that. Statutory rights for faulty goods still apply.",
    "booking": "Cancel at least 48 hours before the start for a full refund. Statutory rights still apply.",
}


def acceptance(kind):
    return {"terms_version": TERMS_VERSION, "accepted_at": now().isoformat(),
            "email_confirmation": settings.RECEIPTS_ENABLED,
            "request": IMMEDIATE.get(kind, ""), "terms": PURCHASE_TERMS[kind],
            "trader": "Wild Hound Club, 1A Roberton Mains, Dolphinton, EH46 7AB",
            "contact": "wildhoundclub@hotmail.com"}


def purchase_copy(tx):
    consent = (tx.get("meta") or {}).get("acceptance")
    if not consent or not tx.get("paid_at"):
        return None
    return "\n".join(filter(None, (
        consent["trader"], consent["contact"], "Order " + str(tx["id"]),
        tx.get("description") or tx["kind"].replace("_", " ").title(),
        f'Paid £{tx["amount_paid_cents"] / 100:.2f}' if tx.get("amount_paid_cents") is not None else "",
        "Paid on " + tx["paid_at"].isoformat(),
        "Terms " + consent["terms_version"] + " accepted on " + consent["accepted_at"],
        consent["terms"], consent["request"],
        "To cancel, contact us with your name, order reference and a clear statement that you wish to cancel.",
    )))

MAX_AUTO_RETRIES, CLAIM_MINUTES = 12, 5
COLS = {f.column: f.attname for f in T._meta.concrete_fields}


def now() -> datetime:
    return datetime.now(timezone.utc)


def sync_catalog() -> None:
    """Ensure the configured membership and skill-unlock products and prices exist in Stripe."""
    all_products = list(stripe.Product.list(active=True).auto_paging_iter())
    products = {p.to_dict().get("metadata", {}).get("wildhound_catalog_id"): p for p in all_products}
    by_name = {p.name: p for p in all_products}
    for entry in CATALOG:
        product = products.get(entry["catalog_id"]) or by_name.get(entry["name"]) or stripe.Product.create(
            name=entry["name"], tax_code=entry["tax_code"],
            metadata={"wildhound_catalog_id": entry["catalog_id"]})
        for p in entry["prices"]:
            found = stripe.Price.list(lookup_keys=[p["lookup_key"]], active=True, limit=1).data
            if found and found[0].product != product.id:
                logger.error("lookup_key %s held by another product", p["lookup_key"])
                continue
            if found and (found[0].unit_amount != p["amount"] or found[0].currency != p["currency"]):
                stripe.Price.modify(found[0].id, active=False)
                found = []
            if not found:
                kw = dict(product=product.id, unit_amount=p["amount"], currency=p["currency"],
                          lookup_key=p["lookup_key"], transfer_lookup_key=True)
                if p.get("interval"):
                    kw["recurring"] = {"interval": p["interval"]}
                stripe.Price.create(**kw)


def sync_catalog_on_startup() -> None:
    if os.environ.get("STRIPE_MODE") == "live" or not os.environ.get("STRIPE_SECRET_KEY"):
        return
    stripe_ready()
    try:
        sync_catalog()
    except stripe.StripeError as e:
        logger.error("Stripe catalog sync failed: %s", type(e).__name__)


def stripe_ready() -> None:
    key = os.environ.get("STRIPE_SECRET_KEY")
    if not key:
        raise ApiError(503, "Payments are not configured yet")
    stripe.api_key = key


def check_origin(origin_url: str, request) -> str:
    # Never construct payment return links from an untrusted forwarded header.
    expected = os.environ.get("APP_URL", "").strip().rstrip("/") or request.build_absolute_uri("/").rstrip("/")
    if origin_url.rstrip("/") != expected:
        raise ApiError(400, "Invalid origin_url")
    return expected


def require_terms(me: dict, version: str) -> None:
    if version != TERMS_VERSION:
        raise ApiError(400, "Please accept the Terms & Conditions to continue")
    if me.get("terms_version") != TERMS_VERSION:
        User.objects.filter(user_id=me["user_id"]).update(terms_version=TERMS_VERSION, terms_accepted_at=now())


def create_session(kwargs: dict, tax_mode: str):
    if tax_mode == "full":
        try:
            return stripe.checkout.Session.create(**kwargs, managed_payments={"enabled": True})
        except stripe.InvalidRequestError as e:
            if "managed payments" not in str(e).lower() and "ineligible" not in str(e).lower():
                raise
    if tax_mode != "diy":
        if stripe.tax.Settings.retrieve().status == "active":
            extra = {} if kwargs.get("shipping_address_collection") else {"billing_address_collection": "required"}
            return stripe.checkout.Session.create(**kwargs, automatic_tax={"enabled": True}, **extra)
        logger.warning("Stripe Tax is not set up (head office address in Stripe Tax settings); no tax charged")
    return stripe.checkout.Session.create(**kwargs)


def delivery_pence() -> int:
    return int(get_config().get("shop_delivery_pence", DEFAULT_DELIVERY_PENCE))


# ---------- payment records ----------
def _tx(d: dict) -> dict:
    return {**d, "lines": (d.get("meta") or {}).get("lines", [])}


def _vals(doc: dict) -> dict:
    return {COLS[k]: v for k, v in doc.items() if k in COLS}


def tx_create(doc: dict) -> None:
    data = {**doc}
    if "lines" in data:
        data["meta"] = {**(data.get("meta") or {}), "lines": data.pop("lines")}
    T.objects.create(**_vals({"updated_at": now(), **data}))


def tx_get(session_id: str) -> Optional[dict]:
    x = T.objects.filter(session_id=session_id).first()
    return _tx(row(x)) if x else None


def set_tx(session_id: str, only_if_status_in=None, only_if_status_not=None, **changes) -> int:
    qs = T.objects.filter(session_id=session_id)
    if only_if_status_in is not None:
        qs = qs.filter(payment_status__in=list(only_if_status_in))
    if only_if_status_not is not None:
        qs = qs.exclude(payment_status=only_if_status_not)
    return qs.update(**_vals({**changes, "updated_at": now()}))


def claim_fulfilment(session_id: str, minutes: int) -> Optional[dict]:
    """Atomically claim a paid, unfulfilled payment (a stale claim from a crashed attempt expires)."""
    t = now()
    n = (T.objects.filter(Q(fulfil_claimed_until__isnull=True) | Q(fulfil_claimed_until__lt=t), session_id=session_id,
                          payment_status="paid", fulfilled=False)
         .update(fulfil_claimed_until=t + timedelta(minutes=minutes), fulfil_attempts=F("fulfil_attempts") + 1))
    return tx_get(session_id) if n else None


def unfulfilled(older_than=None, max_attempts=None, limit: int = 200) -> list[dict]:
    qs = T.objects.filter(payment_status="paid", fulfilled=False)
    if older_than is not None:
        qs = qs.filter(updated_at__lt=older_than)
    if max_attempts is not None:
        qs = qs.filter(fulfil_attempts__lt=max_attempts)
    return [_tx(row(x)) for x in qs.order_by("-updated_at")[:limit]]


# ---------- hand-over (exactly once) ----------
def award(dog: dict, key: str, points: int, reason: str) -> None:
    if points > 0:
        _award(dog, key, points, reason)


def grant_membership(dog: dict) -> int:
    """Membership opens every skill for this dog (the final skill still needs the first 13 passed). Unlocks stay."""
    skills = list_skills()
    have = unlocked_slugs(dog["id"], skills)
    n = sum(unlock(dog, s["slug"], "membership") for s in skills if s["slug"] not in have and not s.get("requires_all_previous"))
    award_membership_points(dog)
    return n


def _subscription_facts(sub_id: Optional[str]) -> dict:
    if not sub_id:
        return {}
    try:
        sub = stripe.Subscription.retrieve(sub_id).to_dict()
    except stripe.StripeError:
        return {}
    end = sub.get("current_period_end") or ((sub.get("items") or {}).get("data") or [{}])[0].get("current_period_end")
    return {"status": sub.get("status"), "renews_at": datetime.fromtimestamp(end, timezone.utc) if end else None}


def _address(s: dict) -> str:
    ship = (s.get("collected_information") or {}).get("shipping_details") or s.get("shipping_details") or {}
    a = ship.get("address") or {}
    parts = [ship.get("name"), a.get("line1"), a.get("line2"), a.get("city"), a.get("state"), a.get("postal_code"), a.get("country")]
    return ", ".join(p for p in parts if p)


def fulfil(tx: dict, s: dict) -> None:
    uid, kind = tx["user_id"], tx.get("kind")
    if kind == "membership":
        facts = _subscription_facts(s.get("subscription"))
        User.objects.filter(user_id=uid).update(
            membership_status=MEMBERSHIP_STATUS.get(facts.get("status") or "active", "active"),
            membership_renews_at=facts.get("renews_at"), stripe_customer_id=s.get("customer"),
            stripe_subscription_id=s.get("subscription"), subscription_status=facts.get("status"),
            membership_cancels_at_period_end=False, membership_provider="stripe")
        for dog in m.dogs_of(uid):
            grant_membership(dog)
        notify(uid, "Welcome to Wild Hound Club membership — every skill is now unlocked for your dogs.", "/skills")
    elif kind == "skill_unlock":
        dog = m.get_dog(tx["dog_id"], owner_id=uid)
        skill = get_skill(tx["skill_slug"])
        if dog and skill:
            unlock(dog, skill["slug"], "purchase")
            award(dog, f"unlock:{dog['id']}:{skill['slug']}", int(get_config().get("unlock_skill_points", 10)), f"Unlocked {skill['name']}")
            notify(uid, f"{skill['name']} is now unlocked for {dog['name']}.", f"/skills/{skill['slug']}")
    elif kind in ("walk", "assessment", "workshop"):
        from apps.commerce.bookings import confirm_booking
        confirm_booking(kind, tx["booking_id"], s.get("payment_intent"))
    elif kind == "shop":
        if shop.order_by_session(tx["session_id"]):
            return  # already created on an earlier attempt
        stock_issue = bool(tx.get("stock_issue"))
        for line in ([] if tx.get("stock_taken") else tx["lines"]):  # never take stock twice on a retry
            if not shop.take_stock(line["product_id"], line.get("size") or "", line["quantity"]):
                stock_issue = True
        set_tx(tx["session_id"], stock_taken=True, stock_issue=stock_issue)
        user = User.objects.filter(user_id=uid).values("first_name", "last_name", "email").first() or {}
        order_id = shop.create_order({
            "session_id": tx["session_id"], "user_id": uid,
            "customer_name": " ".join(filter(None, [user.get("first_name"), user.get("last_name")])),
            "customer_email": (s.get("customer_details") or {}).get("email") or user.get("email", ""),
            "subtotal_pence": tx["subtotal_pence"] or 0, "delivery_pence": tx["delivery_pence"] or 0,
            "total_pence": s.get("amount_total") or tx["amount_cents"], "address": _address(s),
            "status": "paid", "note": tx.get("order_note", ""), "stock_issue": stock_issue, "updated_at": now()}, tx["lines"])
        if not order_id:
            return  # a concurrent attempt created it
        order = shop.get_order(order_id)
        if order:
            send_order_confirmation(order)


def mark_paid(s: dict) -> bool:
    """Record a paid checkout and hand over what was bought. Safe to call any number of times."""
    # Persist the delivery job with the first paid transition, even if the browser closes.
    with transaction.atomic():
        paid_at = now()
        changed = set_tx(s["id"], only_if_status_in=OPEN, status="completed", payment_status="paid",
                         stripe_customer_id=s.get("customer"), stripe_subscription_id=s.get("subscription"),
                         stripe_payment_intent_id=s.get("payment_intent"), amount_paid_cents=s.get("amount_total"),
                         paid_at=paid_at)
        if changed:
            T.objects.filter(session_id=s["id"], admin_free=False, user__isnull=False, receipt_sent=None,
                             meta__acceptance__email_confirmation=True).update(receipt_due=paid_at)
    return try_fulfil(s)


def try_fulfil(s: dict) -> bool:
    tx = claim_fulfilment(s["id"], CLAIM_MINUTES)
    if not tx:
        return False
    try:
        fulfil(tx, s)
    except Exception as exc:
        logger.error("fulfilment failed")
        set_tx(s["id"], fulfil_error=True, fulfil_error_message=str(exc)[:300], fulfil_claimed_until=None)
        return False
    set_tx(s["id"], fulfilled=True, fulfil_error=False, fulfil_error_message="", fulfil_claimed_until=None, fulfilled_at=now())
    return True


def retry_fulfilment(session_id: str) -> bool:
    """Re-run the hand-over for a paid-but-unfulfilled payment, using the session details from Stripe."""
    tx = tx_get(session_id)
    if not tx or tx.get("payment_status") != "paid" or tx.get("fulfilled"):
        return False
    s: dict = {"id": session_id}
    if not session_id.startswith("admin-"):
        stripe_ready()
        s = stripe.checkout.Session.retrieve(session_id).to_dict()
    return try_fulfil(s)


def retry_stuck_payments() -> int:
    """Retry payment transactions whose fulfillment was interrupted."""
    n = 0
    for t in unfulfilled(older_than=now() - timedelta(minutes=2), max_attempts=MAX_AUTO_RETRIES, limit=100):
        try:
            n += retry_fulfilment(t["session_id"])
        except Exception:
            logger.error("fulfilment retry failed")
    return n


# ---------- routes ----------
@endpoint("GET", access="member", response=PaymentStatus)
def payment_status(request, session_id: str):
    record = tx_get(session_id)
    if not record or record.get("user_id") != request.member["user_id"]:
        raise ApiError(404, "Payment not found")
    if record["payment_status"] == "paid" and not record.get("fulfilled"):
        try:
            retry_fulfilment(session_id)  # member is waiting on the success page: try the hand-over again now
        except Exception:
            logger.error("status-page fulfilment retry failed")
    elif record["payment_status"] in OPEN:
        stripe_ready()
        try:
            s = stripe.checkout.Session.retrieve(session_id)
            if s.payment_status in PAID:
                mark_paid(s.to_dict())
                record = tx_get(session_id) or record
        except stripe.StripeError:
            pass
    return PaymentStatus(confirmation=purchase_copy(record), session_id=session_id,
                         kind=record.get("kind", ""), status=record["status"],
                         payment_status=record["payment_status"], fulfilled=bool(record.get("fulfilled")))


@endpoint("GET", access="member")
def purchase_confirmations(request):
    from django.http import HttpResponse
    records = T.objects.filter(user_id=request.member["user_id"], paid_at__isnull=False,
                               meta__has_key="acceptance").order_by("-paid_at")
    copies = [purchase_copy(row(item)) for item in records.iterator()]
    if not copies:
        raise ApiError(404, "No purchase confirmations yet. Only new paid orders are included.")
    response = HttpResponse("\n\n---\n\n".join(copies), content_type="text/plain; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="wild-hound-confirmations.txt"'
    response["Cache-Control"] = "private, no-store"
    return response


@endpoint("GET", access="admin", response=list[StuckPayment])
def stuck_payments(request):
    docs = unfulfilled(limit=200)
    users = {u["user_id"]: u for u in User.objects.filter(user_id__in=[d["user_id"] for d in docs if d["user_id"]])
             .values("user_id", "email", "first_name")}
    return [StuckPayment(session_id=d["session_id"], kind=d.get("kind", ""), description=d.get("description", ""),
                         amount_gbp=(d.get("amount_paid_cents") or d.get("amount_cents") or 0) / 100,
                         member_email=users.get(d["user_id"], {}).get("email", ""), member_name=users.get(d["user_id"], {}).get("first_name", ""),
                         attempts=d.get("fulfil_attempts", 0), error=d.get("fulfil_error_message", ""),
                         paid_at=d.get("paid_at") or d.get("updated_at")) for d in docs]


@endpoint("POST", access="admin", response=PaymentStatus)
def retry_stuck(request, session_id: str):
    try:
        retry_fulfilment(session_id)
    except stripe.StripeError:
        raise ApiError(502, "Couldn't reach Stripe — try again in a minute")
    record = tx_get(session_id)
    if not record:
        raise ApiError(404, "Payment not found")
    if not record.get("fulfilled"):
        raise ApiError(409, f"Still not fulfilled: {record.get('fulfil_error_message') or 'unknown error'}")
    return PaymentStatus(session_id=session_id, kind=record.get("kind", ""), status=record["status"],
                         payment_status=record["payment_status"], fulfilled=True)


@endpoint("POST", access="member", body=PortalIn, response=PortalOut)
def billing_portal(request):
    me = request.member
    origin = check_origin(request.payload.origin_url, request)
    if not me.get("stripe_customer_id"):
        raise ApiError(409, "No membership billing to manage yet")
    stripe_ready()
    try:
        s = stripe.billing_portal.Session.create(customer=me["stripe_customer_id"], return_url=f"{origin}/account")
    except stripe.StripeError as e:
        logger.error("portal failed: %s", type(e).__name__)
        raise ApiError(502, "Billing management isn't available right now")
    return PortalOut(url=s.url)


def sync_subscription(obj: dict) -> None:
    status = MEMBERSHIP_STATUS.get(obj.get("status"), None)
    end = obj.get("current_period_end") or ((obj.get("items") or {}).get("data") or [{}])[0].get("current_period_end")
    changes = {"membership_renews_at": datetime.fromtimestamp(end, timezone.utc) if end and status == "active" else None,
               "membership_cancels_at_period_end": bool(obj.get("cancel_at_period_end") and status == "active")}
    if obj.get("status"):
        changes["subscription_status"] = obj["status"]
    if status:
        changes["membership_status"] = status
    User.objects.filter(stripe_subscription_id=obj["id"]).update(**changes)
    T.objects.filter(stripe_subscription_id=obj["id"]).update(subscription_status=obj.get("status"), updated_at=now())


def mark_refund(payment_intent: Optional[str], state: str, refunded_pence: Optional[int]) -> Optional[dict]:
    if not payment_intent:
        return None
    x = T.objects.filter(stripe_payment_intent_id=payment_intent).first()
    if not x:
        return None
    T.objects.filter(stripe_payment_intent_id=payment_intent).update(
        status=state, payment_status=state, refunded=state == "refunded", refunded_pence=refunded_pence, refunded_at=now(), updated_at=now())
    return tx_get(x.session_id)


def sync_refund(tx: dict, full: bool, refunded_pence: int) -> None:
    """Keep bookings and shop orders in step with refunds made in Stripe (dashboard or app). Idempotent."""
    kind, uid, amount = tx.get("kind"), tx["user_id"], f"£{refunded_pence / 100:.2f}"
    if kind in ("walk", "assessment", "workshop") and tx.get("booking_id"):
        b = EventBooking.objects.filter(id=tx["booking_id"], kind=kind).values("id", "status", "refunded").first()
        if not b or not full or b.get("refunded"):
            return
        changes = {"refunded": True, "refunded_at": now()}
        if b["status"] == "confirmed":  # refunded outside the app: the place is given up
            changes.update(status="cancelled", cancelled_at=now(), cancel_reason="refunded")
        EventBooking.objects.filter(id=b["id"], refunded=False).update(**changes)
        notify(uid, f"Your {amount} refund for {tx.get('description') or 'your booking'} has been processed"
                    + (" and the booking has been cancelled." if b["status"] == "confirmed" else "."), "/booking")
    elif kind == "shop":
        order = shop.order_by_session(tx["session_id"])
        if not order:
            return
        if not full:
            shop.update_order(order["id"], note=(order.get("note", "") + f" Partial refund {amount} in Stripe.").strip())
            return
        changed = shop.update_order(order["id"], status_not="refunded", status="refunded", refunded_at=now())
        if changed and not order.get("stock_issue") and not order.get("stock_restored"):
            for line in order["lines"]:  # put the items back on the shelf
                if line["product_id"]:
                    shop.restore_stock(line["product_id"], line.get("size") or "", line["quantity"])
            shop.update_order(order["id"], stock_restored=True)
        if changed:
            notify(uid, f"Your {amount} refund for your Wild Hound order has been processed.", "/shop/orders")


@endpoint("POST")
def stripe_webhook(request):
    stripe_ready()
    payload, secret = request.body, os.environ.get("STRIPE_WEBHOOK_SECRET")
    try:
        if secret:
            event = stripe.Webhook.construct_event(payload, request.META.get("HTTP_STRIPE_SIGNATURE", ""), secret)
        else:
            event = stripe.Event.retrieve(json.loads(payload)["id"])
    except (ValueError, KeyError, TypeError, stripe.SignatureVerificationError, stripe.InvalidRequestError):
        raise ApiError(400, "Invalid event")
    event = event.to_dict()
    obj, t = event["data"]["object"], event["type"]
    if t in ("checkout.session.completed", "checkout.session.async_payment_succeeded"):
        if obj.get("payment_status") in PAID:
            mark_paid(obj)
    elif t in ("checkout.session.async_payment_failed", "checkout.session.expired"):
        state = "failed" if t.endswith("failed") else "expired"
        set_tx(obj["id"], only_if_status_not="paid", status=state, payment_status=state)
        tx = tx_get(obj["id"])
        if tx and tx.get("booking_id") and tx.get("payment_status") != "paid":
            from apps.commerce.bookings import release_hold
            release_hold(tx["kind"], tx["booking_id"])
    elif t in ("customer.subscription.created", "customer.subscription.updated", "customer.subscription.deleted"):
        sync_subscription(obj)
    elif t == "charge.refunded":
        state = "refunded" if obj.get("refunded") else "partially_refunded"
        tx = mark_refund(obj.get("payment_intent"), state, obj.get("amount_refunded"))
        if tx:
            sync_refund(tx, full=bool(obj.get("refunded")), refunded_pence=obj.get("amount_refunded") or 0)
    return {"received": True}


urlpatterns = [
    api_path("payments/confirmations", purchase_confirmations),
    api_path("payments/status/<str:session_id>", payment_status),
    api_path("admin/payments/stuck", stuck_payments),
    api_path("admin/payments/<str:session_id>/retry", retry_stuck),
    api_path("payments/portal", billing_portal),
    api_path("stripe/webhook", stripe_webhook),
]
