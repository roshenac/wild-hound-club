"""Walk and assessment bookings. Capacity counts confirmed bookings plus fresh
checkout holds (checked under a row lock on the event); cancelling a paid booking 48h+ before the start refunds through
Stripe; an admin cancelling an event refunds everyone."""
import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

import stripe
from django.db import transaction
from django.db.models import Q

from apps.accounts import members as m
from apps.commerce.checkout import check_origin, require_admin_free
from apps.commerce.payments import acceptance, award, create_session, require_terms, stripe_ready, tx_create
from apps.core.api import ApiError, api_path, endpoint, row
from apps.core.notify import notify
from apps.data.models import AssessmentWaitlistEntry, Event as EventRow, EventBooking, EventReport, PointsEntry, Skill, User
from apps.training.catalogue import get_config, get_skill
from apps.training.progress import award as raw_award, unlock
from apps.training.stages import achieve, approve_in_person_assessment
from models.bookings import (AssessmentWaitlistRow, AssessmentWaitlistStatus, AttendanceIn, BookIn, BookOut, Booking,
                             CancelOut, Event, EventIn, EventReportIn, EventReportRow, EventReportStatusIn)

logger = logging.getLogger(__name__)
KINDS = ("walk", "assessment", "workshop")
HOLD = timedelta(minutes=35)          # Stripe sessions expire after 30 min
REFUND_WINDOW = timedelta(hours=48)
LABEL = {"walk": "walk", "assessment": "assessment", "workshop": "workshop"}
EVENT_COLS = {f.column: f.attname for f in EventRow._meta.concrete_fields}
BOOKING_COLS = {f.column: f.attname for f in EventBooking._meta.concrete_fields}


def now() -> datetime:
    return datetime.now(timezone.utc)


# ---------- booking helpers ----------
def live() -> Q:
    return Q(status="confirmed") | Q(status="pending_payment", created_at__gte=now() - HOLD)


def get_event(event_id: str) -> Optional[dict]:
    x = EventRow.objects.filter(id=event_id).first() if m.is_uuid(event_id) else None
    return row(x) if x else None


def taken(event_id: str) -> int:
    return EventBooking.objects.filter(live(), event_id=event_id).count()


def get_booking(booking_id: str, **where) -> Optional[dict]:
    if not m.is_uuid(booking_id):
        return None
    x = EventBooking.objects.filter(id=booking_id, **{BOOKING_COLS[k]: v for k, v in where.items() if v is not None}).first()
    return row(x) if x else None


def set_booking(booking_id: str, only_if: Optional[dict] = None, **changes) -> int:
    return EventBooking.objects.filter(id=booking_id, **(only_if or {})).update(**{BOOKING_COLS[k]: v for k, v in changes.items()})


def find_bookings(statuses, **where) -> list[dict]:
    qs = EventBooking.objects.filter(status__in=list(statuses), **{BOOKING_COLS[k]: v for k, v in where.items()})
    return [row(x) for x in qs.order_by("created_at")[:10000]]


def hold_place(event_id: str, kind: str, dog_id: str, owner_id: str, booking_id: str, amount_pence: int) -> str:
    """Hold a place. Returns "ok", "duplicate" (this dog already holds a place) or "full"."""
    with transaction.atomic():
        ev = EventRow.objects.select_for_update().get(id=event_id)
        if EventBooking.objects.filter(live(), event_id=event_id, dog_id=dog_id).exists():
            return "duplicate"
        if EventBooking.objects.filter(live(), event_id=event_id).count() >= ev.capacity:
            return "full"
        EventBooking.objects.create(id=booking_id, kind=kind, event_id=event_id, dog_id=dog_id, owner_id=owner_id,
                                    status="pending_payment", amount_pence=amount_pence)
        return "ok"


def price_pence(kind: str, ev: Optional[dict] = None) -> int:
    if ev and ev.get("price_pence") is not None:
        return int(ev["price_pence"])
    cfg = get_config()
    default = 10 if kind == "walk" else 40
    config_key = "walk_price_gbp" if kind == "walk" else "assessment_price_gbp"
    return round(float(cfg.get(config_key, default)) * 100)


