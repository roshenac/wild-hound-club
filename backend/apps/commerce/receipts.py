"""Deliver paid checkout receipts independently of fulfilment and browser redirects."""
import logging
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.core.mail import EmailMessage
from django.core.validators import validate_email
from django.db import transaction
from django.utils import timezone

from apps.commerce.payments import purchase_copy
from apps.core.api import row
from apps.data.models import PaymentTransaction

logger = logging.getLogger(__name__)
CONTRACTS = {
    "2026-12-23.1": Path(__file__).with_name("contracts") / "2026-12-23.1.txt",
    "2026-12-27.1": Path(__file__).with_name("contracts") / "2026-12-27.1.txt",
    "2026-12-28.1": Path(__file__).with_name("contracts") / "2026-12-28.1.txt",
    "2026-12-29.1": Path(__file__).with_name("contracts") / "2026-12-29.1.txt",
}
DELAYS = (1, 5, 15, 60, 180, 360, 720)


def _send(payment):
    info = payment.meta["acceptance"]
    recipient = payment.user.email
    validate_email(recipient)
    confirmation = purchase_copy(row(payment))
    if not confirmation:
        raise ValueError("Missing purchase confirmation")
    version = info["terms_version"]
    terms = CONTRACTS[version].read_text(encoding="utf-8")
    message = EmailMessage(
        subject="Your Wild Hound Club purchase confirmation",
        body="Thank you for your purchase. Please keep this confirmation and the attached terms.\n\n" + confirmation,
        from_email=settings.DEFAULT_FROM_EMAIL, to=[recipient], reply_to=[info["contact"]],
        headers={"Message-ID": f"<whc-order-{payment.pk}@{settings.DEFAULT_FROM_EMAIL.split('@')[-1]}>"},
    )
    message.attach(f"Wild-Hound-Club-terms-{version}.txt", terms, "text/plain")
    if message.send(fail_silently=False) != 1:
        raise RuntimeError("Mail was not accepted")


@transaction.atomic
def _deliver_one():
    # Lock only this payment. Other workers can service the rest of the queue.
    item = (PaymentTransaction.objects.select_for_update(skip_locked=True, of=("self",))
            .filter(receipt_due__lte=timezone.now(), receipt_sent=None, admin_free=False,
                    payment_status="paid", paid_at__isnull=False,
                    meta__acceptance__email_confirmation=True)
            .order_by("receipt_due", "pk").first())
    if not item:
        return None
    item.receipt_due = None
    outcome = "skipped"
    if item.user_id and not item.refunded:
        item.receipt_attempts += 1
        try:
            _send(item)
        except Exception as error:
            # SMTP exceptions can include email addresses, credentials or message contents.
            outcome = "exhausted"
            if item.receipt_attempts <= len(DELAYS):
                item.receipt_due = timezone.now() + timedelta(minutes=DELAYS[item.receipt_attempts - 1])
                outcome = "retry"
            logger.warning("Receipt %s payment=%s attempt=%d error=%s", outcome, item.pk,
                           item.receipt_attempts, type(error).__name__)
        else:
            item.receipt_sent = timezone.now()
            outcome = "sent"
    item.save(update_fields=["receipt_attempts", "receipt_sent", "receipt_due"])
    return outcome


def deliver_batch(limit=20):
    totals = dict(sent=0, retry=0, exhausted=0, skipped=0)
    if settings.RECEIPTS_ENABLED:
        for _ in range(limit):
            result = _deliver_one()
            if not result:
                break
            totals[result] += 1
    return totals
