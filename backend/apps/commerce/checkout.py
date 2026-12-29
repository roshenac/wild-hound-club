"""Payment checkout orchestration and pricing endpoints."""
import logging
import os
import uuid

import stripe
from django.db import transaction

from apps.accounts import members as m
from apps.commerce import shop
from apps.core.access import effective_role
from apps.core.api import ApiError, api_path, endpoint, row
from apps.data.models import SkillPass, User
from apps.training.catalogue import list_skills
from apps.training.progress import unlocked_slugs
from models.payments import CheckoutIn, CheckoutOut, Pricing
from apps.commerce import payments as payment_service
from apps.commerce.payments import (
    CATALOG, CURRENCY, LOOKUP, PRICE_PENCE, TAX_DIGITAL, TAX_PHYSICAL,
    acceptance, delivery_pence, fulfil, now,
    require_terms, stripe_ready, tx_create,
)

logger = logging.getLogger(__name__)

@endpoint("GET", response=Pricing)
def pricing(request):
    return Pricing(membership_gbp=PRICE_PENCE["membership"] / 100, skill_unlock_gbp=PRICE_PENCE["skill_unlock"] / 100,
                   delivery_gbp=delivery_pence() / 100, payments_ready=bool(os.environ.get("STRIPE_SECRET_KEY")))


def check_origin(origin_url: str, request) -> str:
    # Never construct payment return links from an untrusted forwarded header.
    expected = os.environ.get("APP_URL", "").strip().rstrip("/") or request.build_absolute_uri("/").rstrip("/")
    if origin_url.rstrip("/") != expected:
        raise ApiError(400, "Invalid origin_url")
    return expected


def require_admin_free(me: dict, admin_free: bool) -> bool:
    if admin_free and effective_role(me.get("role")) != "admin":
        raise ApiError(403, "Only admins can skip payment")
    return admin_free


def admin_fulfil(tx: dict, uid: str, origin: str) -> CheckoutOut:
    """Admin shortcut: record a zero-amount transaction and fulfil it now, then show the normal success page."""
    sid = f"admin-{uuid.uuid4()}"
    doc = {**tx, "session_id": sid, "user_id": uid, "amount_cents": 0, "currency": CURRENCY, "status": "completed",
           "payment_status": "paid", "fulfilled": True, "admin_free": True, "created_at": now(), "updated_at": now()}
    if doc.get("kind") == "shop":
        doc.update(subtotal_pence=0, delivery_pence=0, order_note="Admin shortcut — no payment taken")
    tx_create(doc)
    fulfil(doc, {})
    return CheckoutOut(checkout_url=f"{origin}/payment/success?session_id={sid}", session_id=sid)


@endpoint("POST", access="member", status=204)
def admin_end_membership(request):
    """Admins can switch off a membership they gave themselves (no Stripe subscription) to see the non-member view."""
    me = request.member
    require_admin_free(me, True)
    if (me.get("membership_status") in ("active", "past_due")
            and me.get("membership_provider") in ("stripe", "apple")):
        raise ApiError(409, "This is a paid membership. Cancel it with the service that bills you.")
    User.objects.filter(user_id=me["user_id"]).update(membership_status="cancelled", membership_renews_at=None,
                                                       membership_provider="admin")


def _passed_all_previous(dog_id: str, skills: list[dict], skill: dict) -> bool:
    earlier = {s["slug"] for s in skills if s["order"] < skill["order"]}
    return earlier <= set(SkillPass.objects.filter(dog_id=dog_id).values_list("skill_slug_id", flat=True))


@endpoint("POST", access="member", body=CheckoutIn, response=CheckoutOut)
def checkout(request):
    if request.payload.kind == "membership":
        # Serialise the creation of usable Stripe links with account deletion.
        with transaction.atomic():
            user = User.objects.select_for_update().filter(pk=request.member["user_id"], access_state="active",
                                                           deletion_scheduled_for=None).first()
            if not user:
                raise ApiError(409, "Refresh your account before starting checkout.")
            return _checkout(request, {**request.member, **row(user)})
    return _checkout(request, request.member)