def event_out(ev: dict, me: Optional[dict] = None) -> Event:
    skill = get_skill(ev.get("skill_slug")) if ev.get("skill_slug") else None
    mine = list(EventBooking.objects.filter(live(), event_id=ev["id"], owner_id=me["user_id"]).values_list("dog_id", flat=True)) if me else []
    return Event(**ev, skill_name=skill["name"] if skill else "", price_gbp=price_pence(ev["kind"], ev) / 100,
                 member_free=ev.get("source", "official") == "community" or (ev["kind"] == "walk" and ev.get("source", "official") == "official"),
                 spots_left=max(0, ev["capacity"] - taken(ev["id"])), booked_dog_ids=mine,
                 can_manage=bool(me and ev.get("source") == "community" and ev.get("created_by") == me["user_id"]))


def event_or_404(event_id: str) -> dict:
    ev = get_event(event_id)
    if not ev:
        raise ApiError(404, "Event not found")
    return ev


# ---------- hand-over (called once per paid checkout from payments.fulfil) ----------
def confirm_booking(kind: str, booking_id: str, payment_intent: Optional[str] = None) -> None:
    b = get_booking(booking_id, kind=kind)
    if not b or b["status"] == "confirmed":
        return
    # guarded so two concurrent hand-overs confirm (and award) only once
    if not set_booking(booking_id, only_if={"status": b["status"]}, status="confirmed",
                       paid=bool(payment_intent) or b.get("paid", False), payment_intent=payment_intent, confirmed_at=now()):
        return
    ev = get_event(b["event_id"]) or {}
    dog = m.get_dog(b["dog_id"])
    if not dog:
        return
    msg = f"{dog['name']} is booked on “{ev.get('title', 'your event')}”."
    if kind == "walk":
        cfg = get_config()
        award(dog, f"booking:{booking_id}", int(cfg.get("walk_booking_points", 12)), f"Booked {ev.get('title', 'a hill walk')}")
        skill = get_skill(ev.get("skill_slug")) if ev.get("skill_slug") else None
        if skill and not skill.get("default_unlocked") and unlock(dog, skill["slug"], "walk"):
            award(dog, f"unlock:{dog['id']}:{skill['slug']}", int(cfg.get("unlock_skill_points", 10)), f"Unlocked {skill['name']}")
            msg += f" {skill['name']} is now unlocked."
    notify(b["owner_id"], msg, "/booking")


def release_hold(kind: str, booking_id: str) -> None:
    set_booking(booking_id, only_if={"status": "pending_payment"}, status="cancelled", cancelled_at=now(),
                cancel_reason="checkout_expired")


@endpoint("POST", access="member", status=204, bare_204=True)
def cancel_checkout(request, kind: str, booking_id: str):
    """Expire an abandoned Stripe Checkout and release its temporary event place."""
    if kind not in KINDS:
        raise ApiError(404, "Booking not found")
    b = get_booking(booking_id, kind=kind, owner_id=request.member["user_id"], status="pending_payment")
    if not b:
        return
    if b.get("session_id"):
        stripe_ready()
        try:
            session = stripe.checkout.Session.retrieve(b["session_id"])
            if session.status == "open":
                stripe.checkout.Session.expire(b["session_id"])
            elif session.status == "complete":
                raise ApiError(409, "Payment was completed or is still being processed. Refresh your bookings shortly.")
        except stripe.StripeError as e:
            logger.error("could not expire cancelled booking checkout %s: %s", booking_id, type(e).__name__)
            raise ApiError(502, "Checkout couldn't be cancelled right now. Please refresh your bookings shortly.")
    release_hold(kind, booking_id)


def cancel(kind: str, b: dict, refund: bool, reason: str) -> bool:
    refunded = False
    if refund and b.get("paid") and b.get("payment_intent"):
        stripe_ready()
        try:
            stripe.Refund.create(payment_intent=b["payment_intent"])
            refunded = True
        except stripe.StripeError as e:
            logger.error("refund failed for booking %s: %s", b["id"], e)
            raise ApiError(502, "The refund couldn't be processed right now. Please try again shortly.")
    set_booking(b["id"], status="cancelled", cancelled_at=now(), refunded=refunded, cancel_reason=reason)
    if kind == "walk":  # take back the booking points (the skill unlock is kept)
        dog = m.get_dog(b["dog_id"])
        earned = PointsEntry.objects.filter(source_key=f"booking:{b['id']}").values("points").first()
        if dog and earned:
            raw_award(dog, f"booking-cancel:{b['id']}", -earned["points"], "Walk booking cancelled")
    return refunded


