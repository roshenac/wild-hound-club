"""Email notifications for new member registration requests."""
import logging
import os

from django.conf import settings
from django.core.mail import EmailMessage

from apps.data.models import User

logger = logging.getLogger(__name__)


def send_registration_request_email(first_name: str, last_name: str, applicant_email: str) -> None:
    """Notify configured administrators without making request submission depend on SMTP."""
    mail_enabled = (getattr(settings, "RECEIPTS_ENABLED", False)
                    or getattr(settings, "AUTHENTIK_INVITATION_EMAIL_ENABLED", False))
    if not mail_enabled:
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
        return

    base_url = os.environ.get("APP_URL", "https://wildhound.club").strip().rstrip("/")
    full_name = " ".join(part for part in (first_name.strip(), last_name.strip()) if part)
    body = (
        "A new Wild Hound Club registration request is waiting for review.\n\n"
        f"Name: {full_name or 'Not provided'}\n"
        f"Email: {applicant_email}\n\n"
        f"Review requests in the admin dashboard: {base_url}/admin"
    )
    try:
        EmailMessage(
            subject="New Wild Hound Club registration request",
            body=body,
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=sorted(recipients.values(), key=str.casefold),
        ).send(fail_silently=False)
    except Exception as exc:
        # Avoid logging applicant addresses or SMTP details in server logs.
        logger.warning("Registration request email delivery failed (%s)", exc.__class__.__name__)
