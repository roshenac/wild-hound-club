"""Stripe Checkout on the Emergent-managed sandbox: membership (subscription), single skill
unlocks and merch orders. Amounts always come from the server (CATALOG / shop_products),
and every payment is fulfilled exactly once (payment_transactions.fulfilled flag)."""
import json
import logging
import os
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional
from urllib.parse import urlparse

import stripe
from fastapi import APIRouter, Depends, HTTPException, Request
from pymongo.errors import DuplicateKeyError
from starlette.concurrency import run_in_threadpool

from lib.terms import require_terms
from lib.auth import current_member, effective_role, require_role
from lib.db import db
from lib.progress import active_skills, unlocked_slugs
from models.payments import CheckoutIn, CheckoutOut, PaymentStatus, PortalIn, PortalOut, Pricing, StuckPayment

logger = logging.getLogger(__name__)
router = APIRouter()
PAID = ("paid", "no_payment_required")
OPEN = ["pending", "failed", "expired"]
CURRENCY = "gbp"
DEFAULT_DELIVERY_PENCE = 395
TAX_DIGITAL = "full"      # membership + unlocks: Stripe manages tax (falls back to calc-only where unavailable)
TAX_PHYSICAL = "calc_only"  # merch: Stripe calculates tax once Stripe Tax is set up
CATALOG = [
    {"emergent_product_id": "whc_membership", "name": "Wild Hound Club Membership", "tax_code": "txcd_10103001",
     "prices": [{"lookup_key": "whc_membership_monthly", "amount": 3500, "currency": CURRENCY, "interval": "month"}]},
    {"emergent_product_id": "whc_skill_unlock", "name": "Wild Hound Skill Unlock", "tax_code": "txcd_10302000",
     "prices": [{"lookup_key": "whc_skill_unlock", "amount": 499, "currency": CURRENCY}]},
]
CATALOG_IDS = {e["emergent_product_id"] for e in CATALOG}
LOOKUP = {"membership": "whc_membership_monthly", "skill_unlock": "whc_skill_unlock"}
PRICE_PENCE = {"membership": 3500, "skill_unlock": 499}
MEMBERSHIP_STATUS = {"active": "active", "trialing": "active", "past_due": "past_due", "unpaid": "past_due",
                     "canceled": "cancelled", "incomplete_expired": "expired", "paused": "cancelled"}


def stripe_ready() -> None:
    key = os.environ.get("STRIPE_SECRET_KEY")
    if not key:
        raise HTTPException(503, "Payments are not configured yet")
    stripe.api_key = key


def now() -> datetime:
    return datetime.now(timezone.utc)


def sync_catalog() -> None:
    products = {p.to_dict().get("metadata", {}).get("emergent_product_id"): p
                for p in stripe.Product.list(active=True).auto_paging_iter()}
    for entry in CATALOG:
        product = products.get(entry["emergent_product_id"]) or stripe.Product.create(
            name=entry["name"], tax_code=entry["tax_code"],
            metadata={"managed_by": "emergent", "emergent_product_id": entry["emergent_product_id"]})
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


async def sync_catalog_on_startup() -> None:
    if os.environ.get("STRIPE_MODE") == "live" or not os.environ.get("STRIPE_SECRET_KEY"):
        return
    stripe_ready()
    try:
        await run_in_threadpool(sync_catalog)
    except stripe.StripeError as e:
        logger.error("Stripe catalog sync failed: %s", e)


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


async def delivery_pence() -> int:
    cfg = await db.app_config.find_one({"key": "main"}, {"_id": 0}) or {}
    return int(cfg.get("shop_delivery_pence", DEFAULT_DELIVERY_PENCE))


# ---------- unlock helpers ----------
async def notify(user_id: str, text: str, link: str = "") -> None:
    await db.notifications.insert_one({"id": str(uuid.uuid4()), "user_id": user_id, "text": text, "link": link,
                                       "read": False, "created_at": now()})


