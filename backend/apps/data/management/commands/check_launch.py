"""Local, read-only launch checks. No provider requests or credential output."""
import os
from datetime import timedelta
from urllib.parse import urlsplit

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from apps.commerce.payments import TERMS_VERSION
from apps.commerce.receipts import CONTRACTS
from apps.data.models import AuthentikIdentity, PaymentTransaction, User
from apps.data.private import verify_key


def https(name):
    try:
        url = urlsplit(os.getenv(name, ""))
        return bool(url.scheme == "https" and url.hostname and url.username is None and not url.fragment)
    except ValueError:
        return False


class Command(BaseCommand):
    help = "Check local settings, identity links and purchase email queue without contacting providers."

    def handle(self, *args, **options):
        failures = []

        def check(ok, name):
            self.stdout.write(("PASS  " if ok else "CHECK ") + name)
            if not ok:
                failures.append(name)

        check(https("APP_URL") and not settings.DEBUG and settings.SESSION_COOKIE_SECURE
              and settings.CSRF_COOKIE_SECURE, "Production origin and secure cookies")
        check(https("AUTHENTIK_DISCOVERY_URL") and https("AUTHENTIK_API_URL")
              and all(os.getenv(k, "").strip() for k in ("AUTHENTIK_CLIENT_ID", "AUTHENTIK_CLIENT_SECRET",
                       "AUTHENTIK_API_TOKEN", "AUTHENTIK_ENROLLMENT_FLOW")), "Authentik settings present")
        linked = AuthentikIdentity.objects.filter(user__is_active=True).values("user__username")
        admins = User.objects.filter(access_state="active", role="admin", deletion_scheduled_for=None)
        check(admins.filter(pk__in=linked).exists(), "At least one linked active admin")
        check(not os.getenv("ADMIN_AUTHENTIK_SUBJECT", "").strip(), "Initial admin provisioning disabled")
        check(os.getenv("STRIPE_SECRET_KEY", "").startswith("rk_live_")
              and os.getenv("STRIPE_WEBHOOK_SECRET", "").startswith("whsec_"), "Restricted live Stripe key and signing secret present")
        try:
            verify_key()
        except ImproperlyConfigured:
            check(False, "Member encryption key matches database")
        else:
            check(True, "Member encryption key matches database")
        check(settings.RECEIPTS_ENABLED, "Purchase email enabled")
        check(TERMS_VERSION in CONTRACTS and CONTRACTS[TERMS_VERSION].is_file(), "Current terms attachment present")
        unsent = PaymentTransaction.objects.filter(receipt_sent=None, payment_status="paid",
                  admin_free=False, refunded=False, user__isnull=False, meta__acceptance__email_confirmation=True)
        stuck = unsent.filter(receipt_due=None).count()
        late = unsent.filter(receipt_due__lt=timezone.now() - timedelta(minutes=10)).count()
        check(not (stuck or late), f"Purchase emails needing review ({stuck} stopped, {late} overdue)")
        self.stdout.write("Local checks only. Verify MFA, email ownership, application policies, provider permissions, backups and delivery separately.")
        if failures:
            raise CommandError(f"{len(failures)} check(s) require attention.")
