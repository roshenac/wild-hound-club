"""Apple App Store membership purchase verification and subscription notifications."""
import logging
import os
import uuid
from datetime import datetime, timezone

from django.db import transaction
from django.utils import timezone as django_timezone
from pydantic import BaseModel, Field

from apps.core.api import ApiError, api_path, endpoint
from apps.data.models import PaymentTransaction, User
from apps.commerce.payments import grant_membership, now, require_terms
from apps.core.admin_email import send_membership_active_email
from apps.accounts import members as member_service

logger = logging.getLogger(__name__)
PRODUCT_ID = "club.wildhoundclub.membership.monthly"


class AccountTokenOut(BaseModel):
    app_account_token: str


class VerifyPurchaseIn(BaseModel):
    signed_transaction_info: str = Field(min_length=100, max_length=20000)
    terms_version: str = Field(min_length=1, max_length=20)


def _verifier(environment=None):
    """Build Apple's verifier only when the operator has installed its public root certificates."""
    from appstoreserverlibrary.models.Environment import Environment
    from appstoreserverlibrary.signed_data_verifier import SignedDataVerifier

    paths = [item.strip() for item in os.environ.get("APPLE_ROOT_CERT_PATHS", "").split(",") if item.strip()]
    if not paths or any(not os.path.isfile(path) for path in paths):
        raise ApiError(503, "Apple purchase verification is not configured yet")
    roots = [open(path, "rb").read() for path in paths]
    env = environment or os.environ.get("APPLE_IAP_ENVIRONMENT", "Production").lower()
    chosen = Environment.SANDBOX if str(env).lower() == "sandbox" else Environment.PRODUCTION
    app_id = os.environ.get("APPLE_APP_ID")
    try:
        return SignedDataVerifier(roots, True, chosen, os.environ.get("APPLE_BUNDLE_ID", "club.wildhoundclub.ios"),
                                  int(app_id) if app_id else None)
    except Exception as exc:
        logger.error("Apple verifier configuration invalid: %s", type(exc).__name__)
        raise ApiError(503, "Apple purchase verification is not configured yet") from None


def _verified_transaction(signed_transaction_info):
    from appstoreserverlibrary.signed_data_verifier import VerificationException

    # StoreKit transactions are from the configured environment; verification cannot fall back to decoding only.
    environments = [os.environ.get("APPLE_IAP_ENVIRONMENT", "Production").lower()]
    if environments[0] == "auto":
        environments = ["Production", "Sandbox"]
    last_error = None
    for environment in environments:
        try:
            decoded = _verifier(environment).verify_and_decode_transaction(signed_transaction_info)
            return decoded
        except VerificationException as exc:
            last_error = exc
    logger.warning("Apple transaction verification failed: %s", type(last_error).__name__ if last_error else "unknown")
    raise ApiError(400, "Apple could not verify this membership purchase")


def _expiry(value):
    return datetime.fromtimestamp(value / 1000, timezone.utc) if value else None


def _apply_transaction(decoded, expected_user_id=None):
    """Apply a verified Apple transaction, idempotently, to the user identified by appAccountToken."""
    if decoded.bundleId != os.environ.get("APPLE_BUNDLE_ID", "club.wildhoundclub.ios") or decoded.productId != PRODUCT_ID:
        raise ApiError(400, "This Apple purchase is for a different app or product")
    app_token = decoded.appAccountToken
    try:
        token = app_token if isinstance(app_token, uuid.UUID) else uuid.UUID(str(app_token))
    except (ValueError, TypeError, AttributeError):
        raise ApiError(400, "This Apple purchase is not linked to a Wild Hound account")
    original_id = str(decoded.originalTransactionId or "")
    transaction_id = str(decoded.transactionId or "")
    if not original_id or not transaction_id:
        raise ApiError(400, "Apple’s transaction is missing membership details")
    if expected_user_id:
        member = User.objects.filter(apple_app_account_token=token, access_state="active",
                                     deletion_scheduled_for__isnull=True).first()
        if not member or member.user_id != expected_user_id:
            raise ApiError(403, "This Apple purchase is linked to another Wild Hound account")
    else:
        # Notifications only apply to the Apple subscription already linked to this member.
        # Ignore late notifications from an older Apple subscription after they switch to Stripe.
        member = User.objects.filter(apple_original_transaction_id=original_id, membership_provider="apple",
                                     access_state="active", deletion_scheduled_for__isnull=True).first()
        if not member:
            return None, transaction_id
    revoked = bool(decoded.revocationDate)
    renews_at = _expiry(decoded.expiresDate)
    active = not revoked and renews_at is not None and renews_at > django_timezone.now()

    with transaction.atomic():
        member = User.objects.select_for_update().get(pk=member.user_id)
        if (expected_user_id and member.membership_status in ("active", "past_due")
                and member.membership_provider != "apple"):
            raise ApiError(409, "You already have an active membership. Manage it with the service that bills you.")
        if (member.membership_provider == "apple" and member.apple_original_transaction_id == original_id
                and member.membership_renews_at and renews_at and member.membership_renews_at > renews_at):
            return member, transaction_id  # Older Apple notifications must not roll back a newer renewal.
        became_active = active and member.membership_status != "active"
        same_apple_subscription = member.membership_provider == "apple" and member.apple_original_transaction_id == original_id
        member.apple_original_transaction_id = original_id
        member.membership_provider = "apple"
        member.membership_status = "active" if active else "expired"
        member.membership_renews_at = renews_at
        if not same_apple_subscription:
            member.membership_cancels_at_period_end = False
        member.subscription_status = "active" if active else ("revoked" if revoked else "expired")
        member.save(update_fields=["apple_original_transaction_id", "membership_provider", "membership_status",
                                   "membership_renews_at", "membership_cancels_at_period_end", "subscription_status"])
        if became_active:
            transaction.on_commit(lambda: send_membership_active_email(member.user_id, "Apple"))
        paid_at = _expiry(decoded.purchaseDate) or now()
        amount = int(round(decoded.price / 10)) if decoded.price is not None else 1500
        PaymentTransaction.objects.get_or_create(
            session_id=f"apple-{transaction_id}",
            defaults={
                "user_id": member.user_id,
                "kind": "membership",
                "description": "Wild Hound Club Membership (Apple)",
                "amount_cents": amount,
                "amount_paid_cents": amount,
                "currency": (decoded.currency or "gbp").lower(),
                "status": "completed" if active else "expired",
                "payment_status": "paid" if not revoked else "refunded",
                "fulfilled": active,
                "fulfilled_at": now() if active else None,
                "paid_at": paid_at,
                "meta": {"provider": "apple", "product_id": PRODUCT_ID,
                         "original_transaction_id": original_id},
            },
        )
        if active:
            for dog in member_service.dogs_of(member.user_id):
                grant_membership(dog)
    return member, transaction_id


