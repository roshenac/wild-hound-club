"""Check every linked membership before removing access to the billing portal."""
import stripe
from django.utils import timezone

from apps.core.api import ApiError
from apps.data.models import PaymentTransaction

ENDED = {"canceled", "cancelled", "incomplete_expired"}
BLOCKED = "Manage or cancel membership in My Account, then wait until the subscription ends before deleting."
PENDING = "A membership checkout is still open or processing. Wait for it to expire or finish before deleting."


def require_settled(member):
    if (getattr(member, "membership_provider", "none") == "apple" and member.membership_status in ("active", "past_due")
            and member.membership_renews_at and member.membership_renews_at > timezone.now()):
        raise ApiError(409, "Cancel your Apple membership from iPhone Settings before deleting your account, then wait for it to end.")
    from apps.commerce.payments import stripe_ready
    subscriptions = set()
    if member.stripe_subscription_id:
        subscriptions.add(member.stripe_subscription_id)
    payments = PaymentTransaction.objects.filter(user_id=member.pk, kind="membership", admin_free=False)
    try:
        for payment in payments.exclude(payment_status="expired"):
            if payment.stripe_subscription_id:
                subscriptions.add(payment.stripe_subscription_id)
            elif payment.payment_status == "pending":
                stripe_ready()
                session = stripe.checkout.Session.retrieve(payment.session_id)
                if session.id != payment.session_id or session.status != "expired":
                    raise ApiError(409, PENDING)
            elif payment.payment_status != "failed":
                raise ApiError(409, "Contact the club to check your membership payment before deleting.")
        if not subscriptions and (member.subscription_status and member.subscription_status not in ENDED):
            raise ApiError(409, BLOCKED)
        if not subscriptions and member.stripe_customer_id and member.membership_status in ("active", "past_due"):
            raise ApiError(409, BLOCKED)
        for sid in subscriptions:
            if sid == member.stripe_subscription_id and member.subscription_status and member.subscription_status not in ENDED:
                raise ApiError(409, BLOCKED)
            stripe_ready()
            sub = stripe.Subscription.retrieve(sid)
            if sub.id != sid or sub.status not in ENDED:
                raise ApiError(409, BLOCKED)
    except stripe.StripeError:
        raise ApiError(503, "Unable to verify Stripe membership. Please try again later.") from None