def booking_out(kind: str, b: dict, admin: bool = False) -> Booking:
    ev = get_event(b["event_id"]) or {}
    dog = m.get_dog(b["dog_id"]) or {}
    owner = (User.objects.filter(user_id=b["owner_id"]).values("first_name", "last_name", "email").first() or {}) if admin else {}
    return Booking(**{k: v for k, v in b.items() if k in Booking.model_fields and k != "kind"}, kind=kind,
                   event_title=ev.get("title", "Event"), start_at=ev.get("start_at", b["created_at"]),
                   location=ev.get("location", ""), dog_name=dog.get("name", ""), event_cancelled=bool(ev.get("cancelled")),
                   owner_name=" ".join(filter(None, [owner.get("first_name"), owner.get("last_name")])),
                   owner_email=owner.get("email", ""), amount_gbp=b.get("amount_pence", 0) / 100)


# ---------- member routes ----------
@endpoint("GET", access="member", response=list[Event])
def upcoming(request):
    evs = EventRow.objects.filter(start_at__gte=now(), cancelled=False).order_by("start_at")[:500]
    return [event_out(row(x), request.member) for x in evs]


@endpoint("POST", access="member", body=BookIn, response=BookOut)
def book(request, event_id: str):
    body, me = request.payload, request.member
    origin = check_origin(body.origin_url, request)
    admin_free = require_admin_free(me, body.admin_free)
    if not admin_free:
        require_terms(me, body.terms_version)
    ev = event_or_404(event_id)
    if ev.get("cancelled") or ev["start_at"] <= now():
        raise ApiError(409, "This event is no longer open for booking")
    dog = m.get_dog(body.dog_id, owner_id=me["user_id"])
    if not dog:
        raise ApiError(404, "Dog not found")
    if ev.get("source") == "community" and me.get("membership_status") != "active":
        raise ApiError(403, "An active membership is needed to join community walks")
    free = admin_free or ev.get("source") == "community" or (ev["kind"] == "walk" and me.get("membership_status") == "active")
    amount = 0 if free else price_pence(ev["kind"], ev)
    bid = str(uuid.uuid4())
    held = hold_place(event_id, ev["kind"], dog["id"], me["user_id"], bid, amount)
    if held == "duplicate":
        raise ApiError(409, f"{dog['name']} is already booked on this {LABEL[ev['kind']]}")
    if held == "full":
        raise ApiError(409, "Sorry, this event is full")
    if free:
        confirm_booking(ev["kind"], bid)
        return BookOut(status="confirmed", booking_id=bid)
    stripe_ready()
    kind = ev["kind"]
    kwargs = dict(mode="payment", allow_promotion_codes=True, line_items=[{"quantity": 1, "price_data": {
        "currency": "gbp", "unit_amount": amount, "product_data": {"name": f"{ev['title']} — {dog['name']}", "tax_code": "txcd_20030000"}}}],
        success_url=f"{origin}/payment/success?session_id={{CHECKOUT_SESSION_ID}}",
        cancel_url=f"{origin}/payment/cancel?kind={kind}&booking_id={bid}",
        expires_at=int((now() + timedelta(minutes=30)).timestamp()), metadata={"user_id": me["user_id"], "kind": kind, "booking_id": bid})
    if me.get("stripe_customer_id"):
        kwargs["customer"] = me["stripe_customer_id"]
    elif me.get("email"):
        kwargs["customer_email"] = me["email"]
    try:
        session = create_session(kwargs, "calc_only")
    except stripe.StripeError as e:
        logger.error("booking checkout failed: %s", type(e).__name__)
        release_hold(kind, bid)
        raise ApiError(502, "Checkout couldn't start. Please try again.")
    tx_create({"meta": {"acceptance": acceptance("booking")}, "session_id": session.id, "user_id": me["user_id"], "kind": kind, "booking_id": bid, "dog_id": dog["id"],
               "description": f"{ev['title']} for {dog['name']}", "amount_cents": amount, "currency": "gbp",
               "status": "initiated", "payment_status": "pending", "fulfilled": False})
    set_booking(bid, session_id=session.id)
    return BookOut(status="checkout", checkout_url=session.url, booking_id=bid)


