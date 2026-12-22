"""In-app booking and shop-order notifications."""
import logging

from apps.core.notify import notify
from apps.data.models import User


logger = logging.getLogger(__name__)
LABEL = {"walk": "hill walk", "assessment": "assessment"}


def _user(uid) -> dict:
    return User.objects.filter(user_id=uid).values("email", "first_name").first() or {}


def send_booking_confirmation(kind: str, booking: dict, ev: dict, dog: dict) -> None:
    try:
        user = _user(booking["owner_id"])
        if not user:
            return
        notify(booking["owner_id"], f"{dog.get('name', 'Your dog')} is booked on {ev.get('title', 'your ' + LABEL[kind])}.", "/booking")
    except Exception as exc:
        logger.error("booking notification failed for %s: %s", booking.get("id"), exc)


def send_order_confirmation(order: dict) -> None:
    try:
        user = _user(order["user_id"])
        if not user:
            logger.warning("order %s has no linked member; no confirmation notification created", order.get("id"))
            return
        notify(order["user_id"], "Your Wild Hound Club order has been confirmed.", "/shop/orders")
    except Exception as exc:
        logger.error("order confirmation notification failed for %s: %s", order.get("id"), exc)
