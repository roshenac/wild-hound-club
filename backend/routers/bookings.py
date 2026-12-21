"""Hill walks (£25/dog, free for active members, unlocks the walk's skill) and assessment days (£40).
Capacity counts confirmed bookings plus fresh checkout holds. Cancelling a paid booking 48h+
before the start refunds through Stripe; admins cancelling an event refunds everyone."""
import asyncio
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from typing import Optional

import stripe
from pymongo.errors import DuplicateKeyError
from fastapi import APIRouter, Depends, HTTPException, Request
from starlette.concurrency import run_in_threadpool

from lib.terms import require_terms
from lib.auth import current_member, require_role
from lib.db import db
from models.bookings import (AttendanceIn, BookIn, BookOut, Booking, CancelOut, Event, EventIn)
from routers.payments import _check_origin, award, create_session, logger, notify, require_admin_free, stripe_ready, unlock

router = APIRouter()
COLL = {"walk": "walk_bookings", "assessment": "assessment_bookings"}
HOLD = timedelta(minutes=35)          # Stripe sessions expire after 30 min
REFUND_WINDOW = timedelta(hours=48)
LABEL = {"walk": "hill walk", "assessment": "assessment day"}


def now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(d: datetime) -> datetime:
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


async def _cfg() -> dict:
    return await db.app_config.find_one({"key": "main"}, {"_id": 0}) or {}


async def _price_pence(kind: str) -> int:
    cfg = await _cfg()
    return round(float(cfg.get("walk_price_gbp" if kind == "walk" else "assessment_price_gbp", 25 if kind == "walk" else 40)) * 100)


@asynccontextmanager
async def event_lock(event_id: str):
    """Serialises bookings for one event (across requests and server processes) so the capacity check and the
    insert happen together: no overselling the last place, no booking the same dog twice."""
    key = f"event:{event_id}"
    for _ in range(50):  # ~5 s
        try:
            await db.booking_locks.insert_one({"_id": key, "until": now() + timedelta(seconds=15)})
            break
        except DuplicateKeyError:
            await db.booking_locks.delete_one({"_id": key, "until": {"$lt": now()}})  # stale lock from a crashed request
            await asyncio.sleep(0.1)
    else:
        raise HTTPException(409, "Lots of people are booking right now — please try again in a moment")
    try:
        yield
    finally:
        await db.booking_locks.delete_one({"_id": key})


def _live(q: dict) -> dict:
    """Bookings that hold a place: confirmed, or a checkout started in the last 35 minutes."""
    return {**q, "$or": [{"status": "confirmed"}, {"status": "pending_payment", "created_at": {"$gte": now() - HOLD}}]}


async def _taken(ev: dict) -> int:
    return await db[COLL[ev["kind"]]].count_documents(_live({"event_id": ev["id"]}))


async def _event_out(ev: dict, me: Optional[dict] = None) -> Event:
    skill = await db.skills.find_one({"slug": ev.get("skill_slug")}, {"_id": 0, "name": 1}) if ev.get("skill_slug") else None
    mine = []
    if me:
        mine = [b["dog_id"] for b in await db[COLL[ev["kind"]]].find(
            _live({"event_id": ev["id"], "owner_id": me["user_id"]}), {"_id": 0, "dog_id": 1}).to_list(20)]
    return Event(**ev, skill_name=skill["name"] if skill else "", price_gbp=await _price_pence(ev["kind"]) / 100,
                 member_free=ev["kind"] == "walk", spots_left=max(0, ev["capacity"] - await _taken(ev)), booked_dog_ids=mine)


async def _get_event(event_id: str) -> dict:
    ev = await db.events.find_one({"id": event_id}, {"_id": 0})
    if not ev:
        raise HTTPException(404, "Event not found")
    return ev


# ---------- fulfilment (called once per paid checkout from payments.fulfil) ----------
async def confirm_booking(kind: str, booking_id: str, payment_intent: Optional[str] = None) -> None:
    coll = db[COLL[kind]]
    b = await coll.find_one({"id": booking_id}, {"_id": 0})
    if not b or b["status"] == "confirmed":
        return
    await coll.update_one({"id": booking_id}, {"$set": {"status": "confirmed", "paid": bool(payment_intent) or b.get("paid", False),
                                                        "payment_intent": payment_intent, "confirmed_at": now()}})
    ev = await db.events.find_one({"id": b["event_id"]}, {"_id": 0}) or {}
    dog = await db.dogs.find_one({"id": b["dog_id"]}, {"_id": 0})
    if not dog:
        return
    msg = f"{dog['name']} is booked on “{ev.get('title', 'your event')}”."
    if kind == "walk":
        cfg = await _cfg()
        await award(dog, f"booking:{booking_id}", int(cfg.get("walk_booking_points", 12)), f"Booked {ev.get('title', 'a hill walk')}")
        skill = await db.skills.find_one({"slug": ev.get("skill_slug")}, {"_id": 0}) if ev.get("skill_slug") else None
        if skill and not skill.get("default_unlocked") and await unlock(dog, skill["slug"], "walk"):
            await award(dog, f"unlock:{dog['id']}:{skill['slug']}", int(cfg.get("unlock_skill_points", 10)), f"Unlocked {skill['name']}")
            msg += f" {skill['name']} is now unlocked."
    await notify(b["owner_id"], msg, "/booking")
    from lib.mailers import send_booking_confirmation
    await send_booking_confirmation(kind, b, ev, dog)