@endpoint("GET", access="member", response=list[Booking])
def my_bookings(request):
    out = [booking_out(b["kind"], b) for b in find_bookings(["confirmed", "cancelled"], owner_id=request.member["user_id"])]
    return sorted(out, key=lambda b: b.start_at)


@endpoint("POST", access="member", response=CancelOut)
def cancel_booking(request, kind: str, booking_id: str):
    if kind not in KINDS:
        raise ApiError(404, "Booking not found")
    b = get_booking(booking_id, kind=kind, owner_id=request.member["user_id"], status="confirmed")
    if not b:
        raise ApiError(404, "Booking not found")
    start = event_or_404(b["event_id"])["start_at"]
    if start <= now():
        raise ApiError(409, "This event has already started")
    refunded = cancel(kind, b, refund=start - now() >= REFUND_WINDOW, reason="member")
    if refunded:
        msg = "Booking cancelled. Your refund is on its way (usually 5–10 days)."
    elif b.get("paid"):
        msg = "Booking cancelled. Cancellations within 48 hours of the start aren't refunded."
    else:
        msg = "Booking cancelled."
    return CancelOut(refunded=refunded, message=msg)


def require_member_host(request) -> None:
    if request.member.get("membership_status") != "active":
        raise ApiError(403, "An active membership is needed to organise community walks")


@endpoint("POST", access="member", body=EventIn, response=Event, status=201)
def create_community_event(request):
    require_member_host(request)
    body = request.payload
    if body.kind != "walk":
        raise ApiError(422, "Members can create community walks")
    if body.start_at <= now():
        raise ApiError(422, "Choose a future date and time")
    doc = {"id": str(uuid.uuid4()), **body.model_dump(exclude={"price_gbp"}), "kind": "walk", "source": "community",
           "price_pence": 0, "skill_slug": None, "cancelled": False, "created_by": request.member["user_id"], "created_at": now()}
    EventRow.objects.create(**{EVENT_COLS[k]: v for k, v in doc.items() if k in EVENT_COLS})
    return event_out(doc, request.member)


@endpoint("PUT", access="member", body=EventIn, response=Event)
def update_community_event(request, event_id: str):
    require_member_host(request)
    ev = event_or_404(event_id)
    if ev.get("source") != "community" or ev.get("created_by") != request.member["user_id"]:
        raise ApiError(404, "Community walk not found")
    body = request.payload
    if body.kind != "walk" or body.start_at <= now():
        raise ApiError(422, "Choose a future community walk date and time")
    if body.capacity < taken(event_id):
        raise ApiError(409, "Capacity can't be lower than the places already joined")
    changes = {**body.model_dump(exclude={"price_gbp", "skill_slug"}), "price_pence": 0, "skill_slug": None}
    EventRow.objects.filter(id=event_id).update(**{EVENT_COLS[k]: v for k, v in changes.items() if k in EVENT_COLS})
    for booking in find_bookings(["confirmed"], event_id=event_id):
        notify(booking["owner_id"], f"Details have changed for the community walk “{body.title}”. Please check the event before you travel.", "/booking")
    return event_out({**ev, **changes}, request.member)


@endpoint("POST", access="member", response=CancelOut)
def cancel_community_event(request, event_id: str):
    require_member_host(request)
    ev = event_or_404(event_id)
    if ev.get("source") != "community" or ev.get("created_by") != request.member["user_id"]:
        raise ApiError(404, "Community walk not found")
    if ev.get("cancelled"):
        raise ApiError(409, "Already cancelled")
    EventRow.objects.filter(id=event_id).update(cancelled=True, cancelled_at=now())
    people = find_bookings(["confirmed"], event_id=event_id)
    for booking in people:
        cancel("walk", booking, refund=False, reason="event_cancelled")
        notify(booking["owner_id"], f"The community walk “{ev['title']}” has been cancelled by its organiser.", "/booking")
    return CancelOut(refunded=False, message=f"Walk cancelled. {len(people)} attendee(s) notified.")