@endpoint("POST", access="member", status=200, response=AccountTokenOut)
def account_token(request):
    with transaction.atomic():
        member = User.objects.select_for_update().filter(pk=request.member["user_id"], access_state="active",
                                                         deletion_scheduled_for__isnull=True).first()
        if not member:
            raise ApiError(409, "Refresh your account before purchasing membership")
        if member.membership_status in ("active", "past_due") and member.membership_provider != "apple":
            raise ApiError(409, "You already have an active membership. Manage it with the service that bills you.")
        if not member.apple_app_account_token:
            member.apple_app_account_token = uuid.uuid4()
            member.save(update_fields=["apple_app_account_token"])
        return AccountTokenOut(app_account_token=str(member.apple_app_account_token))


@endpoint("POST", access="member", body=VerifyPurchaseIn, status=200)
def verify_purchase(request):
    require_terms(request.member, request.payload.terms_version)
    decoded = _verified_transaction(request.payload.signed_transaction_info)
    member, transaction_id = _apply_transaction(decoded, expected_user_id=request.member["user_id"])
    return {"status": member.membership_status, "transaction_id": transaction_id,
            "renews_at": member.membership_renews_at.isoformat() if member.membership_renews_at else None}


@endpoint("POST")
def server_notification(request):
    import json
    try:
        payload = json.loads(request.body)
        signed_payload = payload["signedPayload"]
        environment = os.environ.get("APPLE_IAP_ENVIRONMENT", "Production").lower()
        candidates = [environment] if environment != "auto" else ["production", "sandbox"]
        decoded = None
        last_error = None
        for candidate in candidates:
            try:
                decoded = _verifier(candidate).verify_and_decode_notification(signed_payload)
                break
            except Exception as exc:
                last_error = exc
        if decoded is None:
            raise last_error or ValueError("unverified Apple notification")
        transaction_info = decoded.data.signedTransactionInfo if decoded.data else None
        if transaction_info:
            from appstoreserverlibrary.models.Environment import Environment
            environment = "sandbox" if decoded.data.environment == Environment.SANDBOX else "production"
            transaction_data = _verifier(environment).verify_and_decode_transaction(transaction_info)
            member, _ = _apply_transaction(transaction_data)
            if not member:
                return {"received": True}
            renewal_info = decoded.data.signedRenewalInfo
            if renewal_info:
                renewal = _verifier(environment).verify_and_decode_renewal_info(renewal_info)
                if renewal.originalTransactionId == member.apple_original_transaction_id and renewal.autoRenewStatus is not None:
                    User.objects.filter(pk=member.pk, membership_provider="apple").update(
                        membership_cancels_at_period_end=(renewal.autoRenewStatus == 0))
    except ApiError:
        raise
    except Exception as exc:
        logger.warning("Apple server notification rejected: %s", type(exc).__name__)
        raise ApiError(400, "Invalid Apple server notification") from None
    return {"received": True}


urlpatterns = [
    api_path("payments/apple/account", account_token),
    api_path("payments/apple/verify", verify_purchase),
    api_path("payments/apple/notifications", server_notification),
]