async def release_hold(kind: str, booking_id: str) -> None:
    await db[COLL[kind]].update_one({"id": booking_id, "status": "pending_payment"},
                                    {"$set": {"status": "cancelled", "cancelled_at": now(), "cancel_reason": "checkout_expired"}})


def _refund(payment_intent: str) -> None:
    stripe.Refund.create(payment_intent=payment_intent)


async def _cancel(kind: str, b: dict, refund: bool, reason: str) -> bool:
    refunded = False
    if refund and b.get("paid") and b.get("payment_intent"):
        stripe_ready()
        try:
            await run_in_threadpool(_refund, b["payment_intent"])
            refunded = True
        except stripe.StripeError as e:
            logger.error("refund failed for booking %s: %s", b["id"], e)
            raise HTTPException(502, "The refund couldn't be processed right now. Please try again shortly.")
    await db[COLL[kind]].update_one({"id": b["id"]}, {"$set": {"status": "cancelled", "cancelled_at": now(),
                                                               "refunded": refunded, "cancel_reason": reason}})
    if kind == "walk":  # take back the booking points (the skill unlock is kept)
        dog = await db.dogs.find_one({"id": b["dog_id"]}, {"_id": 0})
        earned = await db.points_ledger.find_one({"source_key": f"booking:{b['id']}"}, {"_id": 0, "points": 1})
        if dog and earned:
            try:
                await db.points_ledger.insert_one({"id": str(uuid.uuid4()), "source_key": f"booking-cancel:{b['id']}",
                                                   "dog_id": dog["id"], "owner_id": dog["owner_id"], "points": -earned["points"],
                                                   "reason": "Walk booking cancelled", "created_at": now()})
            except DuplicateKeyError:
                pass
    return refunded


async def _booking_out(kind: str, b: dict, admin: bool = False) -> Booking:
    ev = await db.events.find_one({"id": b["event_id"]}, {"_id": 0}) or {}
    dog = await db.dogs.find_one({"id": b["dog_id"]}, {"_id": 0, "name": 1}) or {}
    owner = await db.users.find_one({"user_id": b["owner_id"]}, {"_id": 0}) if admin else None
    return Booking(**{k: v for k, v in b.items() if k in Booking.model_fields}, kind=kind,
                   event_title=ev.get("title", "Event"), start_at=ev.get("start_at", b["created_at"]),
                   location=ev.get("location", ""), dog_name=dog.get("name", ""), event_cancelled=bool(ev.get("cancelled")),
                   owner_name=" ".join(filter(None, [(owner or {}).get("first_name"), (owner or {}).get("last_name")])),
                   owner_email=(owner or {}).get("email", ""), amount_gbp=b.get("amount_pence", 0) / 100)


async def _badge(dog: dict, key: str, badge: str, title: str, detail: str) -> None:
    try:
        await db.achievements.insert_one({"id": str(uuid.uuid4()), "key": key, "badge": badge, "title": title, "detail": detail,
                                          "user_id": dog["owner_id"], "dog_id": dog["id"], "created_at": now()})
    except DuplicateKeyError:
        pass


# ---------- member routes ----------
@router.get("/events", response_model=list[Event])
async def upcoming(me: dict = Depends(current_member)):
    docs = await db.events.find({"start_at": {"$gte": now()}, "cancelled": {"$ne": True}}, {"_id": 0}).sort("start_at", 1).to_list(200)
    return [await _event_out(d, me) for d in docs]