@endpoint("POST", access="member", body=EventReportIn, response=EventReportRow, status=201)
def report_event(request, event_id: str):
    ev = event_or_404(event_id)
    if ev.get("cancelled"):
        raise ApiError(409, "This event is no longer available to report")
    report, created = EventReport.objects.get_or_create(event_id=event_id, reporter_id=request.member["user_id"], defaults={
        "reason": request.payload.reason.strip(), "details": request.payload.details.strip()})
    if not created:
        raise ApiError(409, "You've already reported this event")
    return EventReportRow(id=report.id, event_id=event_id, event_title=ev["title"], reporter_id=request.member["user_id"],
                          reason=report.reason, details=report.details, created_at=report.created_at)


# ---------- admin ----------
def check_skill(body: EventIn) -> None:
    if body.kind == "assessment" and not body.skill_slug:
        raise ApiError(422, "Choose the skill this assessment is for")
    if body.skill_slug and not get_skill(body.skill_slug, active_only=True):
        raise ApiError(422, "Choose a valid skill")


def check_assessment_slot(body: EventIn, event_id: Optional[str] = None) -> None:
    if body.kind != "assessment" or not body.skill_slug or body.start_at <= now():
        return
    qs = EventRow.objects.filter(kind="assessment", skill_slug_id=body.skill_slug, cancelled=False, start_at__gt=now())
    if event_id:
        qs = qs.exclude(id=event_id)
    if qs.exists():
        skill = get_skill(body.skill_slug) or {"name": "this skill"}
        raise ApiError(409, f"An upcoming assessment for {skill['name']} already exists. Edit that event or wait until it has passed.")


def notify_assessment_waitlist(skill_slug: Optional[str]) -> None:
    if not skill_slug:
        return
    skill = get_skill(skill_slug) or {"name": skill_slug}
    entries = list(AssessmentWaitlistEntry.objects.filter(skill_slug_id=skill_slug).order_by("created_at"))
    for entry in entries:
        dog = m.get_dog(entry.dog_id)
        dog_name = dog["name"] if dog else "your dog"
        notify(entry.owner_id, f"An in-person assessment date for {skill['name']} is now available for {dog_name}.",
               f"/booking?kind=assessment&skill={skill_slug}")
    if entries:
        AssessmentWaitlistEntry.objects.filter(id__in=[entry.id for entry in entries]).delete()


@endpoint("GET", access="member", response=AssessmentWaitlistStatus)
def assessment_waitlist_status(request, dog_id: str, slug: str):
    dog = m.get_dog(dog_id, owner_id=request.member["user_id"])
    if not dog:
        raise ApiError(404, "Dog not found")
    if not get_skill(slug, active_only=True):
        raise ApiError(404, "Skill not found")
    event_available = EventRow.objects.filter(kind="assessment", skill_slug_id=slug, cancelled=False, start_at__gt=now()).exists()
    joined = AssessmentWaitlistEntry.objects.filter(dog_id=dog_id, owner_id=request.member["user_id"], skill_slug_id=slug).exists()
    return AssessmentWaitlistStatus(joined=joined, event_available=event_available)


@endpoint("POST", access="member", response=AssessmentWaitlistStatus, status=201)
def join_assessment_waitlist(request, dog_id: str, slug: str):
    dog = m.get_dog(dog_id, owner_id=request.member["user_id"])
    if not dog:
        raise ApiError(404, "Dog not found")
    if not get_skill(slug, active_only=True):
        raise ApiError(404, "Skill not found")
    if EventRow.objects.filter(kind="assessment", skill_slug_id=slug, cancelled=False, start_at__gt=now()).exists():
        raise ApiError(409, "An assessment date is already available. Please choose that event instead.")
    AssessmentWaitlistEntry.objects.get_or_create(dog_id=dog_id, owner_id=request.member["user_id"], skill_slug_id=slug)
    return AssessmentWaitlistStatus(joined=True)


