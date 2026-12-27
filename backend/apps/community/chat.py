"""Stage 4: pod chat (text, photos/videos), reporting a message, and the notification bell. Same rules and answers as
routers/pods.py: only a pod's active members (and admins, read-only for posting) see its chat and media."""
import logging
import uuid
from datetime import datetime, timezone

from django.http import HttpResponse

from apps.accounts import members as m
from apps.community.moderation import submit_report
from apps.core.api import ApiError, api_path, endpoint, row
from apps.core.notify import first_name
from apps.core.storage import APP_NAME, get_object, put_object
from apps.core.uploads import MAX_UPLOAD_BYTES, MEDIA_TYPES
from apps.community.pods import _require_my_membership, pod_for_member, users_by_id
from apps.data.models import File, Notification as NotificationRow, PodMessage as MessageRow
from models.pods import MessageIn, Notification, PodMessage, ReportIn

logger = logging.getLogger(__name__)


def message_view(docs: list[dict], me: dict) -> list[PodMessage]:
    users = users_by_id(d["user_id"] for d in docs)
    return [PodMessage(**d, author_name=first_name(users.get(d["user_id"])), is_me=d["user_id"] == me["user_id"]) for d in docs]


def _add_message(doc: dict) -> None:
    MessageRow.objects.create(id=doc["id"], pod_id=doc["pod_id"], user_id=doc["user_id"], text=doc["text"],
                              media_id=doc["media_id"], media_type=doc["media_type"], is_deleted=False,
                              created_at=doc["created_at"])


@endpoint("GET", access="member", response=list[PodMessage])
def list_messages(request, pod_id: str):
    pod_for_member(pod_id, request.member)
    newest = MessageRow.objects.filter(pod_id=pod_id, is_deleted=False).order_by("-created_at")[:200]
    return message_view([row(x) for x in reversed(list(newest))], request.member)  # newest 200, oldest first


@endpoint("POST", access="member", body=MessageIn, response=PodMessage, status=201)
def post_message(request, pod_id: str):
    me = request.member
    _require_my_membership(pod_id, me)
    doc = {"id": str(uuid.uuid4()), "pod_id": pod_id, "user_id": me["user_id"], "text": request.payload.text.strip(),
           "media_id": None, "media_type": None, "is_deleted": False, "created_at": datetime.now(timezone.utc)}
    _add_message(doc)
    return message_view([doc], me)[0]


@endpoint("POST", access="member", response=PodMessage, status=201, file="file")
def post_media(request, pod_id: str):
    me = request.member
    _require_my_membership(pod_id, me)
    upload = request.FILES["file"]
    name = upload.name or ""
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if ext not in MEDIA_TYPES:
        raise ApiError(415, "Please share an MP4, MOV or WEBM video, or a JPG/PNG/WEBP photo")
    data = upload.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise ApiError(413, "That file is too large (max 50 MB). Try a shorter clip.")
    if MEDIA_TYPES[ext].startswith("image/"):
        from apps.core.photos import clean_photo
        data, ext = clean_photo(data, ext)
    try:
        result = put_object(f"{APP_NAME}/pods/{pod_id}/{uuid.uuid4()}.{ext}", data, MEDIA_TYPES[ext])
    except Exception as exc:
        logger.error("pod media upload failed: %s", exc.__class__.__name__)
        raise ApiError(502, "Upload failed. Please try again shortly.")
    f = File.objects.create(owner_id=me["user_id"], pod_id=pod_id, storage_path=result["path"], original_filename=name,
                            content_type=MEDIA_TYPES[ext], size=result.get("size", len(data)))
    doc = {"id": str(uuid.uuid4()), "pod_id": pod_id, "user_id": me["user_id"],
           "text": request.POST.get("text", "").strip()[:2000], "media_id": f.id, "media_type": MEDIA_TYPES[ext],
           "is_deleted": False, "created_at": datetime.now(timezone.utc)}
    _add_message(doc)
    return message_view([doc], me)[0]


@endpoint("GET", access="member")
def get_media(request, pod_id: str, file_id: str):
    pod_for_member(pod_id, request.member)
    rec = File.objects.filter(id=file_id, pod_id=pod_id, is_deleted=False).first() if m.is_uuid(file_id) else None
    if rec is None or not MessageRow.objects.filter(pod_id=pod_id, media_id=rec.id, is_deleted=False).exists():
        raise ApiError(404, "File not found")
    try:
        data, _ = get_object(rec.storage_path)
    except Exception:
        raise ApiError(404, "File unavailable")
    resp = HttpResponse(data, content_type=rec.content_type)
    resp["Cache-Control"] = "private, no-store"
    return resp


@endpoint("POST", access="member", body=ReportIn, status=201)
def report_message(request, pod_id: str, message_id: str):
    me = request.member
    pod_for_member(pod_id, me)
    return submit_report(request, "pod_message", pod_id, message_id)


@endpoint("GET", access="member", response=list[Notification])
def list_notifications(request):
    return [Notification(**row(n)) for n in NotificationRow.objects.filter(user_id=request.member["user_id"])
            .order_by("-created_at")]


@endpoint("POST", access="member", status=204, bare_204=True)
def read_all(request):
    NotificationRow.objects.filter(user_id=request.member["user_id"], read=False).update(read=True)


urlpatterns = [
    api_path("pods/<str:pod_id>/messages", list_messages, post_message),
    api_path("pods/<str:pod_id>/messages/media", post_media),
    api_path("pods/<str:pod_id>/media/<str:file_id>", get_media),
    api_path("pods/<str:pod_id>/messages/<str:message_id>/report", report_message),
    api_path("notifications", list_notifications),
    api_path("notifications/read-all", read_all),
]
