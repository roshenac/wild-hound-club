"""Record account operations with stable action names and internal identifiers only."""
import logging

from django.db import DatabaseError, transaction

from apps.data.models import AccountAccess

log = logging.getLogger(__name__)


def record(event, status, actor="", target=""):
    try:
        with transaction.atomic():
            AccountAccess.objects.create(actor=actor[:150], target=target[:150], event=event, status=status)
    except DatabaseError:
        # Don't make an already completed action look as if it failed.
        log.error("Security audit write failed for %s", event)


ACTIONS = {
    "/api/payments/confirmations": "account.confirmations",
    "/api/me/export": "account.export",
    "/api/me/export/archive": "account.archive",
    "/api/me/delete-request": "account.delete_request",
    "/api/me/restore": "account.restore",
    "/api/guide/emergency-plan": "emergency_plan",
    "/api/admin/members": "admin.members",
}


def audit_request(request, response):
    path = request.path.rstrip("/")
    action = ACTIONS.get(path)
    target = ""
    if path.startswith("/api/guide/medical-card/"):
        action = "medical_card"
    elif path.startswith("/api/admin/reports/") and request.resolver_match:
        target = request.resolver_match.kwargs.get("report_id", "")
        action = "moderation." + getattr(request, "moderation_action", "media" if "/media/" in path else "resolve")
    elif path.startswith("/api/admin/members/"):
        match = request.resolver_match
        if not match:
            return
        target = match.kwargs.get("user_id", "")
        suffix = path.rsplit("/", 1)[-1]
        if suffix not in ("dogs", "role", "manage"):
            return
        action = "admin." + getattr(request, "member_action", suffix)
    elif path == "/api/me" and request.method != "GET":
        action = "account.edit"
    if action:
        user = getattr(request, "user", None)
        actor = user.get_username() if user and user.is_authenticated else ""
        if actor:
            record(action + "." + request.method.lower(), response.status_code, actor, target or actor)
