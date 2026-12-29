"""Admin-only Web Push subscription management."""
import hashlib
import json
import logging
import os
from urllib.parse import urlsplit

from pydantic import BaseModel, Field, field_validator

from apps.core.api import ApiError, api_path, endpoint
from apps.core.push import webpush_configured
from apps.data.models import PushSubscription

logger = logging.getLogger(__name__)


class PushKeys(BaseModel):
    p256dh: str = Field(min_length=20, max_length=200)
    auth: str = Field(min_length=10, max_length=100)


class PushSubscriptionIn(BaseModel):
    endpoint: str = Field(min_length=20, max_length=2048)
    keys: PushKeys

    @field_validator("endpoint")
    @classmethod
    def https_endpoint(cls, value: str) -> str:
        parsed = urlsplit(value)
        if parsed.scheme != "https" or not parsed.netloc or parsed.username or parsed.password:
            raise ValueError("Push endpoint must be a secure URL")
        host = (parsed.hostname or "").lower()
        allowed = (host == "fcm.googleapis.com" or host == "push.apple.com" or host.endswith(".push.apple.com")
                   or host.endswith(".push.services.mozilla.com") or host.endswith(".notify.windows.com"))
        if not allowed or parsed.port not in {None, 443}:
            raise ValueError("Push endpoint must use a supported notification service")
        return value


def _endpoint_hash(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


@endpoint("GET", access="admin")
def push_public_key(request):
    if not webpush_configured():
        raise ApiError(503, "Phone notifications are not configured yet")
    return {"public_key": os.environ["WH_WEBPUSH_PUBLIC_KEY"].strip()}


@endpoint("GET", access="admin")
def push_status(request):
    return {"configured": webpush_configured(),
            "subscribed": PushSubscription.objects.filter(user_id=request.member["user_id"]).exists()}


@endpoint("POST", access="admin", body=PushSubscriptionIn)
def subscribe_push(request):
    if not webpush_configured():
        raise ApiError(503, "Phone notifications are not configured yet")
    data = request.payload
    PushSubscription.objects.update_or_create(
        endpoint_hash=_endpoint_hash(data.endpoint),
        defaults={"user_id": request.member["user_id"], "endpoint": data.endpoint,
                  "keys": json.dumps(data.keys.model_dump())},
    )
    return {"enabled": True}


@endpoint("POST", access="admin", body=PushSubscriptionIn)
def unsubscribe_push(request):
    PushSubscription.objects.filter(user_id=request.member["user_id"],
                                     endpoint_hash=_endpoint_hash(request.payload.endpoint)).delete()
    return {"enabled": False}


@endpoint("POST", access="admin")
def test_push(request):
    if not webpush_configured():
        raise ApiError(503, "Phone notifications are not configured yet")
    record = PushSubscription.objects.filter(user_id=request.member["user_id"]).first()
    if not record:
        raise ApiError(404, "This phone has not enabled notifications")
    try:
        from pywebpush import WebPushException, webpush
    except ImportError:
        raise ApiError(503, "The server is missing its Web Push delivery package")
    try:
        webpush(subscription_info={"endpoint": record.endpoint, "keys": json.loads(record.keys)},
                data=json.dumps({"title": "Wild Hound Club test", "body": "Phone alerts are working.",
                                 "url": f"{os.environ.get('APP_URL', '').strip().rstrip('/')}/admin"}),
                vapid_private_key=os.environ["WH_WEBPUSH_PRIVATE_KEY"].strip(),
                vapid_claims={"sub": os.environ["WH_WEBPUSH_SUBJECT"].strip()}, ttl=300, timeout=5)
    except WebPushException as exc:
        if exc.response is not None and exc.response.status_code in {404, 410}:
            record.delete()
        logger.warning("Web Push test delivery failed (%s)", exc.__class__.__name__)
        raise ApiError(502, "The test alert could not be delivered. Check this phone's subscription and server VAPID keys.")
    return {"sent": True}


urlpatterns = [
    api_path("admin/push/status", push_status),
    api_path("admin/push/public-key", push_public_key),
    api_path("admin/push/subscribe", subscribe_push),
    api_path("admin/push/unsubscribe", unsubscribe_push),
    api_path("admin/push/test", test_push),
]