def _checkout(request, me):
    body = request.payload
    origin = check_origin(body.origin_url, request)
    free = require_admin_free(me, body.admin_free)
    if not free:
        if body.kind == "membership" and not body.immediate_service:
            raise ApiError(400, "Please confirm that you want membership to start immediately.")
        if body.kind == "skill_unlock" and not body.digital_consent:
            raise ApiError(400, "Please confirm immediate supply and the loss of the right to cancel.")
        require_terms(me, body.terms_version)
        stripe_ready()
    uid = me["user_id"]
    meta = {"user_id": uid, "kind": body.kind}
    tx: dict = {"kind": body.kind}
    kwargs: dict = dict(success_url=f"{origin}/payment/success?session_id={{CHECKOUT_SESSION_ID}}",
                        cancel_url=f"{origin}/payment/cancel?kind={body.kind}", allow_promotion_codes=True)
    if me.get("stripe_customer_id"):
        kwargs["customer"] = me["stripe_customer_id"]
    elif me.get("email"):
        kwargs["customer_email"] = me["email"]
    if body.kind in LOOKUP:
        amount = 0
        if not free:
            if body.kind == "membership":
                # Inline recurring pricing keeps live checkout aligned with the server price;
                # production catalog sync is intentionally disabled for live Stripe accounts.
                amount = PRICE_PENCE[body.kind]
                kwargs["line_items"] = [{"price_data": {
                    "currency": CURRENCY,
                    "unit_amount": amount,
                    "recurring": {"interval": "month"},
                    "product_data": {"name": "Wild Hound Club Membership", "tax_code": "txcd_10103001"},
                }, "quantity": 1}]
            else:
                prices = stripe.Price.list(lookup_keys=[LOOKUP[body.kind]], active=True, limit=1, expand=["data.product"]).data
                expected_name = next(entry["name"] for entry in CATALOG
                                     if any(p["lookup_key"] == LOOKUP[body.kind] for p in entry["prices"]))
                if (not prices or prices[0].product.name != expected_name
                        or prices[0].unit_amount != PRICE_PENCE[body.kind] or prices[0].currency != CURRENCY):
                    raise ApiError(503, "This product isn't available right now")
                if prices[0].recurring:
                    raise ApiError(503, "This product isn't available right now")
                kwargs["line_items"] = [{"price": prices[0].id, "quantity": 1}]
                amount = prices[0].unit_amount or 0
        tax_mode = TAX_DIGITAL
        if body.kind == "membership":
            if me.get("membership_status") in ("active", "past_due"):
                raise ApiError(409, "You already have a membership. Manage it from My Account.")
            kwargs["mode"] = "subscription"
            kwargs["subscription_data"] = {"metadata": meta}
            kwargs["custom_text"] = {"submit": {"message": (
                "Includes Find Your Pack: each month we match you with 2–5 nearby owners for pack walks and chat. "
                "Plus every skill unlocked for all your dogs, free places on official Wild Hound walks and free community walks.")}}
        else:
            dog = m.get_dog(body.dog_id or "", owner_id=uid)
            if not dog:
                raise ApiError(404, "Dog not found")
            skills = list_skills()
            skill = next((s for s in skills if s["slug"] == body.skill_slug), None)
            if not skill:
                raise ApiError(404, "Skill not found")
            if skill["slug"] in unlocked_slugs(dog["id"], skills):
                raise ApiError(409, f"{skill['name']} is already unlocked for {dog['name']}")
            if skill.get("requires_all_previous") and not _passed_all_previous(dog["id"], skills, skill):
                raise ApiError(409, "Pass the first 13 skills before unlocking this one")
            kwargs["mode"] = "payment"
            meta.update(dog_id=dog["id"], skill_slug=skill["slug"])
            tx.update(dog_id=dog["id"], skill_slug=skill["slug"], description=f"{skill['name']} for {dog['name']}")
    else:
        if not body.items:
            raise ApiError(422, "Your basket is empty")
        qty: dict[tuple[str, str], int] = {}
        for it in body.items:
            qty[(it.product_id, it.size or "")] = qty.get((it.product_id, it.size or ""), 0) + it.quantity
        products = {p["id"]: p for p in shop.products(ids={k[0] for k in qty}, active_only=True)}
        lines, items, per_product = [], [], {}
        for (pid, size), q in qty.items():
            p = products.get(pid)
            if not p:
                raise ApiError(409, "An item in your basket is no longer available")
            if p.get("members_only") and me.get("membership_status") != "active":
                raise ApiError(403, f"“{p['name']}” is for members only")
            if p.get("requires_skill") and p["requires_skill"] not in shop.passed_skills(uid):
                raise ApiError(403, f"“{p['name']}” unlocks when one of your dogs passes that skill")
            sizes = p.get("sizes") or {}
            if sizes:
                if size not in sizes:
                    raise ApiError(422, f"Choose a size for “{p['name']}”")
                if sizes[size] < q:
                    raise ApiError(409, f"Only {sizes[size]} “{p['name']}” left in size {size}")
            elif size:
                raise ApiError(422, f"“{p['name']}” doesn't come in sizes")
            per_product[pid] = per_product.get(pid, 0) + q
            if p["stock"] < per_product[pid]:
                raise ApiError(409, f"Only {p['stock']} “{p['name']}” left in stock")
            label = f"{p['name']} ({size})" if size else p["name"]
            lines.append({"product_id": pid, "size": size, "name": label, "quantity": q, "unit_gbp": p["price_pence"] / 100})
            items.append({"quantity": q, "price_data": {"currency": CURRENCY, "unit_amount": p["price_pence"],
                                                        "product_data": {"name": label, "tax_code": "txcd_99999999",
                                                                         "metadata": {"shop_product_id": pid}}}})
        subtotal = sum(x["quantity"] * round(x["unit_gbp"] * 100) for x in lines)
        delivery = delivery_pence()
        kwargs.update(mode="payment", line_items=items, shipping_address_collection={"allowed_countries": ["GB"]},
                      shipping_options=[{"shipping_rate_data": {"type": "fixed_amount", "display_name": "UK delivery",
                                                                "fixed_amount": {"amount": delivery, "currency": CURRENCY}}}])
        amount = subtotal + delivery
        tax_mode = TAX_PHYSICAL
        tx.update(lines=lines, subtotal_pence=subtotal, delivery_pence=delivery,
                  description=", ".join(f"{x['quantity']}× {x['name']}" for x in lines))
    if free:
        return admin_fulfil(tx, uid, origin)
    tx["meta"] = {"acceptance": acceptance(body.kind)}
    kwargs["metadata"] = meta
    try:
        session = payment_service.create_session(kwargs, tax_mode)
    except stripe.StripeError as e:
        logger.error("checkout failed: %s", type(e).__name__)
        raise ApiError(502, "Checkout couldn't start. Please try again.")
    tx_create({**tx, "session_id": session.id, "user_id": uid, "amount_cents": amount, "currency": CURRENCY,
               "status": "initiated", "payment_status": "pending", "fulfilled": False})
    return CheckoutOut(checkout_url=session.url, session_id=session.id)


urlpatterns = [
    api_path("payments/pricing", pricing),
    api_path("admin/shortcuts/end-membership", admin_end_membership),
    api_path("payments/checkout", checkout),
]


