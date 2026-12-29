"""Web Push delivery for administrator notifications."""
import json
import logging
import os

from apps.data.models import PushSubscription

logger = logging.getLogger(__name__)


def webpush_configured() -> bool:
    return bool(os.environ.get("WH_WEBPUSH_PUBLIC_KEY", "").strip()
                and os.environ.get("WH_WEBPUSH_PRIVATE_KEY", "").strip()
                and os.environ.get("WH_WEBPUSH_SUBJECT", "").strip())


def send_registration_request_notification() -> None:
    """Send a generic, privacy-safe notification to subscribed administrators."""
    if not webpush_configured():
        return
    try:
        from pywebpush import WebPushException, webpush
    except ImportError:
        logger.error("Web Push is configured but pywebpush is unavailable")
        return

    payload = json.dumps({
        "title": "New registration request",
        "body": "A new member registration is waiting for review.",
        "url": f"{os.environ.get('APP_URL', '').strip().rstrip('/')}/admin",
    })
    for record in PushSubscription.objects.select_related("user").filter(user__role="admin").iterator():
        try:
            subscription = {"endpoint": record.endpoint, "keys": json.loads(record.keys)}
            webpush(
                subscription_info=subscription,
                data=payload,
                vapid_private_key=os.environ["WH_WEBPUSH_PRIVATE_KEY"].strip(),
                vapid_claims={"sub": os.environ["WH_WEBPUSH_SUBJECT"].strip()},
                ttl=3600,
                timeout=5,
            )
        except WebPushException as exc:
            if exc.response is not None and exc.response.status_code in {404, 410}:
                record.delete()
            else:
                logger.warning("Web Push delivery failed for an administrator subscription (%s)",
                               exc.__class__.__name__)
        except (ValueError, KeyError, OSError) as exc:
            logger.warning("Web Push subscription could not be used (%s)", exc.__class__.__name__)
