"""Booking and shop-order confirmation emails (logo header, best-effort: never blocks fulfilment). The HTML is the
same as lib/mailers.py; the idempotency keys are the same too, so a retried hand-over never emails twice."""
import logging
import os
from datetime import timezone
from html import escape

from apps.core.brand import email_logo_html
from apps.core.mailer import EMAIL_FROM_NAME, send_email
from apps.data.models import User


logger = logging.getLogger(__name__)
LABEL = {"walk": "hill walk", "assessment": "assessment"}


def _app() -> str:
    app = (os.environ.get("APP_URL") or "").rstrip("/")
    return app if app.startswith("https://") else ""


def _wrap(title: str, body: str) -> str:
    return (f'<table role="presentation" width="100%" style="background:#FBF8EE"><tr><td style="padding:24px;font-family:Arial,sans-serif;color:#1D3525">'
            f'{email_logo_html()}<h2 style="margin:0 0 12px">{escape(title)}</h2>{body}'
            f'<p>Happy trails,<br>The Wild Hound Club team</p>'
            f'<p style="font-size:12px;color:#5C6B5E">Sent by {escape(EMAIL_FROM_NAME)}. We never ask for your password or card details by email.</p>'
            f'</td></tr></table>')


def _button(href: str, text: str) -> str:
    return (f'<p style="margin:20px 0"><a href="{escape(href)}" style="background:#1D3525;color:#EFE8D3;padding:12px 20px;'
            f'border-radius:999px;text-decoration:none;font-weight:bold">{escape(text)}</a></p>')


def booking_html(first: str, dog: str, ev: dict, kind: str, paid_gbp: float) -> str:
    app = _app()
    when = ev["start_at"].astimezone(timezone.utc).strftime("%A %d %B %Y at %H:%M (UTC)")
    paid = f"<br><strong>Paid:</strong> £{paid_gbp:.2f} (full refund if you cancel 48+ hours before)" if paid_gbp else "<br><strong>Price:</strong> free with membership"
    body = (f'<p>Hi {escape(first or "there")}, {escape(dog)} is booked on the {kind} <strong>{escape(ev.get("title", ""))}</strong>.</p>'
            f'<p><strong>When:</strong> {escape(when)}<br><strong>Meeting point:</strong> {escape(ev.get("location") or "see the app")}{paid}</p>'
            f'<p>The night before, run through your packing list so you and your dog have everything you need.</p>')
    if app:
        body += _button(f"{app}/explore/packing", "Open your packing list") + \
            f'<p><a href="{escape(app)}/booking" style="color:#1D3525;font-weight:bold">View or cancel your booking</a></p>'
    return _wrap("You're booked in!", body)


def order_html(first: str, order: dict) -> str:
    app = _app()
    rows = "".join(f'<tr><td style="padding:4px 0">{escape(str(l.get("name", "Item")))} × {int(l.get("quantity", 1))}</td>'
                   f'<td style="padding:4px 0;text-align:right">£{float(l.get("unit_gbp", l.get("price_gbp", 0))) * int(l.get("quantity", 1)):.2f}</td></tr>'
                   for l in order.get("lines", []))
    body = (f'<p>Hi {escape(first or "there")}, thanks for your order! We\'ll let you know when it\'s on its way.</p>'
            f'<table role="presentation" width="100%" style="max-width:420px;font-size:14px;border-collapse:collapse">{rows}'
            f'<tr><td style="padding:4px 0;border-top:1px solid #D9CEB4">UK delivery</td><td style="padding:4px 0;border-top:1px solid #D9CEB4;text-align:right">£{order.get("delivery_gbp", 0):.2f}</td></tr>'
            f'<tr><td style="padding:4px 0"><strong>Total</strong></td><td style="padding:4px 0;text-align:right"><strong>£{order.get("total_gbp", 0):.2f}</strong></td></tr></table>'
            f'<p style="font-size:12px;color:#5C6B5E">Order {escape(order["id"][:8].upper())}</p>')
    if app:
        body += _button(f"{app}/shop/orders", "View your order")
    return _wrap("Order confirmed", body)


def _user(uid) -> dict:
    return User.objects.filter(user_id=uid).values("email", "first_name").first() or {}


def send_booking_confirmation(kind: str, booking: dict, ev: dict, dog: dict) -> None:
    try:
        user = _user(booking["owner_id"])
        if not user.get("email"):
            return
        send_email(to=[user["email"]], subject=f"Booked: {ev.get('title', 'your ' + LABEL[kind])}",
                   html=booking_html(user.get("first_name", ""), dog.get("name", "your dog"), ev, LABEL[kind],
                                     (booking.get("amount_pence") or 0) / 100 if booking.get("amount_pence") else 0),
                   idempotency_key=f"whc-booking-{booking['id']}")
    except Exception as exc:
        logger.error("booking confirmation email failed for %s: %s", booking.get("id"), exc)


def send_order_confirmation(order: dict) -> None:
    try:
        if not order.get("customer_email"):
            return
        user = _user(order["user_id"])
        send_email(to=[order["customer_email"]], subject="Your Wild Hound Club order",
                   html=order_html(user.get("first_name", ""), order), idempotency_key=f"whc-order-{order['id']}")
    except Exception as exc:
        logger.error("order confirmation email failed for %s: %s", order.get("id"), exc)


def waitlist_html(name: str) -> str:
    first = escape((name or "there").split()[0])
    app = _app()
    body = (f"<p>Hi {first},</p>"
            "<p>Thanks for your interest in Wild Hound Club — you're on the waiting list. 🐾</p>"
            "<p>We're keeping memberships small while we grow, so every member gets proper support with their training, "
            "a local pack and our structured hill walks. As soon as new places open we'll email you first.</p>"
            "<p><b>What you'll get as a member:</b><br>"
            "• 14 trail skills, each with four levels and a Skill Master badge<br>"
            "• Find Your Pack — matched each month with nearby owners for pack walks<br>"
            "• Free structured hill walks and the Trail-Ready packing guide</p>"
            "<p>You don't need to do anything else for now. If your details change, just join the list again with the same email.</p>")
    if app:
        body += _button(app, "Visit Wild Hound Club")
    return _wrap("You're on the list!", body)


def send_waitlist_welcome(entry: dict) -> None:
    from django.utils import timezone as djtz

    from apps.data.models import WaitlistEntry
    try:
        send_email(to=[entry["email"]], subject="You're on the Wild Hound Club waiting list", html=waitlist_html(entry.get("name", "")),
                   idempotency_key=f"whc-waitlist-{entry['id']}")
        WaitlistEntry.objects.filter(id=entry["id"]).update(welcome_sent_at=djtz.now())
    except Exception:
        logger.exception("waitlist welcome email failed for %s", entry.get("id"))
