"""One-time welcome email for new members (first sign-in). Same content and idempotency as lib/welcome.py."""
import logging
import os
import threading
from html import escape

from django.db import close_old_connections, transaction

from apps.core.brand import email_logo_html
from apps.core.mailer import EMAIL_FROM_NAME, send_email
from apps.data.models import User

logger = logging.getLogger(__name__)


def _html(first: str) -> str:
    app = (os.environ.get("APP_URL") or "").rstrip("/")
    cta = (f'<p style="margin:20px 0"><a href="{escape(app)}/" style="background:#1D3525;color:#EFE8D3;padding:12px 20px;'
           f'border-radius:999px;text-decoration:none;font-weight:bold">Open Wild Hound Club</a></p>' if app.startswith("https://") else "")
    steps = [("Add your dog", "Head to My Dogs and add a profile — name, breed and a photo."),
             ("Start Loose-Lead Legends", "Your first skill is free. Tick off Level 1 – Foundation at your own pace."),
             ("Log your practice", "Every session you log builds your dog's history and earns progress."),
             ("Book a hill walk", "Monthly structured walks unlock that walk's skill — free for members."),
             ("Find your pack", "Opt in to monthly matching to meet nearby owners whose dogs are a good fit.")]
    items = "".join(f'<li style="margin-bottom:8px"><strong>{escape(t)}</strong> — {escape(d)}</li>' for t, d in steps)
    return (f'<table role="presentation" width="100%" style="background:#FBF8EE"><tr><td style="padding:24px;font-family:Arial,sans-serif;color:#1D3525">'
            f'{email_logo_html()}<h2 style="margin:0 0 12px">Welcome to the pack, {escape(first or "friend")}!</h2>'
            f'<p>We\'re so glad you and your hound are here. Here\'s how to get started:</p><ol style="padding-left:20px">{items}</ol>{cta}'
            f'<p>Happy trails,<br>The Wild Hound Club team</p>'
            f'<p style="font-size:12px;color:#5C6B5E">Sent by {escape(EMAIL_FROM_NAME)} because you created an account. '
            f'We never ask for your password or card details by email.</p></td></tr></table>')


def send_welcome(uid: str) -> None:
    # claim first (atomic flag flip) so concurrent first requests never double-send
    if not User.objects.filter(user_id=uid, welcome_sent=False).update(welcome_sent=True):
        return
    member = User.objects.filter(user_id=uid).values("email", "first_name").first()
    if not member or not member["email"]:
        return
    try:
        send_email(to=[member["email"]], subject="Welcome to Wild Hound Club", html=_html(member["first_name"] or ""),
                   idempotency_key=f"whc-welcome-{uid}")
    except Exception as exc:
        logger.error("welcome email failed for %s: %s", uid, exc)
        User.objects.filter(user_id=uid).update(welcome_sent=False)


def _run(uid: str) -> None:
    try:
        send_welcome(uid)
    finally:
        close_old_connections()


def queue_welcome(uid: str) -> None:
    """After the current transaction commits, send in the background (a Celery task from Stage 6)."""
    transaction.on_commit(lambda: threading.Thread(target=_run, args=(uid,), daemon=True).start())