@endpoint("GET", access="admin", response=list[AssessmentWaitlistRow])
def admin_assessment_waitlist(request):
    out = []
    for entry in AssessmentWaitlistEntry.objects.select_related("dog", "owner").order_by("skill_slug_id", "created_at")[:1000]:
        dog, owner = m.get_dog(entry.dog_id), User.objects.filter(user_id=entry.owner_id).values("first_name", "last_name", "email").first() or {}
        skill = get_skill(entry.skill_slug_id) or {}
        if dog:
            out.append(AssessmentWaitlistRow(id=entry.id, dog_id=entry.dog_id, dog_name=dog["name"],
                owner_name=" ".join(filter(None, [owner.get("first_name"), owner.get("last_name")])),
                owner_email=owner.get("email", ""), skill_slug=entry.skill_slug_id,
                skill_name=skill.get("name", entry.skill_slug_id), created_at=entry.created_at))
    return out


@endpoint("GET", access="admin", response=list[EventReportRow])
def admin_event_reports(request):
    reports = EventReport.objects.filter(status="open").order_by("created_at")[:1000]
    event_map = {str(event.id): event.title for event in EventRow.objects.filter(id__in=[report.event_id for report in reports])}
    return [EventReportRow(id=report.id, event_id=report.event_id, event_title=event_map.get(str(report.event_id), "Event"),
                           reporter_id=report.reporter_id, reason=report.reason, details=report.details, created_at=report.created_at)
            for report in reports]


@endpoint("PATCH", access="admin", body=EventReportStatusIn, status=204, bare_204=True)
def dismiss_event_report(request, report_id: str):
    if not m.is_uuid(report_id):
        raise ApiError(404, "Event report not found")
    if not EventReport.objects.filter(id=report_id, status="open").update(status=request.payload.status):
        raise ApiError(404, "Event report not found")


@endpoint("GET", access="admin", response=list[Event])
def admin_events(request):
    return [event_out(row(x)) for x in EventRow.objects.filter(start_at__gte=now() - timedelta(days=60)).order_by("start_at")[:500]]


@endpoint("POST", access="admin", body=EventIn, response=Event, status=201)
def create_event(request):
    body = request.payload
    check_skill(body)
    with transaction.atomic():
        if body.kind == "assessment" and body.skill_slug:
            Skill.objects.select_for_update().filter(slug=body.skill_slug).first()
        check_assessment_slot(body)
        fields = body.model_dump(exclude={"price_gbp"})
        doc = {"id": str(uuid.uuid4()), **fields, "price_pence": round(body.price_gbp * 100) if body.price_gbp is not None else None,
               "source": "official", "skill_slug": body.skill_slug,
               "cancelled": False, "created_by": request.member["user_id"], "created_at": now()}
        EventRow.objects.create(**{EVENT_COLS[k]: v for k, v in doc.items() if k in EVENT_COLS})
    if body.kind == "assessment":
        notify_assessment_waitlist(body.skill_slug)
    return event_out(doc)


@endpoint("PUT", access="admin", body=EventIn, response=Event)
def update_event(request, event_id: str):
    body = request.payload
    ev = event_or_404(event_id)
    check_skill(body)
    if body.kind != ev["kind"]:
        raise ApiError(422, "An event's type can't be changed")
    if body.capacity < taken(ev["id"]):
        raise ApiError(409, "Capacity can't be lower than the places already booked")
    with transaction.atomic():
        if body.kind == "assessment" and body.skill_slug:
            Skill.objects.select_for_update().filter(slug=body.skill_slug).first()
        check_assessment_slot(body, event_id)
        changes = {**body.model_dump(exclude={"price_gbp"}), "price_pence": round(body.price_gbp * 100) if body.price_gbp is not None else None,
                   "skill_slug": body.skill_slug}
        EventRow.objects.filter(id=event_id).update(**{EVENT_COLS[k]: v for k, v in changes.items() if k in EVENT_COLS})
    for b in find_bookings(["confirmed"], event_id=event_id):
        notify(b["owner_id"], f"Details have changed for “{body.title}”. Please check the event before you travel.", "/booking")
    if body.kind == "assessment" and body.start_at > now() and not ev.get("cancelled"):
        notify_assessment_waitlist(body.skill_slug)
    return event_out({**ev, **changes})