async def award(dog: dict, key: str, points: int, reason: str) -> None:
    if points <= 0:
        return
    try:
        await db.points_ledger.insert_one({"id": str(uuid.uuid4()), "source_key": key, "dog_id": dog["id"],
                                           "owner_id": dog["owner_id"], "points": points, "reason": reason, "created_at": now()})
    except DuplicateKeyError:
        pass


async def _passed_all_previous(dog_id: str, skills: list[dict], skill: dict) -> bool:
    earlier = {s["slug"] for s in skills if s["order"] < skill["order"]}
    passed = {p["skill_slug"] for p in await db.skill_passes.find({"dog_id": dog_id}, {"_id": 0, "skill_slug": 1}).to_list(100)}
    return earlier <= passed


async def unlock(dog: dict, slug: str, source: str) -> bool:
    try:
        await db.skill_unlocks.insert_one({"id": str(uuid.uuid4()), "dog_id": dog["id"], "owner_id": dog["owner_id"],
                                           "skill_slug": slug, "source": source, "created_at": now()})
        return True
    except DuplicateKeyError:
        return False


async def grant_membership(dog: dict) -> int:
    """Membership opens every skill for this dog (the final skill still needs the first 13 passed).
    Unlocks are permanent: they stay if the membership later ends."""
    skills = await active_skills()
    have = await unlocked_slugs(dog["id"], skills)
    n = 0
    for s in skills:
        if s["slug"] in have or s.get("requires_all_previous"):
            continue
        n += await unlock(dog, s["slug"], "membership")
    cfg = await db.app_config.find_one({"key": "main"}, {"_id": 0}) or {}
    await award(dog, f"membership:{dog['id']}", int(cfg.get("membership_points", 20)), "Joined as a member")
    return n


# ---------- fulfilment (exactly once) ----------
async def _subscription_facts(sub_id: Optional[str]) -> dict:
    if not sub_id:
        return {}
    try:
        sub = (await run_in_threadpool(stripe.Subscription.retrieve, sub_id)).to_dict()
    except stripe.StripeError:
        return {}
    end = sub.get("current_period_end") or ((sub.get("items") or {}).get("data") or [{}])[0].get("current_period_end")
    return {"status": sub.get("status"), "renews_at": datetime.fromtimestamp(end, timezone.utc) if end else None}


def _address(s: dict) -> str:
    ship = (s.get("collected_information") or {}).get("shipping_details") or s.get("shipping_details") or {}
    a = ship.get("address") or {}
    parts = [ship.get("name"), a.get("line1"), a.get("line2"), a.get("city"), a.get("state"), a.get("postal_code"), a.get("country")]
    return ", ".join(p for p in parts if p)


