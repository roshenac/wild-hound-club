"""Stage 4: pack walk planner (propose, respond, cancel, calendar file) and pack photos. Same rules and answers as
routers/community.py: only members of an approved pack see or use its walks and photos."""
import logging
import uuid
from datetime import datetime, timedelta, timezone

from django.db import transaction
from django.http import HttpResponse
from django.utils import timezone as djtz
from pydantic import BaseModel, Field, ValidationError

from apps.accounts import members as m
from apps.community.packs import member_pack
from apps.core.api import ApiError, RequestInvalid, _errors, api_path, endpoint, row
from apps.core.notify import notify
from apps.core.storage import APP_NAME, get_object, put_object
from apps.data.models import (Adventure, PackMessage as MessageRow, PackMessagePhoto, PackWalk as WalkRow,
                              PackWalkResponse, User)
from models.community import PackMessage, PackWalk, PackWalkIn, RespondIn, WalkReply

logger = logging.getLogger(__name__)
PHOTO_TYPES = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp", "image/heic": "heic"}
MAX_PHOTO = 10 * 1024 * 1024


def now() -> datetime:
    return datetime.now(timezone.utc)


# ---------- data helpers (lib/packs_repo.py) ----------
def with_responses(walks) -> list[dict]:
    out = [{**row(w), "responses": {}} for w in walks]
    by_id = {w["id"]: w for w in out}
    if by_id:
        for r in PackWalkResponse.objects.filter(walk_id__in=list(by_id)).order_by("updated_at"):
            by_id[r.walk_id]["responses"][r.user_id] = r.response
    return out


def get_walk(walk_id: str, pack_id: str):
    if not m.is_uuid(walk_id):
        return None
    x = WalkRow.objects.filter(id=walk_id, pack_id=pack_id, cancelled=False).first()
    return with_responses([x])[0] if x else None


def get_adventure(adv_id, active_only: bool = False):
    if not adv_id or not m.is_uuid(adv_id):
        return None
    qs = Adventure.objects.filter(id=adv_id, is_deleted=False)
    if active_only:
        qs = qs.filter(active=True)
    return qs.values("id", "title", "lat", "lng").first()


def walk_out(w: dict, me: dict) -> PackWalk:
    ids = list({w["created_by"], *w.get("responses", {}).keys()})
    names = {u["user_id"]: u.get("first_name") or "Member" for u in User.objects.filter(user_id__in=ids).values("user_id", "first_name")}
    adv = get_adventure(w.get("adventure_id"))
    resp = w.get("responses", {})
    return PackWalk(**{k: w[k] for k in ("id", "pack_id", "title", "start_at", "meeting_point", "adventure_id", "note", "created_by", "cancelled")},
                    adventure_title=(adv or {}).get("title", ""), adventure_lat=(adv or {}).get("lat"), adventure_lng=(adv or {}).get("lng"),
                    created_by_name=names.get(w["created_by"], "Member"), is_mine=w["created_by"] == me["user_id"],
                    my_response=resp.get(me["user_id"]),
                    replies=[WalkReply(user_id=u, first_name=names.get(u, "Member"), response=r) for u, r in resp.items()])


# ---------- walks ----------
@endpoint("GET", access="member", response=list[PackWalk])
def pack_walks(request, pack_id: str):
    me = request.member
    member_pack(pack_id, me)
    qs = WalkRow.objects.filter(pack_id=pack_id, cancelled=False, start_at__gte=now() - timedelta(hours=6)).order_by("start_at")[:50]
    return [walk_out(d, me) for d in with_responses(qs)]


@endpoint("POST", access="member", body=PackWalkIn, response=PackWalk, status=201)
def propose_walk(request, pack_id: str):
    me, body = request.member, request.payload
    pack = member_pack(pack_id, me)
    if body.start_at <= now():
        raise ApiError(422, "Pick a time in the future")
    if body.adventure_id and not get_adventure(body.adventure_id, active_only=True):
        raise ApiError(422, "That adventure isn't available")
    doc = {"id": str(uuid.uuid4()), "pack_id": pack_id, **body.model_dump(), "title": body.title.strip(),
           "meeting_point": body.meeting_point.strip(), "note": body.note.strip(), "created_by": me["user_id"],
           "responses": {me["user_id"]: "in"}, "cancelled": False, "created_at": now()}
    with transaction.atomic():
        WalkRow.objects.create(id=doc["id"], pack_id=pack_id, title=doc["title"], start_at=doc["start_at"],
                               meeting_point=doc["meeting_point"], adventure_id=doc["adventure_id"], note=doc["note"],
                               created_by_id=me["user_id"], cancelled=False, created_at=doc["created_at"])
        PackWalkResponse.objects.create(walk_id=doc["id"], user_id=me["user_id"], response="in")
    when = body.start_at.strftime("%a %d %b, %H:%M")
    for uid in pack["member_ids"]:
        if uid != me["user_id"]:
            notify(uid, f"{me.get('first_name') or 'A pack member'} suggested a walk: {doc['title']} ({when}). Are you in?",
                   "/connect/pack")
    return walk_out(doc, me)


@endpoint("POST", access="member", body=RespondIn, response=PackWalk)
def respond_walk(request, pack_id: str, walk_id: str):
    me = request.member
    member_pack(pack_id, me)
    if not get_walk(walk_id, pack_id):
        raise ApiError(404, "Walk not found")
    PackWalkResponse.objects.update_or_create(walk_id=walk_id, user_id=me["user_id"],
                                              defaults={"response": request.payload.response, "updated_at": djtz.now()})
    return walk_out(get_walk(walk_id, pack_id), me)


