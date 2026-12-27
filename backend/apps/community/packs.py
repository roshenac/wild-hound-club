"""Stage 4: Find Your Pack for members: opt-in profile, my approved packs (with a halfway meeting point), pack chat and
reporting. Same rules and answers as routers/community.py. Monthly matching, admin review and pack walks follow."""
import logging
import math
import re
import uuid
from datetime import datetime, timezone
from typing import Optional

import httpx
from django.utils import timezone as djtz

from apps.accounts import members as m
from apps.community.access import require_active_membership
from apps.community.moderation import submit_report
from apps.core.api import ApiError, api_path, endpoint, row
from apps.data.models import (Adventure, Dog, GeoCache, Pack as PackRow, PackMember as PackMemberRow,
                              PackMessage as MessageRow, PackMessagePhoto, PackProfile as ProfileRow, User)
from models.community import (Pack, PackDog, PackMember, PackMessage, PackMessageIn, PackProfile, PackProfileIn,
                              ReportIn)

logger = logging.getLogger(__name__)
MEET_ADVENTURE_KM = 12  # prefer a listed adventure this close to the middle of the pack


def now() -> datetime:
    return datetime.now(timezone.utc)


def area_of(postcode: str) -> str:
    mt = re.match(r"^([A-Z]{1,2})", postcode or "")
    return mt.group(1) if mt else ""


def district_of(postcode: str) -> str:
    return (postcode or "").split(" ")[0][:4]


# ---------- data helpers (lib/packs_repo.py) ----------
def with_members(packs) -> list[dict]:
    out = [{**row(p), "member_ids": []} for p in packs]
    by_id = {p["id"]: p for p in out}
    if by_id:
        for pack_id, uid in PackMemberRow.objects.filter(pack_id__in=list(by_id)).order_by("position").values_list("pack_id", "user_id"):
            by_id[pack_id]["member_ids"].append(uid)
    return out


def get_pack(pack_id: str, status: Optional[str] = None, member: Optional[str] = None) -> Optional[dict]:
    if not m.is_uuid(pack_id):
        return None
    qs = PackRow.objects.filter(id=pack_id)
    if status is not None:
        qs = qs.filter(status=status)
    if member is not None:
        qs = qs.filter(id__in=PackMemberRow.objects.filter(user_id=member).values("pack_id"))
    x = qs.first()
    return with_members([x])[0] if x else None


def profiles(uids) -> dict[str, dict]:
    return {x.user_id: row(x) for x in ProfileRow.objects.filter(user_id__in=list(uids))}


def with_photos(msgs) -> list[dict]:
    out = [{**row(x), "photos": []} for x in msgs]
    by_id = {x["id"]: x for x in out}
    if by_id:
        for p in PackMessagePhoto.objects.filter(message_id__in=list(by_id)).order_by("position"):
            by_id[p.message_id]["photos"].append({"id": p.id, "path": p.path, "content_type": p.content_type})
    return out


# ---------- places (postcodes.io, cached in geo_cache) ----------
def km(a: tuple, b: tuple) -> float:
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(h))


def postcode_point(postcode: str) -> Optional[tuple]:
    """Centre of the UK postcode (or its district, e.g. BB7) via postcodes.io, cached."""
    pc = re.sub(r"\s+", "", (postcode or "").upper())
    if len(pc) < 2:
        return None
    key = f"pc:{pc}"
    cached = GeoCache.objects.filter(q=key).values("lat", "lng").first()
    if cached:
        return (cached["lat"], cached["lng"]) if cached.get("lat") is not None else None
    point = None
    try:
        with httpx.Client(timeout=8) as client:
            for url in (f"https://api.postcodes.io/postcodes/{pc}", f"https://api.postcodes.io/outcodes/{district_of(postcode).upper()}"):
                r = client.get(url)
                if r.status_code == 200 and (res := r.json().get("result")) and res.get("latitude") is not None:
                    point = (res["latitude"], res["longitude"])
                    break
    except httpx.HTTPError as e:
        logger.warning("postcode lookup failed: %s", e)
        return None  # don't cache network failures
    GeoCache.objects.update_or_create(q=key, defaults={"lat": point and point[0], "lng": point and point[1], "name": "",
                                                       "updated_at": djtz.now()})
    return point


