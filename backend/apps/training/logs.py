"""Stage 3: practice logs (training sessions) and their photos/videos. Same rules and answers as routers/training.py:
- Members see and change only their own logs; deletes are soft (the log stays for pod history, hidden everywhere).
- Logging pays LOG_POINTS once per dog per day, and the award follows the day's remaining sessions on edit/delete.
- Pod sessions stay with the pod's dog when edited."""
import logging
import uuid
from datetime import date
from typing import Optional

from django.http import HttpResponse
from pydantic import BaseModel, Field

from apps.accounts import members as m
from apps.core.api import ApiError, api_path, api_re_path, endpoint, row
from apps.core.notify import first_name
from apps.core.storage import APP_NAME, StorageError, get_object, put_object
from apps.data.models import File, PointsEntry, TrainingLog as LogRow
from apps.training.dog_views import own_dog
from apps.training.stages import _skill
from models.pods import LogMedia, PracticeLogIn, TrainingLog

logger = logging.getLogger(__name__)
LOG_POINTS = 2  # "Log Training Session": once per dog per day, so logging can't be farmed
MAX_VIDEO_BYTES = 50 * 1024 * 1024
MEDIA_TYPES = {"mp4": "video/mp4", "mov": "video/quicktime", "webm": "video/webm",
               "jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png", "webp": "image/webp"}
LOG_COLUMNS = ("dog_id", "skill_slug", "stage", "date", "duration_min", "outcome", "location", "notes", "dog_name")


class BulkIds(BaseModel):
    ids: list[str] = Field(max_length=200)


class LogQuery(BaseModel):
    dog_id: Optional[str] = None
    skill_slug: Optional[str] = None
    date_from: Optional[date] = Field(None, alias="from")
    date_to: Optional[date] = Field(None, alias="to")


# ---------- data helpers (lib/progress.py) ----------
def _with_media(logs) -> list[dict]:
    out = [{**row(x), "date": x.date.isoformat(), "media": []} for x in logs]
    by_id = {d["id"]: d for d in out}
    if by_id:
        for fid, log_id, ctype in File.objects.filter(log_id__in=list(by_id), is_deleted=False).order_by(
                "created_at").values_list("id", "log_id", "content_type"):
            by_id[log_id]["media"].append({"id": fid, "content_type": ctype})
    return out


def get_log(log_id: str, owner_id: Optional[str] = None) -> Optional[dict]:
    if not m.is_uuid(log_id):
        return None
    qs = LogRow.objects.filter(id=log_id, is_deleted=False)
    if owner_id is not None:
        qs = qs.filter(owner_id=owner_id)
    x = qs.first()
    return _with_media([x])[0] if x else None


def soft_delete_logs(owner_id: str, ids) -> list[tuple[str, str]]:
    """Soft-delete the caller's own logs; returns the (dog_id, day) pairs whose daily points need re-syncing."""
    ids = [i for i in set(ids) if m.is_uuid(i)]
    if not ids:
        return []
    qs = LogRow.objects.filter(id__in=ids, owner_id=owner_id, is_deleted=False)
    pairs = list(qs.values_list("id", "dog_id", "date"))
    LogRow.objects.filter(id__in=[p[0] for p in pairs], is_deleted=False).update(is_deleted=True)
    return [(dog_id, day.isoformat()) for _, dog_id, day in pairs]


def sync_log_points(dog_id: str, day) -> None:
    """Keep the daily logging award in step with the dog's sessions on that day (added on log, removed on delete)."""
    d = day if isinstance(day, date) else date.fromisoformat(str(day))
    key = f"log:{dog_id}:{d.isoformat()}"
    first = LogRow.objects.filter(dog_id=dog_id, date=d, is_deleted=False).values("owner_id").first()
    if first:
        PointsEntry.objects.bulk_create([PointsEntry(source_key=key, dog_id=dog_id, owner_id=first["owner_id"],
                                                     points=LOG_POINTS, reason="Logged a training session")],
                                        ignore_conflicts=True)
    else:
        PointsEntry.objects.filter(source_key=key).delete()


def _validate_log(body: PracticeLogIn, member: dict) -> dict:
    dog = own_dog(body.dog_id, {**member, "role": "member"})
    if body.skill_slug:
        skill = _skill(body.skill_slug)
        if body.stage and body.stage not in {s["number"] for s in skill["stages"]}:
            raise ApiError(400, "Unknown level")
    elif body.stage:
        raise ApiError(400, "Choose a skill for this level")
    return dog


# ---------- endpoints ----------
@endpoint("GET", access="member", response=list[TrainingLog], query=LogQuery)
def list_logs(request):
    q = request.params
    qs = LogRow.objects.filter(owner_id=request.member["user_id"], is_deleted=False)
    if q.dog_id:
        if not m.is_uuid(q.dog_id):
            return []
        qs = qs.filter(dog_id=q.dog_id)
    if q.skill_slug:
        qs = qs.filter(skill_slug_id=q.skill_slug)
    if q.date_from is not None:
        qs = qs.filter(date__gte=q.date_from)
    if q.date_to is not None:
        qs = qs.filter(date__lte=q.date_to)
    return [TrainingLog(**d) for d in _with_media(qs.order_by("-date", "-created_at")[:2000])]