async def fulfil(tx: dict, s: dict) -> None:
    uid = tx["user_id"]
    kind = tx.get("kind")
    if kind == "membership":
        facts = await _subscription_facts(s.get("subscription"))
        await db.users.update_one({"user_id": uid}, {"$set": {
            "membership_status": MEMBERSHIP_STATUS.get(facts.get("status") or "active", "active"),
            "membership_renews_at": facts.get("renews_at"), "stripe_customer_id": s.get("customer"),
            "stripe_subscription_id": s.get("subscription")}})
        for dog in await db.dogs.find({"owner_id": uid}, {"_id": 0}).to_list(100):
            await grant_membership(dog)
        await notify(uid, "Welcome to Wild Hound Club membership — every skill is now unlocked for your dogs.", "/skills")
    elif kind == "skill_unlock":
        dog = await db.dogs.find_one({"id": tx["dog_id"], "owner_id": uid}, {"_id": 0})
        skill = await db.skills.find_one({"slug": tx["skill_slug"]}, {"_id": 0})
        if dog and skill:
            await unlock(dog, skill["slug"], "purchase")
            cfg = await db.app_config.find_one({"key": "main"}, {"_id": 0}) or {}
            await award(dog, f"unlock:{dog['id']}:{skill['slug']}", int(cfg.get("unlock_skill_points", 10)), f"Unlocked {skill['name']}")
            await notify(uid, f"{skill['name']} is now unlocked for {dog['name']}.", f"/skills/{skill['slug']}")
    elif kind in ("walk", "assessment"):
        from routers.bookings import confirm_booking
        await confirm_booking(kind, tx["booking_id"], s.get("payment_intent"))
    elif kind == "shop":
        if await db.shop_orders.find_one({"session_id": tx["session_id"]}, {"_id": 1}):
            return  # already created on an earlier attempt
        stock_issue = bool(tx.get("stock_issue"))
        for line in ([] if tx.get("stock_taken") else tx["lines"]):  # never take stock twice on a retry
            q, size = line["quantity"], line.get("size") or ""
            cond = {"id": line["product_id"], "stock": {"$gte": q}}
            inc = {"stock": -q}
            if size:
                cond[f"sizes.{size}"] = {"$gte": q}
                inc[f"sizes.{size}"] = -q
            res = await db.shop_products.update_one(cond, {"$inc": inc})
            if not res.modified_count:
                stock_issue = True
        await db.payment_transactions.update_one({"session_id": tx["session_id"]}, {"$set": {"stock_taken": True, "stock_issue": stock_issue}})
        user = await db.users.find_one({"user_id": uid}, {"_id": 0}) or {}
        order_id = str(uuid.uuid4())
        await db.shop_orders.insert_one({
            "id": order_id, "session_id": tx["session_id"], "user_id": uid,
            "customer_name": " ".join(filter(None, [user.get("first_name"), user.get("last_name")])),
            "customer_email": (s.get("customer_details") or {}).get("email") or user.get("email", ""),
            "lines": tx["lines"], "subtotal_gbp": tx["subtotal_pence"] / 100, "delivery_gbp": tx["delivery_pence"] / 100,
            "total_gbp": (s.get("amount_total") or tx["amount_cents"]) / 100, "address": _address(s),
            "status": "paid", "note": "", "stock_issue": stock_issue, "created_at": now(), "updated_at": now()})
        await notify(uid, "Thanks for your order! We'll let you know when it's on its way.", "/shop/orders")
        from lib.mailers import send_order_confirmation
        order = await db.shop_orders.find_one({"id": order_id}, {"_id": 0})
        if order:
            await send_order_confirmation(order)


MAX_AUTO_RETRIES = 12
CLAIM_MINUTES = 5


async def mark_paid(s: dict) -> bool:
    """Record a paid checkout and hand over what was bought. Safe to call any number of times: it retries the
    hand-over until it succeeds (webhook redelivery, the status poll, the retry loop or an admin can all re-run it)."""
    await db.payment_transactions.update_one(
        {"session_id": s["id"], "payment_status": {"$in": OPEN}},
        {"$set": {"status": "completed", "payment_status": "paid", "stripe_customer_id": s.get("customer"),
                  "stripe_subscription_id": s.get("subscription"),
                  "stripe_payment_intent_id": s.get("payment_intent"),
                  "amount_paid_cents": s.get("amount_total"), "paid_at": now(), "updated_at": now()}})
    return await _try_fulfil(s)


async def _try_fulfil(s: dict) -> bool:
    # claim: only one request at a time works on a payment (a stale claim from a crashed attempt expires)
    tx = await db.payment_transactions.find_one_and_update(
        {"session_id": s["id"], "payment_status": "paid", "fulfilled": {"$ne": True},
         "$or": [{"fulfil_claimed_until": None}, {"fulfil_claimed_until": {"$lt": now()}}]},
        {"$set": {"fulfil_claimed_until": now() + timedelta(minutes=CLAIM_MINUTES)}, "$inc": {"fulfil_attempts": 1}},
        projection={"_id": 0}, return_document=True)
    if not tx:
        return False
    try:
        await fulfil(tx, s)
    except Exception as exc:
        logger.exception("fulfilment failed for %s", s["id"])
        await db.payment_transactions.update_one({"session_id": s["id"]}, {"$set": {
            "fulfil_error": True, "fulfil_error_message": str(exc)[:300], "fulfil_claimed_until": None, "updated_at": now()}})
        return False
    await db.payment_transactions.update_one({"session_id": s["id"]}, {"$set": {
        "fulfilled": True, "fulfil_error": False, "fulfil_error_message": "", "fulfil_claimed_until": None,
        "fulfilled_at": now(), "updated_at": now()}})
    return True


