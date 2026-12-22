"""One-time in-app welcome notification for new members (first sign-in)."""
import threading
from django.db import close_old_connections, transaction

from apps.core.notify import notify
from apps.data.models import User

def send_welcome(uid: str) -> None:
    # claim first (atomic flag flip) so concurrent first requests never double-send
    if not User.objects.filter(user_id=uid, welcome_sent=False).update(welcome_sent=True):
        return
    if not User.objects.filter(user_id=uid).exists():
        return
    notify(uid, "Welcome to Wild Hound Club! Add your dog, start your first training skill, and explore the club.", "/welcome")


def _run(uid: str) -> None:
    try:
        send_welcome(uid)
    finally:
        close_old_connections()


def queue_welcome(uid: str) -> None:
    """After the current transaction commits, send in the background (a Celery task from Stage 6)."""
    transaction.on_commit(lambda: threading.Thread(target=_run, args=(uid,), daemon=True).start())
