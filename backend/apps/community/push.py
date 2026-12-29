"""Admin-only Web Push subscription management."""
import hashlib
import json
import os
from urllib.parse import urlsplit

from pydantic import BaseModel, Field, field_validator

from apps.core.api import ApiError, api_path, endpoint
from apps.core.push import webpush_configured
from apps.data.models import PushSubscription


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


urlpatterns = [
    api_path("admin/push/public-key", push_public_key),
    api_path("admin/push/subscribe", subscribe_push),
    api_path("admin/push/unsubscribe", unsubscribe_push),
]
