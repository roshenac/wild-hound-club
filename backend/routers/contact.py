import os
import uuid
from datetime import datetime, timedelta, timezone
from html import escape

from fastapi import APIRouter, Depends, HTTPException

from emailer import send_email
from lib.auth import current_member
from lib.db import db
from models.contact import ContactIn, ContactOut

router = APIRouter()
LIMIT_PER_HOUR = 5
TOPIC = {"general": "General question", "membership": "Membership", "booking": "Walks & bookings", "shop": "Shop order",
         "training": "Training & skills", "other": "Other"}


@router.post("/contact", response_model=ContactOut)
async def contact(body: ContactIn, me: dict = Depends(current_member)):
    since = datetime.now(timezone.utc) - timedelta(hours=1)
    if await db.contact_messages.count_documents({"user_id": me["user_id"], "created_at": {"$gte": since}}) >= LIMIT_PER_HOUR:
        raise HTTPException(429, "You've sent a few messages already — please wait a little before sending another")
    to = os.environ.get("CONTACT_EMAIL", "").strip()
    if not to:
        raise HTTPException(503, "The contact form isn't set up yet")
    mid = str(uuid.uuid4())
    doc = {"id": mid, "user_id": me["user_id"], "account_email": me.get("email", ""), **body.model_dump(),
           "created_at": datetime.now(timezone.utc), "sent": False}
    await db.contact_messages.insert_one(doc.copy())
    topic = TOPIC[body.topic]
    html = (f'<div style="font-family:Arial,sans-serif;color:#1D3525;max-width:560px">'
            f'<h2 style="margin:0 0 8px">New message from the Wild Hound Club app</h2>'
            f'<p><b>From:</b> {escape(body.name)} &lt;<a href="mailto:{escape(body.email)}">{escape(body.email)}</a>&gt;<br>'
            f'<b>Topic:</b> {escape(topic)}<br><b>Account email:</b> {escape(me.get("email", ""))}</p>'
            f'<div style="white-space:pre-wrap;border-left:3px solid #C8962E;padding:8px 12px;background:#F7F3EA">{escape(body.message)}</div>'
            f'<p style="font-size:12px;color:#5C6B5E">Reply to this person at {escape(body.email)}.</p></div>')
    await send_email(to=[to], subject=f"[Wild Hound contact] {topic} — {body.name}", html=html, idempotency_key=f"whc-contact-{mid}")
    await db.contact_messages.update_one({"id": mid}, {"$set": {"sent": True}})
    return ContactOut(id=mid, sent=True)