async def retry_fulfilment(session_id: str) -> bool:
    """Re-run the hand-over for a paid-but-unfulfilled payment, using the session details from Stripe."""
    tx = await db.payment_transactions.find_one({"session_id": session_id}, {"_id": 0})
    if not tx or tx.get("payment_status") != "paid" or tx.get("fulfilled"):
        return False
    s: dict = {"id": session_id}
    if not session_id.startswith("admin-"):
        stripe_ready()
        s = (await run_in_threadpool(stripe.checkout.Session.retrieve, session_id)).to_dict()
    return await _try_fulfil(s)


async def fulfilment_retry_loop() -> None:
    """Every 10 minutes, retry paid checkouts that haven't been fulfilled yet (gives up after MAX_AUTO_RETRIES; admins can still retry)."""
    import asyncio
    while True:
        await asyncio.sleep(600)
        try:
            stuck = await db.payment_transactions.find(
                {"payment_status": "paid", "fulfilled": {"$ne": True}, "updated_at": {"$lt": now() - timedelta(minutes=2)},
                 "$or": [{"fulfil_attempts": {"$exists": False}}, {"fulfil_attempts": {"$lt": MAX_AUTO_RETRIES}}]},
                {"_id": 0, "session_id": 1}).to_list(100)
            for t in stuck:
                try:
                    await retry_fulfilment(t["session_id"])
                except Exception:
                    logger.exception("fulfilment retry failed for %s", t["session_id"])
        except Exception:
            logger.exception("fulfilment retry loop")


# ---------- routes ----------
@router.get("/payments/pricing", response_model=Pricing)
async def pricing():
    return Pricing(membership_gbp=PRICE_PENCE["membership"] / 100, skill_unlock_gbp=PRICE_PENCE["skill_unlock"] / 100,
                   delivery_gbp=await delivery_pence() / 100, payments_ready=bool(os.environ.get("STRIPE_SECRET_KEY")))


def _check_origin(origin_url: str, request: Request) -> str:
    host = urlparse(origin_url).hostname
    allowed = {request.url.hostname, urlparse(os.environ.get("APP_URL", "")).hostname,
               (request.headers.get("x-forwarded-host") or "").split(",")[0].strip() or None}
    if not host or host not in allowed:
        raise HTTPException(400, "Invalid origin_url")
    return origin_url.rstrip("/")


def require_admin_free(me: dict, admin_free: bool) -> bool:
    if admin_free and effective_role(me.get("role")) != "admin":
        raise HTTPException(403, "Only admins can skip payment")
    return admin_free


async def _admin_fulfil(tx: dict, uid: str, origin: str) -> CheckoutOut:
    """Admin shortcut: record a zero-amount transaction and fulfil it now, then show the normal success page."""
    sid = f"admin-{uuid.uuid4()}"
    doc = {**tx, "session_id": sid, "user_id": uid, "amount_cents": 0, "currency": CURRENCY, "status": "completed",
           "payment_status": "paid", "fulfilled": True, "admin_free": True, "created_at": now(), "updated_at": now()}
    if doc.get("kind") == "shop":
        doc.update(subtotal_pence=0, delivery_pence=0)
    await db.payment_transactions.insert_one(doc.copy())
    await fulfil(doc, {})
    if doc.get("kind") == "shop":
        await db.shop_orders.update_one({"session_id": sid}, {"$set": {"note": "Admin shortcut — no payment taken"}})
    return CheckoutOut(checkout_url=f"{origin}/payment/success?session_id={sid}", session_id=sid)


