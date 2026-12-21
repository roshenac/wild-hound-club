"""Contact form and sign-ups/waiting list. Same contract as FastAPI's routers/contact.py and routers/waitlist.py:
admins can close new sign-ups; while closed, people join an interest waiting list instead (public, no account)."""
import os
import threading
import uuid
from datetime import datetime, timedelta, timezone
from html import escape

from django.db import IntegrityError, connection, transaction

from apps.commerce.mailers import send_waitlist_welcome
from apps.community.packs import km, postcode_point
from apps.content.views import _is_uuid
from apps.core.access import signups_open
from apps.core.api import ApiError, api_path, endpoint, row
from apps.core.mailer import send_email
from apps.core.middleware import client_ip
from apps.data.models import ContactMessage, User, WaitlistAttempt, WaitlistEntry as EntryRow
from apps.training.catalogue import get_config, set_config
from models.contact import ContactIn, ContactOut
from models.waitlist import SignupAdmin, SignupStatus, WaitlistArea, WaitlistEntry, WaitlistIn, WaitlistMap, WaitlistOut

LIMIT_PER_HOUR = 5
PER_IP_PER_HOUR = 10
PACK_RADIUS_KM = 15
MIN_PACK = 2  # same as Find Your Pack
TOPIC = {"general": "General question", "membership": "Membership", "booking": "Walks & bookings", "shop": "Shop order",
         "training": "Training & skills", "other": "Other"}


def now() -> datetime:
    return datetime.now(timezone.utc)


# ---------- contact ----------
@endpoint("POST", access="member", body=ContactIn, response=ContactOut)
def contact(request):
    me, body = request.member, request.payload
    if ContactMessage.objects.filter(user_id=me["user_id"], created_at__gte=now() - timedelta(hours=1)).count() >= LIMIT_PER_HOUR:
        raise ApiError(429, "You've sent a few messages already — please wait a little before sending another")
    to = os.environ.get("CONTACT_EMAIL", "").strip()
    if not to:
        raise ApiError(503, "The contact form isn't set up yet")
    mid = str(uuid.uuid4())
    ContactMessage.objects.create(id=mid, user_id=me["user_id"], account_email=me.get("email", ""), **body.model_dump(),
                                  created_at=now(), sent=False)
    topic = TOPIC[body.topic]
    html = (f'<div style="font-family:Arial,sans-serif;color:#1D3525;max-width:560px">'
            f'<h2 style="margin:0 0 8px">New message from the Wild Hound Club app</h2>'
            f'<p><b>From:</b> {escape(body.name)} &lt;<a href="mailto:{escape(body.email)}">{escape(body.email)}</a>&gt;<br>'
            f'<b>Topic:</b> {escape(topic)}<br><b>Account email:</b> {escape(me.get("email", ""))}</p>'
            f'<div style="white-space:pre-wrap;border-left:3px solid #C8962E;padding:8px 12px;background:#F7F3EA">{escape(body.message)}</div>'
            f'<p style="font-size:12px;color:#5C6B5E">Reply to this person at {escape(body.email)}.</p></div>')
    send_email(to=[to], subject=f"[Wild Hound contact] {topic} — {body.name}", html=html, idempotency_key=f"whc-contact-{mid}")
    ContactMessage.objects.filter(id=mid).update(sent=True)
    return ContactOut(id=mid, sent=True)


# ---------- sign-ups and waiting list ----------
@endpoint("GET", response=SignupStatus)
def signup_status(request):
    return SignupStatus(open=signups_open())


def record_attempt(ip: str, per_hour: int) -> bool:
    """Log one waiting-list attempt for this IP. False (nothing logged) once the hourly limit is reached.
    Rows older than 24h are cleared here."""
    t = now()
    with transaction.atomic():
        WaitlistAttempt.objects.filter(at__lt=t - timedelta(hours=24)).delete()
        if WaitlistAttempt.objects.filter(ip=ip, at__gte=t - timedelta(hours=1)).count() >= per_hour:
            return False
        WaitlistAttempt.objects.create(ip=ip, at=t)
        return True


