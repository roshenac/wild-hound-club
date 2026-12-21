"""Financial record retention: payments and shop orders are kept as financial records; personal details in them are
anonymised once the six-year review point has passed (see memory/django_migration/RETENTION.md).

- The period counts from the later of the purchase and any refund.
- A legal hold (dispute, legal claim, accountant's request...) stops anonymisation for that payment and its order:
  `python manage.py retention_hold <stripe session id> --reason "chargeback dispute"` (`--release` to lift it).
  Holds live in the payment record's existing meta field (no schema change).
- Kept after anonymisation: amounts, currency, dates, status, refund facts, Stripe payment/subscription ids (needed to
  reconcile with Stripe and the accounts), product lines.
- Removed: the member and dog links, the Stripe customer id, the dog's name in booking descriptions, and the order's
  customer name, email, delivery address and note.
"""
from datetime import timedelta

from django.db.models import Q
from django.utils import timezone

from apps.data.models import PaymentTransaction, ShopOrder

RETENTION_YEARS = 6


def cutoff(now=None):
    return (now or timezone.now()) - timedelta(days=round(365.25 * RETENTION_YEARS))


def held_sessions() -> set:
    return set(PaymentTransaction.objects.filter(meta__has_key="retention_hold").values_list("session_id", flat=True))


def _due(model, before):
    return model.objects.filter(Q(created_at__lt=before), Q(refunded_at__isnull=True) | Q(refunded_at__lt=before))


def anonymise_financial(now=None) -> dict:
    now = now or timezone.now()
    before, held = cutoff(now), held_sessions()
    payments = 0
    for p in _due(PaymentTransaction, before).exclude(session_id__in=held).exclude(meta__has_key="anonymised_at").iterator():
        if p.kind != "shop" and " for " in p.description:
            p.description = p.description.rsplit(" for ", 1)[0]  # "Recall assessment for Bella" -> "Recall assessment"
        p.user_id = p.dog_id = p.booking_id = p.stripe_customer_id = None
        p.meta = {**(p.meta or {}), "anonymised_at": now.isoformat()}
        p.save(update_fields=["description", "user", "dog", "booking", "stripe_customer_id", "meta"])
        payments += 1
    orders = _due(ShopOrder, before).exclude(session_id__in=held).exclude(
        user__isnull=True, customer_name="", customer_email="", address="", note="") \
        .update(user=None, customer_name="", customer_email="", address="", note="")
    return {"payments_anonymised": payments, "orders_anonymised": orders, "on_hold": len(held)}


def set_hold(session_id: str, reason: str = "", release: bool = False) -> bool:
    p = PaymentTransaction.objects.filter(session_id=session_id).first()
    if p is None:
        return False
    meta = dict(p.meta or {})
    if release:
        meta.pop("retention_hold", None)
    else:
        meta["retention_hold"] = {"reason": reason, "since": timezone.now().isoformat()}
    PaymentTransaction.objects.filter(pk=p.pk).update(meta=meta)
    return True