@router.post("/admin/shortcuts/end-membership", status_code=204)
async def admin_end_membership(me: dict = Depends(current_member)):
    """Admins can switch off a membership they gave themselves (no Stripe subscription) to see the non-member view."""
    require_admin_free(me, True)
    if me.get("stripe_subscription_id") and me.get("membership_status") in ("active", "past_due"):
        raise HTTPException(409, "This membership is a real Stripe subscription. Cancel it from Manage membership.")
    await db.users.update_one({"user_id": me["user_id"]}, {"$set": {"membership_status": "cancelled", "membership_renews_at": None}})


@router.post("/payments/checkout", response_model=CheckoutOut)
async def checkout(body: CheckoutIn, request: Request, me: dict = Depends(current_member)):
    origin = _check_origin(body.origin_url, request)
    free = require_admin_free(me, body.admin_free)
    if not free:
        await require_terms(me, body.terms_version)
        stripe_ready()
    uid = me["user_id"]
    meta = {"user_id": uid, "kind": body.kind}
    tx: dict = {"kind": body.kind}
    kwargs: dict = dict(success_url=f"{origin}/payment/success?session_id={{CHECKOUT_SESSION_ID}}",
                        cancel_url=f"{origin}/payment/cancel?kind={body.kind}")
    if me.get("stripe_customer_id"):
        kwargs["customer"] = me["stripe_customer_id"]
    elif me.get("email"):
        kwargs["customer_email"] = me["email"]

    if body.kind in LOOKUP:
        amount = 0
        if not free:
            prices = (await run_in_threadpool(stripe.Price.list, lookup_keys=[LOOKUP[body.kind]], active=True, limit=1,
                                              expand=["data.product"])).data
            if not prices or prices[0].product.metadata.get("emergent_product_id") not in CATALOG_IDS:
                raise HTTPException(503, "This product isn't available right now")
            price = prices[0]
            kwargs["line_items"] = [{"price": price.id, "quantity": 1}]
            amount = price.unit_amount or 0
        tax_mode = TAX_DIGITAL
        if body.kind == "membership":
            if me.get("membership_status") in ("active", "past_due"):
                raise HTTPException(409, "You already have a membership. Manage it from My Account.")
            kwargs["mode"] = "subscription"
            kwargs["subscription_data"] = {"metadata": meta}
            kwargs["custom_text"] = {"submit": {"message": (
                "Includes Find Your Pack: each month we match you with 2–5 nearby owners for pack walks and chat. "
                "Plus every skill unlocked for all your dogs and free structured hill walks.")}}
        else:
            dog = await db.dogs.find_one({"id": body.dog_id or "", "owner_id": uid}, {"_id": 0})
            if not dog:
                raise HTTPException(404, "Dog not found")
            skills = await active_skills()
            skill = next((s for s in skills if s["slug"] == body.skill_slug), None)
            if not skill:
                raise HTTPException(404, "Skill not found")
            if skill["slug"] in await unlocked_slugs(dog["id"], skills):
                raise HTTPException(409, f"{skill['name']} is already unlocked for {dog['name']}")
            if skill.get("requires_all_previous") and not await _passed_all_previous(dog["id"], skills, skill):
                raise HTTPException(409, "Pass the first 13 skills before unlocking this one")
            kwargs["mode"] = "payment"
            meta.update(dog_id=dog["id"], skill_slug=skill["slug"])
            tx.update(dog_id=dog["id"], skill_slug=skill["slug"], description=f"{skill['name']} for {dog['name']}")
    else:
        if not body.items:
            raise HTTPException(422, "Your basket is empty")
        qty: dict[tuple[str, str], int] = {}
        for it in body.items:
            key = (it.product_id, it.size or "")
            qty[key] = qty.get(key, 0) + it.quantity
        products = {p["id"]: p for p in await db.shop_products.find(
            {"id": {"$in": list({k[0] for k in qty})}, "active": True, "is_deleted": {"$ne": True}}, {"_id": 0}).to_list(50)}
        lines, items = [], []
        per_product: dict[str, int] = {}
        for (pid, size), q in qty.items():
            p = products.get(pid)
            if not p:
                raise HTTPException(409, "An item in your basket is no longer available")
            if p.get("members_only") and me.get("membership_status") != "active":
                raise HTTPException(403, f"“{p['name']}” is for members only")
            if p.get("requires_skill"):
                from routers.shop import passed_skills
                if p["requires_skill"] not in await passed_skills(uid):
                    raise HTTPException(403, f"“{p['name']}” unlocks when one of your dogs passes that skill")
            sizes = p.get("sizes") or {}
            if sizes:
                if size not in sizes:
                    raise HTTPException(422, f"Choose a size for “{p['name']}”")
                if sizes[size] < q:
                    raise HTTPException(409, f"Only {sizes[size]} “{p['name']}” left in size {size}")
            elif size:
                raise HTTPException(422, f"“{p['name']}” doesn't come in sizes")
            per_product[pid] = per_product.get(pid, 0) + q
            if p["stock"] < per_product[pid]:
                raise HTTPException(409, f"Only {p['stock']} “{p['name']}” left in stock")
            label = f"{p['name']} ({size})" if size else p["name"]
            lines.append({"product_id": pid, "size": size, "name": label, "quantity": q, "unit_gbp": p["price_pence"] / 100})
            items.append({"quantity": q, "price_data": {"currency": CURRENCY, "unit_amount": p["price_pence"],
                                                        "product_data": {"name": label, "tax_code": "txcd_99999999",
                                                                         "metadata": {"shop_product_id": pid}}}})
        subtotal = sum(l["quantity"] * round(l["unit_gbp"] * 100) for l in lines)
        delivery = await delivery_pence()
        kwargs.update(mode="payment", line_items=items, shipping_address_collection={"allowed_countries": ["GB"]},
                      shipping_options=[{"shipping_rate_data": {"type": "fixed_amount", "display_name": "UK delivery",
                                                                "fixed_amount": {"amount": delivery, "currency": CURRENCY}}}])
        amount = subtotal + delivery
        tax_mode = TAX_PHYSICAL
        tx.update(lines=lines, subtotal_pence=subtotal, delivery_pence=delivery,
                  description=", ".join(f"{l['quantity']}× {l['name']}" for l in lines))

    if free:
        return await _admin_fulfil(tx, uid, origin)
    kwargs["metadata"] = meta
    try:
        session = await run_in_threadpool(create_session, kwargs, tax_mode)
    except stripe.StripeError as e:
        logger.error("checkout failed: %s", e)
        raise HTTPException(502, "Checkout couldn't start. Please try again.")
    await db.payment_transactions.insert_one({
        **tx, "session_id": session.id, "user_id": uid, "amount_cents": amount, "currency": CURRENCY,
        "status": "initiated", "payment_status": "pending", "fulfilled": False, "created_at": now(), "updated_at": now()})
    return CheckoutOut(checkout_url=session.url, session_id=session.id)