@router.post("/events/{event_id}/book", response_model=BookOut)
async def book(event_id: str, body: BookIn, request: Request, me: dict = Depends(current_member)):
    origin = _check_origin(body.origin_url, request)
    admin_free = require_admin_free(me, body.admin_free)
    if not admin_free:
        await require_terms(me, body.terms_version)
    ev = await _get_event(event_id)
    if ev.get("cancelled") or _aware(ev["start_at"]) <= now():
        raise HTTPException(409, "This event is no longer open for booking")
    dog = await db.dogs.find_one({"id": body.dog_id, "owner_id": me["user_id"]}, {"_id": 0})
    if not dog:
        raise HTTPException(404, "Dog not found")
    coll = db[COLL[ev["kind"]]]
    free = admin_free or (ev["kind"] == "walk" and me.get("membership_status") == "active")
    amount = 0 if free else await _price_pence(ev["kind"])
    bid = str(uuid.uuid4())
    async with event_lock(event_id):
        if await coll.find_one(_live({"event_id": event_id, "dog_id": dog["id"]})):
            raise HTTPException(409, f"{dog['name']} is already booked on this {LABEL[ev['kind']]}")
        if await _taken(ev) >= ev["capacity"]:
            raise HTTPException(409, "Sorry, this event is full")
        await coll.insert_one({"id": bid, "event_id": event_id, "dog_id": dog["id"], "owner_id": me["user_id"],
                               "status": "pending_payment", "paid": False, "amount_pence": amount, "refunded": False,
                               "attended": None, "result": None, "created_at": now()})
    if free:
        await confirm_booking(ev["kind"], bid)
        return BookOut(status="confirmed", booking_id=bid)

    stripe_ready()
    kind = ev["kind"]
    kwargs = dict(mode="payment", line_items=[{"quantity": 1, "price_data": {
        "currency": "gbp", "unit_amount": amount,
        "product_data": {"name": f"{ev['title']} — {dog['name']}", "tax_code": "txcd_20030000"}}}],
        success_url=f"{origin}/payment/success?session_id={{CHECKOUT_SESSION_ID}}",
        cancel_url=f"{origin}/payment/cancel?kind={kind}",
        expires_at=int((now() + timedelta(minutes=30)).timestamp()),
        metadata={"user_id": me["user_id"], "kind": kind, "booking_id": bid})
    if me.get("stripe_customer_id"):
        kwargs["customer"] = me["stripe_customer_id"]
    elif me.get("email"):
        kwargs["customer_email"] = me["email"]
    try:
        session = await run_in_threadpool(create_session, kwargs, "calc_only")
    except stripe.StripeError as e:
        logger.error("booking checkout failed: %s", e)
        await release_hold(kind, bid)
        raise HTTPException(502, "Checkout couldn't start. Please try again.")
    await db.payment_transactions.insert_one({
        "session_id": session.id, "user_id": me["user_id"], "kind": kind, "booking_id": bid, "dog_id": dog["id"],
        "description": f"{ev['title']} for {dog['name']}", "amount_cents": amount, "currency": "gbp",
        "status": "initiated", "payment_status": "pending", "fulfilled": False, "created_at": now(), "updated_at": now()})
    await coll.update_one({"id": bid}, {"$set": {"session_id": session.id}})
    return BookOut(status="checkout", checkout_url=session.url, booking_id=bid)


@router.get("/bookings", response_model=list[Booking])
async def my_bookings(me: dict = Depends(current_member)):
    out: list[Booking] = []
    for kind, coll in COLL.items():
        for b in await db[coll].find({"owner_id": me["user_id"], "event_id": {"$exists": True},
                                      "status": {"$in": ["confirmed", "cancelled"]}}, {"_id": 0}).to_list(500):
            out.append(await _booking_out(kind, b))
    return sorted(out, key=lambda b: b.start_at)


@router.post("/bookings/{kind}/{booking_id}/cancel", response_model=CancelOut)
async def cancel_booking(kind: str, booking_id: str, me: dict = Depends(current_member)):
    if kind not in COLL:
        raise HTTPException(404, "Booking not found")
    b = await db[COLL[kind]].find_one({"id": booking_id, "owner_id": me["user_id"], "status": "confirmed"}, {"_id": 0})
    if not b:
        raise HTTPException(404, "Booking not found")
    ev = await _get_event(b["event_id"])
    start = _aware(ev["start_at"])
    if start <= now():
        raise HTTPException(409, "This event has already started")
    in_window = start - now() >= REFUND_WINDOW
    refunded = await _cancel(kind, b, refund=in_window, reason="member")
    if refunded:
        msg = "Booking cancelled. Your refund is on its way (usually 5–10 days)."
    elif b.get("paid"):
        msg = "Booking cancelled. Cancellations within 48 hours of the start aren't refunded."
    else:
        msg = "Booking cancelled."
    return CancelOut(refunded=refunded, message=msg)


# ---------- admin ----------
async def _check_skill(body: EventIn) -> None:
    if body.kind == "walk" and body.skill_slug and not await db.skills.find_one({"slug": body.skill_slug, "active": True}):
        raise HTTPException(422, "Choose a valid skill")