def join(email: str, fields: dict) -> tuple[dict, bool]:
    """Upsert the live entry for this email (one live entry per email). Returns (entry, created)."""
    data = {**fields, "email": email, "updated_at": now()}
    for _ in range(2):
        try:
            with transaction.atomic():
                if EntryRow.objects.filter(email=email, removed=False).update(**data):
                    return row(EntryRow.objects.get(email=email, removed=False)), False
                return row(EntryRow.objects.create(**data)), True
        except IntegrityError:  # a simultaneous first join: the second becomes an update
            continue
    return row(EntryRow.objects.get(email=email, removed=False)), False


@endpoint("POST", body=WaitlistIn, response=WaitlistOut)
def join_waitlist(request):
    body = request.payload
    # the same visitor address as the rest of Django's rate limits (FastAPI trusted the client-supplied left-most
    # X-Forwarded-For entry, which let anyone dodge the hourly limit)
    if not record_attempt(client_ip(request), PER_IP_PER_HOUR):
        raise ApiError(429, "Too many requests — please try again later")
    entry, created = join(body.email.lower(), body.model_dump(exclude={"email"}))
    if created:  # brand-new entry: friendly "you're on the list" email, in the background
        caller = threading.get_ident()

        def _send():
            try:
                send_waitlist_welcome(entry)
            finally:
                if threading.get_ident() != caller:  # the thread's own database connection
                    connection.close()
        threading.Thread(target=_send, daemon=True).start()
    return WaitlistOut(ok=True, already=not created)


def waitlist() -> list[dict]:
    return [row(e) for e in EntryRow.objects.filter(removed=False).order_by("created_at")[:5000]]


def _district(pc: str) -> str:  # "S10 2TN" / "s102tn" / "S10" -> "S10"
    p = "".join(pc.split()).upper()
    return p[:-3] if len(p) >= 5 else p


@endpoint("GET", access="admin", response=WaitlistMap)
def waitlist_map(request):
    """Waiting-list people grouped by postcode district, with how many are close enough to form a pack."""
    groups: dict[str, list[str]] = {}
    unplaced = 0
    for d in waitlist():
        dist = _district(d.get("postcode", "")) if d.get("postcode") else ""
        if dist:
            groups.setdefault(dist, []).append(d["name"])
        else:
            unplaced += 1
    pts = {}
    for dist, names in groups.items():
        p = postcode_point(dist)
        if p:
            pts[dist] = p
        else:
            unplaced += len(names)
    areas = []
    for dist, (lat, lng) in pts.items():
        nearby = sum(len(groups[o]) for o, q in pts.items() if km((lat, lng), q) <= PACK_RADIUS_KM)
        areas.append(WaitlistArea(district=dist, lat=lat, lng=lng, count=len(groups[dist]), nearby=nearby,
                                  pack_ready=nearby >= MIN_PACK, names=groups[dist][:20]))
    return WaitlistMap(areas=sorted(areas, key=lambda a: -a.nearby), unplaced=unplaced, radius_km=PACK_RADIUS_KM, min_pack=MIN_PACK)


@endpoint("GET", access="admin", response=SignupAdmin)
def admin_signups(request):
    docs = waitlist()
    emails = {e.lower() for e in User.objects.filter(email__in={d["email"] for d in docs if d["email"]})
              .values_list("email", flat=True) if e}
    return SignupAdmin(open=signups_open(), closed_since=get_config().get("signups_closed_at"),
                       waitlist=[WaitlistEntry(**{k: v for k, v in d.items() if k in WaitlistEntry.model_fields},
                                               has_account=d["email"] in emails) for d in docs])


@endpoint("PUT", access="admin", body=SignupStatus, response=SignupStatus)
def set_signups(request):
    body = request.payload
    set_config(signups_open=body.open, signups_closed_at=None if body.open else now())
    return SignupStatus(open=body.open)


@endpoint("DELETE", access="admin", status=204)
def remove_entry(request, entry_id: str):
    if not _is_uuid(entry_id) or not EntryRow.objects.filter(id=entry_id).update(removed=True, removed_at=now()):
        raise ApiError(404, "Not found")


urlpatterns = [
    api_path("contact", contact),
    api_path("signup-status", signup_status),
    api_path("waitlist", join_waitlist),
    api_path("admin/waitlist/map", waitlist_map),
    api_path("admin/signups", admin_signups, set_signups),
    api_path("admin/waitlist/<str:entry_id>", remove_entry),
]
