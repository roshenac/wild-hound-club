"""Email notifications for new member registration requests."""
import os

from apps.core.admin_email import send_admin_email


def send_registration_request_email(first_name: str, last_name: str, applicant_email: str) -> None:
    """Notify configured administrators about a newly submitted request."""
    base_url = os.environ.get("APP_URL", "https://wildhound.club").strip().rstrip("/")
    full_name = " ".join(part for part in (first_name.strip(), last_name.strip()) if part)
    body = (
        "A new Wild Hound Club registration request is waiting for review.\n\n"
        f"Name: {full_name or 'Not provided'}\n"
        f"Email: {applicant_email}\n\n"
        f"Review requests in the admin dashboard: {base_url}/admin"
    )
    send_admin_email("New Wild Hound Club registration request", body)
