"""Hourly: email members booked on a walk or assessment starting in the next 20–30 hours (once per booking)."""
import asyncio
import logging
import os
from datetime import datetime, timedelta, timezone
from html import escape

from lib.brand import email_logo_html

from emailer import EMAIL_FROM_NAME, send_email
from lib.db import db

logger = logging.getLogger(__name__)
LABEL = {"walk_bookings": "hill walk", "assessment_bookings": "assessment day"}


def _html(first: str, dog: str, ev: dict, kind: str) -> str:
    app = (os.environ.get("APP_URL") or "").rstrip("/")
    when = ev["start_at"].replace(tzinfo=timezone.utc).strftime("%A %d %B at %H:%M (UTC)")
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


async def send_due_reminders() -> int:
    now = datetime.now(timezone.utc)
    events = await db.events.find({"cancelled": {"$ne": True}, "start_at": {"$gte": now + timedelta(hours=20),
                                                                           "$lte": now + timedelta(hours=30)}}, {"_id": 0}).to_list(100)
    sent = 0
    for ev in events:
        coll = "walk_bookings" if ev["kind"] == "walk" else "assessment_bookings"
        for b in await db[coll].find({"event_id": ev["id"], "status": "confirmed", "reminder_sent": {"$ne": True}}, {"_id": 0}).to_list(200):
            user = await db.users.find_one({"user_id": b["owner_id"]}, {"_id": 0}) or {}
            dog = await db.dogs.find_one({"id": b["dog_id"]}, {"_id": 0, "name": 1}) or {}
            if not user.get("email") or user.get("deletion_scheduled_for"):
                continue
            # claim first so a crash or overlap never double-sends
            res = await db[coll].update_one({"id": b["id"], "reminder_sent": {"$ne": True}}, {"$set": {"reminder_sent": True}})
            if not res.modified_count:
                continue
            try:
                await send_email(to=[user["email"]], subject=f"Reminder: {ev['title']} tomorrow",
                                 html=_html(user.get("first_name", ""), dog.get("name", "your dog"), ev, LABEL[coll]),
                                 idempotency_key=f"whc-reminder-{b['id']}")
                sent += 1
            except Exception as exc:
                logger.error("reminder %s failed: %s", b["id"], exc)
                await db[coll].update_one({"id": b["id"]}, {"$set": {"reminder_sent": False}})
            await asyncio.sleep(2)  # stay under the ~10 sends / 10 min limit in bursts
    return sent


async def reminder_loop() -> None:
    while True:
        try:
            n = await send_due_reminders()
            if n:
                logger.info("reminders: sent %d", n)
        except Exception as exc:
            logger.error("reminder_loop: %s", exc)
        await asyncio.sleep(3600)