@router.get("/payments/status/{session_id}", response_model=PaymentStatus)  # unauthenticated: status fields only
async def payment_status(session_id: str):
    record = await db.payment_transactions.find_one({"session_id": session_id}, {"_id": 0})
    if not record:
        raise HTTPException(404, "Payment not found")
    if record["payment_status"] == "paid" and not record.get("fulfilled"):
        try:
            await retry_fulfilment(session_id)  # member is waiting on the success page: try the hand-over again now
        except Exception:
            logger.exception("status-page fulfilment retry failed for %s", session_id)
    elif record["payment_status"] in OPEN:
        stripe_ready()
        try:
            s = await run_in_threadpool(stripe.checkout.Session.retrieve, session_id)
            if s.payment_status in PAID:
                await mark_paid(s.to_dict())
                record = await db.payment_transactions.find_one({"session_id": session_id}, {"_id": 0})
        except stripe.StripeError:
            pass
    return PaymentStatus(session_id=session_id, kind=record.get("kind", ""), status=record["status"],
                         payment_status=record["payment_status"], fulfilled=bool(record.get("fulfilled")))


@router.get("/admin/payments/stuck", response_model=list[StuckPayment])
async def stuck_payments(_: dict = Depends(require_role("admin"))):
    """Paid checkouts where the member hasn't received what they bought yet."""
    docs = await db.payment_transactions.find({"payment_status": "paid", "fulfilled": {"$ne": True}}, {"_id": 0}).sort("updated_at", -1).to_list(200)
    users = {u["user_id"]: u for u in await db.users.find({"user_id": {"$in": [d["user_id"] for d in docs]}}, {"_id": 0, "user_id": 1, "email": 1, "first_name": 1}).to_list(200)}
    return [StuckPayment(session_id=d["session_id"], kind=d.get("kind", ""), description=d.get("description", ""),
                         amount_gbp=(d.get("amount_paid_cents") or d.get("amount_cents") or 0) / 100,
                         member_email=users.get(d["user_id"], {}).get("email", ""), member_name=users.get(d["user_id"], {}).get("first_name", ""),
                         attempts=d.get("fulfil_attempts", 0), error=d.get("fulfil_error_message", ""),
                         paid_at=d.get("paid_at") or d.get("updated_at")) for d in docs]


