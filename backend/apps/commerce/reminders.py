"""Hourly: notify members about walks/assessments starting in the next 20–30 hours (once per booking)."""
import logging
from datetime import datetime, timedelta, timezone

from apps.accounts import members as m
from apps.commerce.bookings import find_bookings, set_booking
from apps.core.api import row
from apps.core.notify import notify
from apps.data.models import Event, User

logger = logging.getLogger(__name__)


def send_due_reminders() -> int:
    t = datetime.now(timezone.utc)
    events = [row(e) for e in Event.objects.filter(start_at__gte=t + timedelta(hours=20), start_at__lte=t + timedelta(hours=30),
                                                   cancelled=False).order_by("start_at")[:500]]
    sent = 0
    for ev in events:
        for b in find_bookings(["confirmed"], event_id=ev["id"], reminder_sent=False):
            user = User.objects.filter(user_id=b["owner_id"]).values("deletion_scheduled_for").first() or {}
            dog = m.get_dog(b["dog_id"]) or {}
            if user.get("deletion_scheduled_for"):
                continue
            # Claim first so overlapping hourly runs cannot create duplicate notifications.
            if not set_booking(b["id"], only_if={"reminder_sent": False}, reminder_sent=True):
                continue
            try:
                notify(b["owner_id"], f"Reminder: {dog.get('name', 'Your dog')} is booked on {ev['title']} tomorrow.", "/booking")
                sent += 1
            except Exception as exc:
                logger.error("reminder %s failed: %s", b["id"], exc)
                set_booking(b["id"], reminder_sent=False)
    return sent