@endpoint("POST", access="admin", response=CancelOut)
def cancel_event(request, event_id: str):
    ev = event_or_404(event_id)
    if ev.get("cancelled"):
        raise ApiError(409, "Already cancelled")
    EventRow.objects.filter(id=event_id).update(cancelled=True, cancelled_at=now())
    n = 0
    for b in find_bookings(["confirmed"], event_id=event_id):
        refunded = cancel(ev["kind"], b, refund=True, reason="event_cancelled")
        n += refunded
        notify(b["owner_id"], f"“{ev['title']}” has been cancelled." + (" You'll receive a full refund." if refunded else ""), "/booking")
    return CancelOut(refunded=n > 0, message=f"Event cancelled. {n} refund(s) issued.")


@endpoint("GET", access="admin", response=list[Booking])
def event_bookings(request, event_id: str):
    ev = event_or_404(event_id)
    return [booking_out(ev["kind"], b, admin=True) for b in find_bookings(["confirmed", "cancelled"], event_id=event_id)]


@endpoint("PATCH", access="admin", body=AttendanceIn, response=Booking)
def mark_attendance(request, kind: str, booking_id: str):
    body = request.payload
    if kind not in KINDS:
        raise ApiError(404, "Booking not found")
    b = get_booking(booking_id, kind=kind, status="confirmed")
    if not b:
        raise ApiError(404, "Booking not found")
    changes = {"attended": body.attended}
    if kind == "assessment":
        changes["result"] = body.result
    set_booking(booking_id, **changes)
    dog = m.get_dog(b["dog_id"])
    if dog and kind == "walk" and body.attended:
        n = EventBooking.objects.filter(dog_id=dog["id"], kind="walk", attended=True).count()
        achieve(dog["owner_id"], dog["id"], f"hill-hound:{dog['id']}", "hill-hound", "Hill Hound", "First hill walk")
        if n >= 3:
            achieve(dog["owner_id"], dog["id"], f"trail-regular:{dog['id']}", "trail-regular", "Trail Regular", "Three hill walks attended")
    if dog and kind == "assessment" and body.attended and body.result == "passed":
        achieve(dog["owner_id"], dog["id"], f"assessment-ace:{dog['id']}", "assessment-ace", "Assessment Ace", "Passed an assessment day")
        ev = get_event(b["event_id"]) or {}
        if ev.get("skill_slug"):
            approve_in_person_assessment(dog, ev["skill_slug"], request.member["user_id"])
    if kind == "assessment" and body.result and body.result != b.get("result"):
        ev = get_event(b["event_id"]) or {}
        text = "passed" if body.result == "passed" else "has feedback ready — not quite there yet"
        skill = get_skill(ev["skill_slug"]) if ev.get("skill_slug") else None
        passed_skill = bool(dog and body.attended and body.result == "passed" and skill)
        suffix = f" {dog['name']} has passed {skill['name']} and earned Skill Master." if passed_skill else ""
        notify(b["owner_id"], f"Assessment result for “{ev.get('title', 'your assessment')}”: {text}.{suffix}",
               f"/skills/{ev['skill_slug']}" if passed_skill else "/booking")
    return booking_out(kind, {**b, **changes}, admin=True)


urlpatterns = [
    api_path("events", upcoming),
    api_path("community/events", create_community_event),
    api_path("community/events/<str:event_id>", update_community_event),
    api_path("community/events/<str:event_id>/cancel", cancel_community_event),
    api_path("events/<str:event_id>/report", report_event),
    api_path("dogs/<str:dog_id>/skills/<str:slug>/assessment-waitlist", assessment_waitlist_status, join_assessment_waitlist),
    api_path("events/<str:event_id>/book", book),
    api_path("bookings/<str:kind>/<str:booking_id>/checkout-cancel", cancel_checkout),
    api_path("bookings", my_bookings),
    api_path("bookings/<str:kind>/<str:booking_id>/cancel", cancel_booking),
    api_path("admin/events", admin_events, create_event),
    api_path("admin/assessment-waitlist", admin_assessment_waitlist),
    api_path("admin/event-reports", admin_event_reports),
    api_path("admin/event-reports/<str:report_id>", dismiss_event_report),
    api_path("admin/events/<str:event_id>", update_event),
    api_path("admin/events/<str:event_id>/cancel", cancel_event),
    api_path("admin/events/<str:event_id>/bookings", event_bookings),
    api_path("admin/bookings/<str:kind>/<str:booking_id>", mark_attendance),
]
