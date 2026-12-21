"""Hourly: email members booked on a walk or assessment starting in the next 20–30 hours (once per booking).
Same rules and email as FastAPI's lib/reminders.py; the booking is claimed (reminder_sent) before sending."""
import logging
import os
import time
from datetime import datetime, timedelta, timezone
from html import escape

from apps.accounts import members as m
from apps.commerce.bookings import find_bookings, set_booking
from apps.core.api import row
from apps.core.brand import email_logo_html
from apps.core.mailer import EMAIL_FROM_NAME, send_email
from apps.data.models import Event, User

logger = logging.getLogger(__name__)
LABEL = {"walk": "hill walk", "assessment": "assessment day"}
PAUSE_S = 2  # stay under the ~10 sends / 10 min provider limit in bursts


def _html(first: str, dog: str, ev: dict, kind: str) -> str:
    app = (os.environ.get("APP_URL") or "").rstrip("/")
    when = ev["start_at"].astimezone(timezone.utc).strftime("%A %d %B at %H:%M (UTC)")
    link = (f'<p><a href="{escape(app)}/booking" style="color:#1D3525;font-weight:bold">View your booking</a></p>'
            if app.startswith("https://") else "")
    return (f'<table role="presentation" width="100%" style="background:#FBF8EE"><tr><td style="padding:24px;font-family:Arial,sans-serif;color:#1D3525">'
            f'{email_logo_html()}<h2 style="margin:0 0 12px">See you tomorrow!</h2>'
            f'<p>Hi {escape(first or "there")}, a reminder that {escape(dog)} is booked on the {kind} '
            f'<strong>{escape(ev["title"])}</strong>.</p>'
            f'<p><strong>When:</strong> {escape(when)}<br><strong>Meeting point:</strong> {escape(ev.get("location") or "see the app")}</p>'
            f'<p>Bring water for you and your dog, a long line, treats and poo bags.'
            + (f' Members can tick through the full <a href="{escape(app)}/explore/packing" style="color:#1D3525">packing list</a>.' if app.startswith("https://") else "")
            + f'</p>{link}'
            f'<p style="font-size:12px;color:#5C6B5E">Sent by {escape(EMAIL_FROM_NAME)}. We never ask for your password or card details by email.</p>'
            f'</td></tr></table>')


def send_due_reminders(pause: float = PAUSE_S) -> int:
    t = datetime.now(timezone.utc)
    events = [row(e) for e in Event.objects.filter(start_at__gte=t + timedelta(hours=20), start_at__lte=t + timedelta(hours=30),
                                                   cancelled=False).order_by("start_at")[:500]]
    sent = 0
    for ev in events:
        for b in find_bookings(["confirmed"], event_id=ev["id"], reminder_sent=False):
            user = User.objects.filter(user_id=b["owner_id"]).values("email", "first_name", "deletion_scheduled_for").first() or {}
            dog = m.get_dog(b["dog_id"]) or {}
            if not user.get("email") or user.get("deletion_scheduled_for"):
                continue
            # claim first so a crash or overlap never double-sends
            if not set_booking(b["id"], only_if={"reminder_sent": False}, reminder_sent=True):
                continue
            try:
                send_email(to=[user["email"]], subject=f"Reminder: {ev['title']} tomorrow",
                           html=_html(user.get("first_name", ""), dog.get("name", "your dog"), ev, LABEL[ev["kind"]]),
                           idempotency_key=f"whc-reminder-{b['id']}")
                sent += 1
            except Exception as exc:
                logger.error("reminder %s failed: %s", b["id"], exc)
                set_booking(b["id"], reminder_sent=False)
            time.sleep(pause)
    return sent
