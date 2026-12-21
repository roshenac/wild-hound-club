"""In-app notifications (the bell) and member display names, shared by every feature (lib/notifications.py and
routers/pods.py notify/_first_name)."""
from apps.data.models import Notification


def notify(user_id: str, text: str, link: str = "") -> None:
    if user_id:
        Notification.objects.create(user_id=user_id, text=text, link=link)


def first_name(u) -> str:
    if not u:
        return "Member"
    return u.get("first_name") or (u.get("email", "").split("@")[0] or "Member")
