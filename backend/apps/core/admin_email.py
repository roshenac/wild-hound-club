"""Best-effort email notifications for Wild Hound administrators."""
import logging
import os

from django.conf import settings
from django.core.mail import EmailMessage

from apps.data.models import User

logger = logging.getLogger(__name__)


def send_admin_email(subject: str, body: str) -> None:
    """Send an admin alert using the existing SMTP configuration and recipients."""
    if not (getattr(settings, "RECEIPTS_ENABLED", False)
            or getattr(settings, "AUTHENTIK_INVITATION_EMAIL_ENABLED", False)):
        return

    recipients = {}
    for address in os.environ.get("ADMIN_EMAIL", "").split(","):
        address = address.strip()
        if address:
            recipients.setdefault(address.casefold(), address)
    for address in User.objects.filter(role="admin").exclude(email="").values_list("email", flat=True):
        address = address.strip()
        if address:
            recipients.setdefault(address.casefold(), address)
    if not recipients:
        logger.warning("Admin notification email skipped because no recipients are configured")
        return

    try:
        EmailMessage(
            subject=subject,
            body=body,
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=sorted(recipients.values(), key=str.casefold),
        ).send(fail_silently=False)
    except Exception as exc:
        # Never log recipient addresses, message bodies, or SMTP details.
        logger.warning("Admin notification email delivery failed (%s)", exc.__class__.__name__)


def send_membership_active_email(user_id: str, provider: str) -> None:
    member = User.objects.filter(user_id=user_id).values("first_name", "last_name", "email").first()
    if not member:
        return
    name = " ".join(part for part in (member["first_name"].strip(), member["last_name"].strip()) if part)
    send_admin_email(
        "Wild Hound Club membership active",
        "A member's Wild Hound Club membership has become active.\n\n"
        f"Name: {name or 'Not provided'}\n"
        f"Email: {member['email'] or 'Not provided'}\n"
        f"Billing provider: {provider}\n",
    )