@endpoint("POST", access="member", body=PracticeLogIn, response=TrainingLog, status=201)
def create_log(request):
    body, me = request.payload, request.member
    dog = _validate_log(body, me)
    log = TrainingLog(owner_id=me["user_id"], owner_name=first_name(me), dog_name=dog["name"], **body.model_dump())
    LogRow.objects.create(id=log.id, owner_id=log.owner_id, owner_name=log.owner_name, dog_id=log.dog_id,
                          dog_name=log.dog_name, skill_slug_id=log.skill_slug, stage=log.stage, date=log.date,
                          duration_min=log.duration_min, outcome=log.outcome, location=log.location, notes=log.notes,
                          created_at=log.created_at)
    sync_log_points(dog["id"], body.date.isoformat())
    return log


@endpoint("PUT", access="member", body=PracticeLogIn, response=TrainingLog)
def update_log(request, log_id: str):
    body, me = request.payload, request.member
    doc = get_log(log_id, owner_id=me["user_id"])
    if not doc:
        raise ApiError(404, "Log not found")
    dog = _validate_log(body, me)
    changes = {**body.model_dump(), "date": body.date.isoformat(), "dog_name": dog["name"]}
    if doc.get("pod_id"):
        changes["dog_id"] = doc["dog_id"]  # pod sessions stay with the pod's dog
        changes["dog_name"] = doc.get("dog_name", "")
    values = {("skill_slug_id" if k == "skill_slug" else k): changes[k] for k in LOG_COLUMNS}
    values["date"] = date.fromisoformat(values["date"])
    LogRow.objects.filter(id=log_id).update(**values)
    for dog_id, day in {(doc["dog_id"], doc["date"]), (changes["dog_id"], changes["date"])}:
        sync_log_points(dog_id, day)
    return TrainingLog(**{**doc, **changes})


@endpoint("DELETE", access="member", status=204, bare_204=True)
def delete_log(request, log_id: str):
    done = soft_delete_logs(request.member["user_id"], [log_id])
    if not done:
        raise ApiError(404, "Session not found")
    sync_log_points(*done[0])


@endpoint("POST", access="member", body=BulkIds, status=204, bare_204=True)
def bulk_delete(request, log_id: str = "bulk-delete"):
    for dog_id, day in set(soft_delete_logs(request.member["user_id"], request.payload.ids)):
        sync_log_points(dog_id, day)


@endpoint("POST", access="member", response=TrainingLog, file="file")
def add_log_media(request, log_id: str):
    me = request.member
    doc = get_log(log_id, owner_id=me["user_id"])
    if not doc:
        raise ApiError(404, "Log not found")
    if len(doc.get("media", [])) >= 6:
        raise ApiError(400, "Up to 6 photos or videos per log")
    upload = request.FILES["file"]
    name = upload.name or ""
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if ext not in MEDIA_TYPES:
        raise ApiError(415, "Please add an MP4, MOV or WEBM video, or a JPG/PNG/WEBP photo")
    data = upload.read(MAX_VIDEO_BYTES + 1)
    if len(data) > MAX_VIDEO_BYTES:
        raise ApiError(413, "That file is too large (max 50 MB)")
    if MEDIA_TYPES[ext].startswith("image/"):
        from apps.core.photos import clean_photo
        data, ext = clean_photo(data, ext)
    try:
        result = put_object(f"{APP_NAME}/logs/{me['user_id']}/{uuid.uuid4()}.{ext}", data, MEDIA_TYPES[ext])
    except Exception as exc:
        logger.error("log media upload failed: %s", exc.__class__.__name__)
        raise ApiError(502, "Upload failed. Please try again shortly.")
    f = File.objects.create(owner_id=me["user_id"], log_id=log_id, storage_path=result["path"], original_filename=name,
                            content_type=MEDIA_TYPES[ext], size=result.get("size", len(data)))
    media = doc.get("media", []) + [LogMedia(id=f.id, content_type=MEDIA_TYPES[ext]).model_dump()]
    return TrainingLog(**{**doc, "media": media})


@endpoint("GET", access="member")
def get_log_media(request, log_id: str, file_id: str):
    me = request.member
    if not get_log(log_id, owner_id=None if me["role"] == "admin" else me["user_id"]):
        raise ApiError(404, "Log not found")
    rec = File.objects.filter(id=file_id, log_id=log_id, is_deleted=False).first() if m.is_uuid(file_id) else None
    if rec is None:
        raise ApiError(404, "File not found")
    try:
        data, _ = get_object(rec.storage_path)
    except (StorageError, Exception):
        raise ApiError(404, "File unavailable")
    resp = HttpResponse(data, content_type=rec.content_type)
    resp["Cache-Control"] = "private, no-store"
    return resp


urlpatterns = [
    api_path("training-logs", list_logs, create_log),
    # FastAPI matches /training-logs/bulk-delete against /training-logs/{log_id} too: PUT and DELETE there are a
    # normal (not found) log update/delete, so the same three methods are served here.
    api_re_path("training-logs/(?P<log_id>bulk-delete)", bulk_delete, update_log, delete_log),
    api_path("training-logs/<str:log_id>", update_log, delete_log),
    api_path("training-logs/<str:log_id>/media", add_log_media),
    api_path("training-logs/<str:log_id>/media/<str:file_id>", get_log_media),
]
