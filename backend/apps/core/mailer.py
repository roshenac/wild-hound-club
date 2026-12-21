"""Email, chosen with EMAIL_BACKEND:

- `resend` (production): your own Resend account. RESEND_API_KEY, EMAIL_FROM_ADDRESS (on your verified domain).
- `smtp` (Docker dev): delivered to Mailpit (EMAIL_SMTP_HOST/EMAIL_SMTP_PORT); read them at http://localhost:8025.
- `console` (default for development): the email is written to the log. `file`: saved as .html under var/emails.
- `memory`: kept in `outbox` (automated tests).

Every email passes the safety guard (no forms, https-only links, no credential requests) before sending.
Idempotency keys make retried sends safe (Resend keeps them 24 hours).
"""
import logging
import os
import smtplib
from email.message import EmailMessage
from pathlib import Path

import httpx

from apps.core.api import ApiError
from apps.core.email_guard import _assert_safe_email

logger = logging.getLogger(__name__)
EMAIL_FROM_NAME = "Wild Hound Club"
RESEND_URL = "https://api.resend.com/emails"
outbox: list[dict] = []
_sent_keys: set = set()


def _backend() -> str:
    return os.environ.get("EMAIL_BACKEND", "console").strip().lower()


def _from() -> str:
    return f"{EMAIL_FROM_NAME} <{os.environ.get('EMAIL_FROM_ADDRESS', 'no-reply@localhost')}>"


def send_email(*, to: list[str], subject: str, html: str, idempotency_key: str | None = None,
               reply_to: str | None = None) -> str:
    """Send one email (html from a server-side template). Returns the provider id."""
    _assert_safe_email(subject, html)
    backend = _backend()
    if backend == "emergent":
        return _send_emergent(to, subject, html, idempotency_key, reply_to)
    if backend == "resend":
        return _send_resend(to, subject, html, idempotency_key, reply_to)
    if idempotency_key and idempotency_key in _sent_keys:
        return f"local-{idempotency_key}"
    msg = {"from": _from(), "to": to, "subject": subject, "html": html, "reply_to": reply_to, "key": idempotency_key}
    if backend == "memory":
        outbox.append(msg)
    elif backend == "smtp":
        m = EmailMessage()
        m["From"], m["To"], m["Subject"] = _from(), ", ".join(to), subject
        if reply_to:
            m["Reply-To"] = reply_to
        m.set_content("This email needs an HTML-capable mail client.")
        m.add_alternative(html, subtype="html")
        with smtplib.SMTP(os.environ.get("EMAIL_SMTP_HOST", "localhost"), int(os.environ.get("EMAIL_SMTP_PORT", "1025")),
                          timeout=10) as s:
            s.send_message(m)
    elif backend == "file":
        out = Path(os.environ.get("EMAIL_FILE_DIR") or Path(__file__).resolve().parents[2] / "var" / "emails")
        out.mkdir(parents=True, exist_ok=True)
        name = (idempotency_key or str(len(list(out.iterdir())))).replace("/", "_")
        (out / f"{name}.html").write_text(f"<!-- to: {', '.join(to)} | subject: {subject} -->\n{html}")
    else:
        logger.info("EMAIL (console) to=%s subject=%r key=%s\n%s", to, subject, idempotency_key, html)
    if idempotency_key:
        _sent_keys.add(idempotency_key)
    return f"local-{idempotency_key or len(outbox)}"


BILLING_CODES = ("insufficient_credits", "integration_disabled", "daily_limit_reached")


def _send_emergent(to, subject, html, idempotency_key, reply_to) -> str:
    """Emergent-managed email (the hosted app's existing sender; same request and error rules as FastAPI's emailer)."""
    key = os.environ.get("EMERGENT_EMAIL_KEY")
    if not key:
        raise ApiError(503, "Email is not configured yet")
    payload = {"to": to, "subject": subject, "html": html, "from_name": EMAIL_FROM_NAME}
    if reply_to:
        payload["contact_email"] = reply_to
    if idempotency_key:
        payload["idempotency_key"] = idempotency_key
    base = (os.environ.get("INTEGRATION_PROXY_URL") or "").strip() or "https://integrations.emergentagent.com"
    try:
        resp = httpx.post(f"{base.rstrip('/')}/api/v1/email/send", headers={"X-Email-Key": key}, json=payload, timeout=30)
    except httpx.HTTPError as exc:
        logger.error("Email send failed: network %s", exc.__class__.__name__)
        raise ApiError(502, "Failed to send email")
    if resp.status_code == 202:
        return resp.json().get("id", "")
    try:
        err = resp.json()
    except ValueError:
        err = {}
    if err.get("code") in BILLING_CODES:
        logger.warning("Email paused: %s: %s", err.get("code"), err.get("message", ""))
        raise ApiError(503, "Email is temporarily unavailable")
    if resp.status_code == 422:
        logger.warning("Email rejected: %s", err.get("error") or resp.text[:200])
        raise ApiError(422, "This email could not be sent")
    if resp.status_code == 429:
        raise ApiError(429, "Too many emails, try again in a few minutes")
    logger.error("Email send failed: %s %s", resp.status_code, resp.text[:200])
    raise ApiError(502, "Failed to send email")


def _send_resend(to, subject, html, idempotency_key, reply_to) -> str:
    key = os.environ.get("RESEND_API_KEY", "")
    if not key or not os.environ.get("EMAIL_FROM_ADDRESS"):
        raise ApiError(503, "Email is not configured yet")
    payload = {"from": _from(), "to": to, "subject": subject, "html": html}
    if reply_to:
        payload["reply_to"] = reply_to
    headers = {"Authorization": f"Bearer {key}", "User-Agent": "wild-hound-club"}
    if idempotency_key:
        headers["Idempotency-Key"] = idempotency_key[:256]
    try:
        resp = httpx.post(RESEND_URL, json=payload, headers=headers, timeout=30)
    except httpx.HTTPError as exc:
        logger.error("Email send failed: network %s", exc.__class__.__name__)
        raise ApiError(502, "Failed to send email")
    if 200 <= resp.status_code < 300:
        return resp.json().get("id", "")
    try:
        err = resp.json()
    except ValueError:
        err = {}
    if resp.status_code in (401, 403):
        logger.error("Resend rejected the API key or sending domain: %s", err.get("message", "")[:200])
        raise ApiError(503, "Email is temporarily unavailable")
    if resp.status_code == 422:
        logger.warning("Email rejected: %s", err.get("message", "")[:200])
        raise ApiError(422, "This email could not be sent")
    if resp.status_code == 429:
        raise ApiError(429, "Too many emails, try again in a few minutes")
    logger.error("Email send failed: %s %s", resp.status_code, str(err)[:200])
    raise ApiError(502, "Failed to send email")
