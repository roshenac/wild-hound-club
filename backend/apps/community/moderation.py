"""Keep reporting and moderation serialised on the same chat message."""
from django.db import transaction

from apps.accounts import members as m
from apps.core.api import ApiError
from apps.data.models import PackMessage, PodMessage, Report


def target(kind, group, message):
    if kind == "pack_message":
        return PackMessage.objects.filter(pack_id=group, id=message)
    if kind == "pod_message":
        return PodMessage.objects.filter(pod_id=group, id=message)
    return PodMessage.objects.none()


@transaction.atomic
def submit_report(request, kind, group, message):
    reason = request.payload.reason.strip()
    if len(reason) < 3:
        raise ApiError(422, "Please describe your concern in at least three characters.")
    if not m.is_uuid(message) or not target(kind, group, message).select_for_update().filter(is_deleted=False).first():
        raise ApiError(404, "Message not found")
    fields = dict(kind=kind, target_id=message, pod_id=group, reporter_id=request.member["user_id"], status="open")
    if not Report.objects.filter(**fields).exists():
        Report.objects.create(**fields, reason=reason)
    return {"ok": True}