@endpoint("POST", access="member", status=204)
def cancel_walk(request, pack_id: str, walk_id: str):
    me = request.member
    member_pack(pack_id, me)
    if not (m.is_uuid(walk_id) and WalkRow.objects.filter(id=walk_id, pack_id=pack_id, created_by_id=me["user_id"])
            .update(cancelled=True)):
        raise ApiError(404, "Walk not found")


# ---------- photos ----------
class PhotoForm(BaseModel):
    text: str = Field("", max_length=1000)
    walk_id: str = ""


@endpoint("POST", access="member", response=PackMessage, status=201)
def post_photos(request, pack_id: str):
    me = request.member
    files = request.FILES.getlist("files")
    errors = [] if files else [{"type": "missing", "loc": ["body", "files"], "msg": "Field required", "input": None}]
    form = None
    try:
        form = PhotoForm(**{k: request.POST[k] for k in ("text", "walk_id") if k in request.POST})
    except ValidationError as e:
        errors += _errors(e, ("body",))
    if errors:
        raise RequestInvalid(errors)
    member_pack(pack_id, me)  # after the form check, as FastAPI validates the form before the handler runs
    if not 1 <= len(files) <= 4:
        raise ApiError(422, "Share between 1 and 4 photos at a time")
    walk_title = ""
    if form.walk_id:
        w = get_walk(form.walk_id, pack_id)
        if not w:
            raise ApiError(422, "That walk isn't in this pack")
        walk_title = w["title"]
    from apps.core.photos import clean_photo
    from apps.core.storage import IMAGE_TYPES
    photos = []
    validated = []
    for f in files:
        ext = PHOTO_TYPES.get(f.content_type or "")
        if not ext:
            raise ApiError(422, "Photos must be JPG, PNG, WebP or HEIC")
        data = f.read(MAX_PHOTO + 1)
        if len(data) > MAX_PHOTO:
            raise ApiError(413, "Each photo must be 10 MB or smaller")
        validated.append(clean_photo(data, ext, limit=MAX_PHOTO))
    for data, ext in validated:
        pid = str(uuid.uuid4())
        path = f"{APP_NAME}/packs/{pack_id}/{pid}.{ext}"
        try:
            put_object(path, data, IMAGE_TYPES[ext])
        except Exception as exc:
            logger.error("pack photo upload failed: %s", exc.__class__.__name__)
            raise ApiError(502, "Upload failed. Please try again.")
        photos.append({"id": pid, "path": path, "content_type": IMAGE_TYPES[ext]})
    doc = {"id": str(uuid.uuid4()), "pack_id": pack_id, "user_id": me["user_id"], "text": form.text.strip(),
           "walk_title": walk_title, "is_deleted": False, "created_at": now()}
    with transaction.atomic():
        MessageRow.objects.create(**doc)
        PackMessagePhoto.objects.bulk_create([PackMessagePhoto(id=p["id"], message_id=doc["id"], path=p["path"],
                                                               content_type=p["content_type"], position=i)
                                              for i, p in enumerate(photos)])
    return PackMessage(**doc, photo_ids=[p["id"] for p in photos], author_name=me.get("first_name") or "Member", is_me=True)


@endpoint("GET", access="member")
def get_photo(request, pack_id: str, photo_id: str):
    member_pack(pack_id, request.member)
    photo = (PackMessagePhoto.objects.filter(id=photo_id, message__pack_id=pack_id, message__is_deleted=False).first()
             if m.is_uuid(photo_id) else None)
    if not photo:
        raise ApiError(404, "Photo not found")
    try:
        data, _ = get_object(photo.path)
    except Exception:
        raise ApiError(502, "Photo unavailable right now")
    return HttpResponse(data, content_type=photo.content_type)


# ---------- calendar ----------
def ics_text(v: str) -> str:
    return v.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


@endpoint("GET", access="member")
def walk_calendar(request, pack_id: str, walk_id: str):
    pack = member_pack(pack_id, request.member)
    w = get_walk(walk_id, pack_id)
    if not w:
        raise ApiError(404, "Walk not found")
    start = w["start_at"].astimezone(timezone.utc)
    fmt = "%Y%m%dT%H%M%SZ"
    desc = f"{pack['name']} pack walk via Wild Hound Club." + (f" {w['note']}" if w.get("note") else "")
    ics = "\r\n".join([
        "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Wild Hound Club//Pack walks//EN", "CALSCALE:GREGORIAN", "METHOD:PUBLISH",
        "BEGIN:VEVENT", f"UID:{w['id']}@wildhoundclub", f"DTSTAMP:{now().strftime(fmt)}",
        f"DTSTART:{start.strftime(fmt)}", f"DTEND:{(start + timedelta(hours=2)).strftime(fmt)}",
        f"SUMMARY:{ics_text(w['title'])}", f"LOCATION:{ics_text(w.get('meeting_point', ''))}",
        f"DESCRIPTION:{ics_text(desc)}",
        "BEGIN:VALARM", "TRIGGER:-PT2H", "ACTION:DISPLAY", "DESCRIPTION:Pack walk in 2 hours", "END:VALARM",
        "END:VEVENT", "END:VCALENDAR", ""])
    resp = HttpResponse(ics, content_type="text/calendar; charset=utf-8")
    resp["Content-Disposition"] = 'attachment; filename="pack-walk.ics"'
    return resp


urlpatterns = [
    api_path("packs/<str:pack_id>/walks", pack_walks, propose_walk),
    api_path("packs/<str:pack_id>/walks/<str:walk_id>/respond", respond_walk),
    api_path("packs/<str:pack_id>/walks/<str:walk_id>/cancel", cancel_walk),
    api_path("packs/<str:pack_id>/walks/<str:walk_id>/calendar.ics", walk_calendar),
    api_path("packs/<str:pack_id>/photos", post_photos),
    api_path("packs/<str:pack_id>/photos/<str:photo_id>", get_photo),
]