def _place_name(lat: float, lng: float) -> str:
    try:
        with httpx.Client(timeout=8) as client:
            r = client.get("https://api.postcodes.io/postcodes", params={"lon": lng, "lat": lat, "limit": 1, "radius": 2000})
        res = (r.json().get("result") or [None])[0] if r.status_code == 200 else None
    except (httpx.HTTPError, ValueError):
        res = None
    if not res:
        return "the middle of your pack's area"
    local = res.get("parish") or res.get("admin_ward") or ""
    local = "" if local.endswith("unparished area") else local
    return ", ".join(x for x in (local, res.get("admin_district")) if x) or res.get("postcode", "")


def meeting_point(pack: dict) -> Optional[dict]:
    """Halfway spot for a pack's first walk: the nearest listed adventure to the middle of everyone's postcodes,
    otherwise the named area at the middle. Cached on the pack until its members change."""
    sig = ",".join(sorted(pack["member_ids"]))
    if pack.get("meeting_point_sig") == sig:
        return pack.get("meeting_point")
    profs = profiles(pack["member_ids"])
    pts = [pt for uid in pack["member_ids"] if (pt := postcode_point(profs.get(uid, {}).get("postcode", "")))]
    mp = None
    if len(pts) >= 2:
        mid = (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts))
        advs = list(Adventure.objects.filter(is_deleted=False, active=True, lat__isnull=False, lng__isnull=False)
                    .order_by("-created_at").values("id", "title", "lat", "lng")[:2000])
        best = min(advs, key=lambda a: km(mid, (a["lat"], a["lng"])), default=None)
        if best and km(mid, (best["lat"], best["lng"])) <= MEET_ADVENTURE_KM:
            spot = (best["lat"], best["lng"])
            mp = {"kind": "adventure", "name": best["title"], "adventure_id": best["id"]}
        else:
            spot = (round(mid[0], 4), round(mid[1], 4))
            mp = {"kind": "area", "name": _place_name(*spot), "adventure_id": None}
        mp |= {"lat": spot[0], "lng": spot[1], "max_km": round(max(km(spot, p) for p in pts), 1)}
    if pack.get("id"):
        PackRow.objects.filter(id=pack["id"]).update(meeting_point=mp, meeting_point_sig=sig)
    return mp


# ---------- views ----------
def pack_members(pack: dict, viewer: dict) -> list[PackMember]:
    admin = viewer["role"] == "admin"
    users = {u["user_id"]: u for u in User.objects.filter(user_id__in=pack["member_ids"]).values("user_id", "first_name")}
    profs = profiles(pack["member_ids"])
    out = []
    for uid in pack["member_ids"]:
        u, p = users.get(uid, {}), profs.get(uid, {})
        included = set(p.get("included_dog_ids") or [])
        dogs = [{"name": d["name"], "breed": d["breed"]} for d in m.dogs_of(uid, limit=10)
                if not included or d["id"] in included]
        show = admin or p.get("share_behaviour") or uid == viewer["user_id"]
        out.append(PackMember(user_id=uid, first_name=u.get("first_name") or "Member", area=district_of(p.get("postcode", "")),
                              bio=p.get("bio", ""), dogs=[PackDog(**d) for d in dogs],
                              temperament=p.get("temperament") if show else None,
                              behaviour_notes=p.get("behaviour_notes", "") if show else "", is_me=uid == viewer["user_id"]))
    return out


def pack_out(pack: dict, viewer: dict) -> Pack:
    return Pack(**{k: pack[k] for k in ("id", "name", "month", "status", "created_at")}, reasons=pack.get("reasons", []),
                members=pack_members(pack, viewer), meeting_point=meeting_point(pack))


def member_pack(pack_id: str, me: dict) -> dict:
    require_active_membership(me)
    p = get_pack(pack_id, status="approved", member=me["user_id"])
    if not p:
        raise ApiError(404, "Pack not found")
    return p


# ---------- endpoints ----------
@endpoint("GET", access="member", response=PackProfile)
def get_profile(request):
    require_active_membership(request.member)
    x = ProfileRow.objects.filter(user_id=request.member["user_id"]).first()
    return PackProfile(**row(x)) if x else PackProfile()