@router.post("/admin/payments/{session_id}/retry", response_model=PaymentStatus)
async def retry_stuck(session_id: str, _: dict = Depends(require_role("admin"))):
    try:
        await retry_fulfilment(session_id)
    except stripe.StripeError:
        raise HTTPException(502, "Couldn't reach Stripe — try again in a minute")
    record = await db.payment_transactions.find_one({"session_id": session_id}, {"_id": 0})
    if not record:
        raise HTTPException(404, "Payment not found")
    if not record.get("fulfilled"):
        raise HTTPException(409, f"Still not fulfilled: {record.get('fulfil_error_message') or 'unknown error'}")
    return PaymentStatus(session_id=session_id, kind=record.get("kind", ""), status=record["status"],
                         payment_status=record["payment_status"], fulfilled=True)


@router.post("/payments/portal", response_model=PortalOut)
async def billing_portal(body: PortalIn, request: Request, me: dict = Depends(current_member)):
    origin = _check_origin(body.origin_url, request)
    if not me.get("stripe_customer_id"):
        raise HTTPException(409, "No membership billing to manage yet")
    stripe_ready()
    try:
        s = await run_in_threadpool(stripe.billing_portal.Session.create, customer=me["stripe_customer_id"],
                                    return_url=f"{origin}/account")
    except stripe.StripeError as e:
        logger.error("portal failed: %s", e)
        raise HTTPException(502, "Billing management isn't available right now")
    return PortalOut(url=s.url)


async def _sync_subscription(obj: dict) -> None:
    status = MEMBERSHIP_STATUS.get(obj.get("status"), None)
    end = obj.get("current_period_end") or ((obj.get("items") or {}).get("data") or [{}])[0].get("current_period_end")
    changes = {"membership_renews_at": datetime.fromtimestamp(end, timezone.utc) if end and status == "active" else None}
    if status:
        changes["membership_status"] = status
    if obj.get("cancel_at_period_end") and status == "active":
        changes["membership_cancels_at_period_end"] = True
    else:
        changes["membership_cancels_at_period_end"] = False
    await db.users.update_one({"stripe_subscription_id": obj["id"]}, {"$set": changes})
    await db.payment_transactions.update_many({"stripe_subscription_id": obj["id"]},
                                              {"$set": {"subscription_status": obj.get("status"), "updated_at": now()}})