@router.get("/admin/events", response_model=list[Event])
async def admin_events(_: dict = Depends(require_role("admin"))):
    docs = await db.events.find({"start_at": {"$gte": now() - timedelta(days=60)}}, {"_id": 0}).sort("start_at", 1).to_list(500)
    return [await _event_out(d) for d in docs]


@router.post("/admin/events", response_model=Event, status_code=201)
async def create_event(body: EventIn, admin: dict = Depends(require_role("admin"))):
    await _check_skill(body)
    doc = {"id": str(uuid.uuid4()), **body.model_dump(), "skill_slug": body.skill_slug if body.kind == "walk" else None,
           "cancelled": False, "created_by": admin["user_id"], "created_at": now()}
    await db.events.insert_one(doc.copy())
    return await _event_out(doc)


@router.put("/admin/events/{event_id}", response_model=Event)
async def update_event(event_id: str, body: EventIn, _: dict = Depends(require_role("admin"))):
    ev = await _get_event(event_id)
    await _check_skill(body)
    if body.kind != ev["kind"]:
        raise HTTPException(422, "An event's type can't be changed")
    if body.capacity < await _taken(ev):
        raise HTTPException(409, "Capacity can't be lower than the places already booked")
    changes = {**body.model_dump(), "skill_slug": body.skill_slug if body.kind == "walk" else None}
    await db.events.update_one({"id": event_id}, {"$set": changes})
    return await _event_out({**ev, **changes})


@router.post("/admin/events/{event_id}/cancel", response_model=CancelOut)
async def cancel_event(event_id: str, _: dict = Depends(require_role("admin"))):
    ev = await _get_event(event_id)
    if ev.get("cancelled"):
        raise HTTPException(409, "Already cancelled")
    await db.events.update_one({"id": event_id}, {"$set": {"cancelled": True, "cancelled_at": now()}})
    n = 0
    for b in await db[COLL[ev["kind"]]].find({"event_id": event_id, "status": "confirmed"}, {"_id": 0}).to_list(500):
        refunded = await _cancel(ev["kind"], b, refund=True, reason="event_cancelled")
        n += refunded
        await notify(b["owner_id"], f"“{ev['title']}” has been cancelled." + (" You'll receive a full refund." if refunded else ""), "/booking")
    return CancelOut(refunded=n > 0, message=f"Event cancelled. {n} refund(s) issued.")


@router.get("/admin/events/{event_id}/bookings", response_model=list[Booking])
async def event_bookings(event_id: str, _: dict = Depends(require_role("admin"))):
    ev = await _get_event(event_id)
    docs = await db[COLL[ev["kind"]]].find({"event_id": event_id, "status": {"$in": ["confirmed", "cancelled"]}}, {"_id": 0}) \
        .sort("created_at", 1).to_list(500)
    return [await _booking_out(ev["kind"], b, admin=True) for b in docs]


@router.patch("/admin/bookings/{kind}/{booking_id}", response_model=Booking)
async def mark_attendance(kind: str, booking_id: str, body: AttendanceIn, _: dict = Depends(require_role("admin"))):
    if kind not in COLL:
        raise HTTPException(404, "Booking not found")
    b = await db[COLL[kind]].find_one({"id": booking_id, "status": "confirmed"}, {"_id": 0})
    if not b:
        raise HTTPException(404, "Booking not found")
    changes = {"attended": body.attended}
    if kind == "assessment":
        changes["result"] = body.result
    await db[COLL[kind]].update_one({"id": booking_id}, {"$set": changes})
    dog = await db.dogs.find_one({"id": b["dog_id"]}, {"_id": 0})
    if dog and kind == "walk" and body.attended:
        n = await db.walk_bookings.count_documents({"dog_id": dog["id"], "attended": True})
        await _badge(dog, f"hill-hound:{dog['id']}", "hill-hound", "Hill Hound", "First hill walk")
        if n >= 3:
            await _badge(dog, f"trail-regular:{dog['id']}", "trail-regular", "Trail Regular", "Three hill walks attended")
    if dog and kind == "assessment" and body.result == "passed":
        await _badge(dog, f"assessment-ace:{dog['id']}", "assessment-ace", "Assessment Ace", "Passed an assessment day")
    if kind == "assessment" and body.result and body.result != b.get("result"):
        ev = await db.events.find_one({"id": b["event_id"]}, {"_id": 0}) or {}
        text = "passed" if body.result == "passed" else "has feedback ready — not quite there yet"
        await notify(b["owner_id"], f"Assessment result for “{ev.get('title', 'your assessment')}”: {text}.", "/booking")
    return await _booking_out(kind, {**b, **changes}, admin=True)