@endpoint("PUT", access="member", body=PackProfileIn, response=PackProfile)
def save_profile(request):
    body, me = request.payload, request.member
    require_active_membership(me)
    existing = ProfileRow.objects.filter(user_id=me["user_id"]).first()
    can_join_new = me["role"] == "admin" or me.get("membership_status") == "active"
    if body.opted_in and not can_join_new and not (existing and existing.opted_in):
        raise ApiError(403, "Find your pack is for full members. Become a member to join pack matching.")
    owner_dog_ids = list(Dog.objects.filter(owner_id=me["user_id"]).order_by("created_at").values_list("id", flat=True))
    if len(owner_dog_ids) == 1:
        included_dog_ids = owner_dog_ids
    else:
        included_dog_ids = list(dict.fromkeys(body.included_dog_ids))
        if any(dog_id not in owner_dog_ids for dog_id in included_dog_ids):
            raise ApiError(422, "Choose dogs from your own dog profiles")
    if body.opted_in and not owner_dog_ids:
        raise ApiError(422, "Add a dog before joining pack matching")
    if body.opted_in and not included_dog_ids:
        raise ApiError(422, "Choose at least one dog to include in your pack")
    if body.opted_in and (not area_of(body.postcode) or not body.availability or not body.interests):
        raise ApiError(422, "Add your postcode, when you can walk and what you enjoy to join matching")
    doc = {**body.model_dump(), "included_dog_ids": included_dog_ids, "user_id": me["user_id"], "updated_at": now()}
    ProfileRow.objects.update_or_create(user_id=me["user_id"], defaults={**body.model_dump(),
                                                                          "included_dog_ids": included_dog_ids,
                                                                          "updated_at": djtz.now()})
    return PackProfile(**doc)


@endpoint("GET", access="member", response=list[Pack])
def my_packs(request):
    me = request.member
    require_active_membership(me)
    qs = PackRow.objects.filter(status__in=["approved"], id__in=PackMemberRow.objects.filter(user_id=me["user_id"])
                                .values("pack_id")).order_by("-created_at")[:24]
    return [pack_out(p, me) for p in with_members(qs)]


@endpoint("GET", access="member", response=list[PackMessage])
def pack_messages(request, pack_id: str):
    me = request.member
    require_active_membership(me)
    member_pack(pack_id, me)
    newest = MessageRow.objects.filter(pack_id=pack_id, is_deleted=False).order_by("-created_at")[:200]
    docs = list(reversed(with_photos(newest)))
    names = {u["user_id"]: u.get("first_name") or "Member"
             for u in User.objects.filter(user_id__in={d["user_id"] for d in docs}).values("user_id", "first_name")}
    return [PackMessage(**{k: v for k, v in d.items() if k != "photos"}, photo_ids=[p["id"] for p in d.get("photos", [])],
                        author_name=names.get(d["user_id"], "Member"), is_me=d["user_id"] == me["user_id"]) for d in docs]


@endpoint("POST", access="member", body=PackMessageIn, response=PackMessage, status=201)
def post_pack_message(request, pack_id: str):
    me = request.member
    require_active_membership(me)
    member_pack(pack_id, me)
    doc = {"id": str(uuid.uuid4()), "pack_id": pack_id, "user_id": me["user_id"], "text": request.payload.text.strip(),
           "is_deleted": False, "created_at": now()}
    MessageRow.objects.create(**doc)
    return PackMessage(**doc, author_name=me.get("first_name") or "Member", is_me=True)


@endpoint("POST", access="member", body=ReportIn, status=201)
def report_pack_message(request, pack_id: str, message_id: str):
    me = request.member
    require_active_membership(me)
    member_pack(pack_id, me)
    return submit_report(request, "pack_message", pack_id, message_id)


urlpatterns = [
    api_path("pack/profile", get_profile, save_profile),
    api_path("pack/mine", my_packs),
    api_path("packs/<str:pack_id>/messages", pack_messages, post_pack_message),
    api_path("packs/<str:pack_id>/messages/<str:message_id>/report", report_pack_message),
]