async def sync_refund(tx: dict, full: bool, refunded_pence: int) -> None:
    """Keep bookings and shop orders in step with refunds made in Stripe (dashboard or app). Idempotent."""
    kind, uid, amount = tx.get("kind"), tx["user_id"], f"£{refunded_pence / 100:.2f}"
    if kind in ("walk", "assessment") and tx.get("booking_id"):
        from routers.bookings import COLL
        coll = db[COLL[kind]]
        b = await coll.find_one({"id": tx["booking_id"]}, {"_id": 0})
        if not b or not full or b.get("refunded"):
            return
        changes = {"refunded": True, "refunded_at": now()}
        if b["status"] == "confirmed":  # refunded outside the app: the place is given up
            changes.update(status="cancelled", cancelled_at=now(), cancel_reason="refunded")
        await coll.update_one({"id": b["id"], "refunded": {"$ne": True}}, {"$set": changes})
        await notify(uid, f"Your {amount} refund for {tx.get('description') or 'your booking'} has been processed"
                          + (" and the booking has been cancelled." if b["status"] == "confirmed" else "."), "/booking")
    elif kind == "shop":
        order = await db.shop_orders.find_one({"session_id": tx["session_id"]}, {"_id": 0})
        if not order:
            return
        if not full:
            await db.shop_orders.update_one({"id": order["id"]}, {"$set": {
                "note": (order.get("note", "") + f" Partial refund {amount} in Stripe.").strip(), "updated_at": now()}})
            return
        res = await db.shop_orders.update_one({"id": order["id"], "status": {"$ne": "refunded"}},
                                              {"$set": {"status": "refunded", "refunded_at": now(), "updated_at": now()}})
        if res.modified_count and not order.get("stock_issue") and not order.get("stock_restored"):
            for line in order["lines"]:  # put the items back on the shelf
                inc = {"stock": line["quantity"]}
                if line.get("size"):
                    inc[f"sizes.{line['size']}"] = line["quantity"]
                await db.shop_products.update_one({"id": line["product_id"]}, {"$inc": inc})
            await db.shop_orders.update_one({"id": order["id"]}, {"$set": {"stock_restored": True}})
        if res.modified_count:
            await notify(uid, f"Your {amount} refund for your Wild Hound order has been processed.", "/shop/orders")


@router.post("/stripe/webhook")  # exact path /api/stripe/webhook
async def stripe_webhook(request: Request):
    stripe_ready()
    payload, secret = await request.body(), os.environ.get("STRIPE_WEBHOOK_SECRET")
    try:
        if secret:
            event = stripe.Webhook.construct_event(payload, request.headers.get("stripe-signature", ""), secret)
        else:
            event = await run_in_threadpool(stripe.Event.retrieve, json.loads(payload)["id"])
    except (ValueError, KeyError, TypeError, stripe.SignatureVerificationError, stripe.InvalidRequestError):
        raise HTTPException(400, "Invalid event")
    event = event.to_dict()
    obj, t = event["data"]["object"], event["type"]
    if t in ("checkout.session.completed", "checkout.session.async_payment_succeeded"):
        if obj.get("payment_status") in PAID:
            await mark_paid(obj)
    elif t in ("checkout.session.async_payment_failed", "checkout.session.expired"):
        state = "failed" if t.endswith("failed") else "expired"
        await db.payment_transactions.update_one(
            {"session_id": obj["id"], "payment_status": {"$ne": "paid"}},
            {"$set": {"status": state, "payment_status": state, "updated_at": now()}})
        tx = await db.payment_transactions.find_one({"session_id": obj["id"], "booking_id": {"$exists": True}}, {"_id": 0})
        if tx and tx.get("payment_status") != "paid":
            from routers.bookings import release_hold
            await release_hold(tx["kind"], tx["booking_id"])
    elif t in ("customer.subscription.created", "customer.subscription.updated", "customer.subscription.deleted"):
        await _sync_subscription(obj)
    elif t == "charge.refunded":
        state = "refunded" if obj.get("refunded") else "partially_refunded"
        tx = await db.payment_transactions.find_one_and_update(
            {"stripe_payment_intent_id": obj.get("payment_intent")},
            {"$set": {"status": state, "payment_status": state, "refunded_pence": obj.get("amount_refunded"), "updated_at": now()}},
            projection={"_id": 0})
        if tx:
            await sync_refund(tx, full=bool(obj.get("refunded")), refunded_pence=obj.get("amount_refunded") or 0)
    return {"received": True}
