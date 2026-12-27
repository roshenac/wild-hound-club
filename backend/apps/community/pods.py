"""Stage 4: Training Pods for members (browse, join, leave, sharing, weekly check-ins, pod sessions, certificate).
Same rules and answers as routers/pods.py. A pod's members, sessions, check-ins and chat are visible only to its
active members and admins (non-members get 404); a member who turned sharing off is hidden from everyone but
themselves and admins."""
import uuid
from datetime import date, datetime, timedelta, timezone

from django.db import IntegrityError, transaction
from django.db.models import Q
from django.http import HttpResponse

from apps.accounts import members as m
from apps.core.api import ApiError, api_path, endpoint, row
from apps.community.access import require_active_membership
from apps.core.certificate import render_certificate
from apps.core.dates import today_iso
from apps.core.notify import first_name, notify
from apps.data.models import Achievement, Dog, Pod, PodCheckin, PodMember, TrainingLog as LogRow, User
from apps.training.catalogue import list_skills
from apps.training.logs import _log_rows, sync_log_points
from apps.training.progress import unlocked_slugs
from apps.training.stages import achieve
from models.pods import (POD_CATEGORIES, CheckIn, CheckInIn, JoinIn, PodDetail, PodMemberDog, PodMemberView,
                         PodSummary, ShareIn, TrainingLog, TrainingLogIn)


# ---------- data helpers (lib/pods_repo.py) ----------
def get_pod(pod_id: str, include_deleted: bool = False):
    if not m.is_uuid(pod_id):
        return None
    qs = Pod.objects.filter(id=pod_id)
    if not include_deleted:
        qs = qs.filter(is_deleted=False)
    p = qs.first()
    return row(p) if p else None


def active_members(pod_id: str) -> list[dict]:
    if not m.is_uuid(pod_id):
        return []
    return [row(x) for x in PodMember.objects.filter(pod_id=pod_id, status="active").order_by("joined_at")[:10]]


def get_membership(pod_id: str, user_id: str, active_only: bool = True):
    if not m.is_uuid(pod_id):
        return None
    qs = PodMember.objects.filter(pod_id=pod_id, user_id=user_id)
    if active_only:
        qs = qs.filter(status="active")
    x = qs.first()
    return row(x) if x else None


def set_membership(pod_id: str, user_id: str, active_only: bool = True, **changes) -> int:
    if not m.is_uuid(pod_id):
        return 0
    qs = PodMember.objects.filter(pod_id=pod_id, user_id=user_id)
    if active_only:
        qs = qs.filter(status="active")
    return qs.update(**changes)


def count_checkins(pod_id: str, user_ids) -> int:
    ids = list(user_ids)
    if not ids or not m.is_uuid(pod_id):
        return 0
    return PodCheckin.objects.filter(pod_id=pod_id, user_id__in=ids).count()


def count_logs(**filters) -> int:
    return LogRow.objects.filter(is_deleted=False, **filters).count()


def users_by_id(ids) -> dict:
    return {u["user_id"]: u for u in User.objects.filter(user_id__in=set(ids)).values()}


# ---------- pod rules (routers/pods.py helpers) ----------
def _today() -> date:
    return date.fromisoformat(today_iso())


def _d(v) -> date:
    return v if isinstance(v, date) else date.fromisoformat(str(v)[:10])


def timing(pod: dict) -> tuple[str, int, date]:
    start = _d(pod["start_date"])
    end = start + timedelta(days=7 * pod["duration_weeks"] - 1)
    today = _today()
    if pod.get("cancelled"):
        status = "cancelled"
    elif today < start:
        status = "open"
    elif today <= end:
        status = "active"
    else:
        status = "completed"
    week = 0 if today < start else min(pod["duration_weeks"], (today - start).days // 7 + 1)
    return status, week, end


def _participation(pod: dict, members: list[dict], week: int) -> int:
    if not members or week == 0:
        return 0
    done = count_checkins(pod["id"], [x["user_id"] for x in members])
    return min(100, int(100 * done / (len(members) * week)))


def unlocked_by_dog(user_id: str) -> dict[str, set[str]]:
    skills = list_skills()
    return {d["id"]: unlocked_slugs(d["id"], skills) for d in m.dogs_of(user_id)}


def eligible(pod: dict, unlocked: dict[str, set[str]]) -> list[str]:
    """Dogs that may join: the pod's skill must be unlocked for that dog (pods without a skill are open to every dog)."""
    return [d for d, slugs in unlocked.items() if not pod.get("skill_slug") or pod["skill_slug"] in slugs]


def summary(pod: dict, me: dict, members=None, unlocked=None) -> PodSummary:
    members = members if members is not None else active_members(pod["id"])
    unlocked = unlocked if unlocked is not None else unlocked_by_dog(me["user_id"])
    status, week, end = timing(pod)
    mine = next((x for x in members if x["user_id"] == me["user_id"]), None)
    return PodSummary(
        id=pod["id"], name=pod["name"], objective=pod["objective"], category=pod["category"],
        skill_slug=pod.get("skill_slug"), start_date=_d(pod["start_date"]), end_date=end,
        duration_weeks=pod["duration_weeks"], capacity=pod["capacity"],
        weekly_target_sessions=pod.get("weekly_target_sessions", 3), status=status, current_week=week,
        member_count=len(members), participation_pct=_participation(pod, members, week),
        is_member=bool(mine), my_dog_id=mine["dog_id"] if mine else None,
        my_completed=bool(mine and mine.get("completed_at")), eligible_dog_ids=eligible(pod, unlocked))


def pod_for_member(pod_id: str, me: dict) -> tuple[dict, list[dict]]:
    """The pod if the caller already belongs to it (or is an admin); 404 otherwise."""
    pod = get_pod(pod_id)
    if not pod:
        raise ApiError(404, "Pod not found")
    members = active_members(pod_id)
    if me["role"] != "admin" and not any(x["user_id"] == me["user_id"] for x in members):
        raise ApiError(404, "Pod not found")
    return pod, members


def _dog_busy(dog_id: str) -> bool:
    """A dog may be in only one unfinished pod at a time."""
    if not m.is_uuid(dog_id):
        return False
    for pm in PodMember.objects.filter(status="active", dog_id=dog_id, completed_at__isnull=True):
        pod = get_pod(pm.pod_id)
        if pod and timing(pod)[0] in ("open", "active"):
            return True
    return False


def add_member(pod: dict, user_id: str, dog_id: str) -> None:
    status, week, _ = timing(pod)
    if status not in ("open", "active") or week > 1:
        raise ApiError(400, "This pod is no longer taking new members")
    members = active_members(pod["id"])
    if any(x["user_id"] == user_id for x in members):
        raise ApiError(409, "Already in this pod")
    if len(members) >= pod["capacity"]:
        raise ApiError(409, "This pod is full")
    if not m.get_dog(dog_id, owner_id=user_id):
        raise ApiError(404, "Dog not found")
    if _dog_busy(dog_id):
        raise ApiError(409, "This dog is already in an active pod. Finish that challenge first.")
    # (Re)activate the membership; one row per pod + member (rejoining reuses it)
    PodMember.objects.update_or_create(pod_id=pod["id"], user_id=user_id, defaults=dict(
        dog_id=dog_id, status="active", share_progress=True, completed_at=None, joined_at=datetime.now(timezone.utc),
        left_at=None, left_reason=""))


def _require_my_membership(pod_id: str, me: dict) -> tuple[dict, dict]:
    pod, mine = get_pod(pod_id), get_membership(pod_id, me["user_id"])
    if not pod or not mine:
        raise ApiError(404, "Pod not found")
    return pod, mine


# ---------- member routes ----------
@endpoint("GET")
def pod_categories(request):
    return POD_CATEGORIES


@endpoint("GET", access="member", response=list[PodSummary])
def list_pods(request):
    """Inactive members retain pod records but lose access to pod content."""
    me = request.member
    require_active_membership(me)
    can_join = me["role"] == "admin" or me.get("membership_status") == "active"
    my_ids = list(PodMember.objects.filter(status="active", user_id=me["user_id"]).values_list("pod_id", flat=True))
    visible = Q(id__in=my_ids)
    if can_join:
        visible |= Q(cancelled=False)
    pods = [row(p) for p in Pod.objects.filter(visible, is_deleted=False).order_by("start_date")]
    unlocked = unlocked_by_dog(me["user_id"])
    out = []
    for p in pods:
        s = summary(p, me, unlocked=unlocked)
        # pods to join are only shown for skills one of your dogs has unlocked; your own pods always show
        if s.is_member or (can_join and s.eligible_dog_ids and s.status in ("open", "active") and s.current_week <= 1
                           and s.member_count < s.capacity):
            out.append(s)
    return out


@endpoint("GET", access="member", response=PodDetail)
def get_pod_detail(request, pod_id: str):
    me = request.member
    require_active_membership(me)
    pod, members = pod_for_member(pod_id, me)
    s = summary(pod, me, members)
    users = users_by_id(x["user_id"] for x in members)
    dogs = {d.id: row(d) for d in Dog.objects.filter(id__in=[x["dog_id"] for x in members])}
    views = []
    for x in members:
        is_me = x["user_id"] == me["user_id"]
        visible = is_me or x.get("share_progress", True) or me["role"] == "admin"
        d = dogs.get(x["dog_id"])
        views.append(PodMemberView(
            user_id=x["user_id"], first_name=first_name(users.get(x["user_id"])), is_me=is_me,
            dog=PodMemberDog(id=d["id"], name=d["name"], breed=d.get("breed", ""), has_photo=bool(d.get("photo_path"))) if d else None,
            share_progress=x.get("share_progress", True), progress_visible=visible,
            checkins_done=count_checkins(pod_id, [x["user_id"]]) if visible else None,
            sessions_logged=count_logs(pod_id=pod_id, owner_id=x["user_id"]) if visible else None,
            completed=bool(x.get("completed_at")) if visible else None))
    mine = next((x for x in members if x["user_id"] == me["user_id"]), None)
    my_checkins = [row(c) for c in PodCheckin.objects.filter(pod_id=pod_id, user_id=me["user_id"]).order_by("week")]
    return PodDetail(**s.model_dump(), members=views, my_share_progress=mine.get("share_progress", True) if mine else True,
                     my_checkins=[CheckIn(**c) for c in my_checkins],
                     current_week_checked_in=any(c["week"] == s.current_week for c in my_checkins))


@endpoint("POST", access="member", body=JoinIn, response=PodSummary)
def join_pod(request, pod_id: str):
    me = request.member
    require_active_membership(me)
    pod = get_pod(pod_id)
    if not pod:
        raise ApiError(404, "Pod not found")
    if request.payload.dog_id not in eligible(pod, unlocked_by_dog(me["user_id"])):
        raise ApiError(403, "Unlock this pod's skill for that dog before joining")
    add_member(pod, me["user_id"], request.payload.dog_id)
    return summary(pod, me)


@endpoint("POST", access="member", status=204, bare_204=True)
def leave_pod(request, pod_id: str):
    require_active_membership(request.member)
    if not set_membership(pod_id, request.member["user_id"], status="left", left_at=datetime.now(timezone.utc)):
        raise ApiError(404, "You are not in this pod")


@endpoint("PATCH", access="member", body=ShareIn, status=204, bare_204=True)
def set_share(request, pod_id: str):
    require_active_membership(request.member)
    if not set_membership(pod_id, request.member["user_id"], share_progress=request.payload.share_progress):
        raise ApiError(404, "You are not in this pod")


@endpoint("POST", access="member", body=CheckInIn, response=CheckIn, status=201)
def check_in(request, pod_id: str):
    me = request.member
    require_active_membership(me)
    pod, mine = _require_my_membership(pod_id, me)
    status, week, _ = timing(pod)
    if status != "active":
        raise ApiError(400, "Check-ins open once the challenge has started")
    doc = {"id": str(uuid.uuid4()), "pod_id": pod_id, "user_id": me["user_id"], "dog_id": mine["dog_id"],
           "week": week, **request.payload.model_dump(), "created_at": datetime.now(timezone.utc)}
    try:
        with transaction.atomic():  # one check-in per member per week
            PodCheckin.objects.create(**doc)
    except IntegrityError:
        raise ApiError(409, f"You've already checked in for week {week}")
    if count_checkins(pod_id, [me["user_id"]]) >= pod["duration_weeks"] and not mine.get("completed_at"):
        PodMember.objects.filter(id=mine["id"]).update(completed_at=datetime.now(timezone.utc))
        # completion recognition, once per dog per pod (feeds the Adventure Passport)
        achieve(me["user_id"], mine["dog_id"], f"pod-graduate:{pod_id}:{mine['dog_id']}", "wild-hound-graduate",
                "Wild Hound Graduate", pod["name"])
        notify(me["user_id"], f"Challenge complete! You finished “{pod['name']}”.", f"/connect/pods/{pod_id}")
    return CheckIn(**doc)


@endpoint("GET", access="member", response=list[TrainingLog])
def pod_sessions(request, pod_id: str):
    me = request.member
    require_active_membership(me)
    _, members = pod_for_member(pod_id, me)
    visible = [x["user_id"] for x in members
               if x["user_id"] == me["user_id"] or x.get("share_progress", True) or me["role"] == "admin"]
    qs = LogRow.objects.filter(is_deleted=False, pod_id=pod_id, owner_id__in=visible).order_by("-date", "-created_at")[:500]
    return [TrainingLog(**d) for d in _log_rows(qs)]


@endpoint("POST", access="member", body=TrainingLogIn, response=TrainingLog, status=201)
def log_pod_session(request, pod_id: str):
    me = request.member
    require_active_membership(me)
    pod, mine = _require_my_membership(pod_id, me)
    if timing(pod)[0] != "active":
        raise ApiError(400, "Sessions can be logged once the challenge has started")
    dog = m.get_dog(mine["dog_id"])
    log = TrainingLog(owner_id=me["user_id"], owner_name=first_name(me), dog_id=mine["dog_id"],
                      dog_name=dog["name"] if dog else "", pod_id=pod_id, skill_slug=pod.get("skill_slug"),
                      **request.payload.model_dump())
    LogRow.objects.create(id=log.id, owner_id=log.owner_id, owner_name=log.owner_name, dog_id=log.dog_id,
                          dog_name=log.dog_name, pod_id=pod_id, skill_slug_id=log.skill_slug, stage=log.stage,
                          date=log.date, duration_min=log.duration_min, outcome=log.outcome, location=log.location,
                          notes=log.notes, video_url=log.video_url, created_at=log.created_at)
    sync_log_points(log.dog_id, request.payload.date.isoformat())
    if count_logs(dog_id=mine["dog_id"]) >= 10:
        if achieve(me["user_id"], mine["dog_id"], f"consistency-club:{mine['dog_id']}", "consistency-club",
                   "Consistency Club", "10 training sessions logged"):
            notify(me["user_id"], f"{log.dog_name} joined the Consistency Club — 10 sessions logged!", "/progress/passport")
    return log


@endpoint("GET", access="member")
def pod_certificate(request, pod_id: str):
    """Graduation certificate for the caller's own completed membership of this pod."""
    me = request.member
    require_active_membership(me)
    pod = get_pod(pod_id, include_deleted=True)
    mine = get_membership(pod_id, me["user_id"], active_only=False)
    if not pod or not mine:
        raise ApiError(404, "Pod not found")
    if not mine.get("completed_at"):
        raise ApiError(403, "The certificate unlocks once you've completed every weekly check-in")
    dog = m.get_dog(mine["dog_id"])
    if not dog:
        raise ApiError(404, "This dog's profile has been removed")
    ach = Achievement.objects.filter(key=f"pod-graduate:{pod_id}:{mine['dog_id']}").values("id").first() or {}
    owner = " ".join(x for x in [me.get("first_name"), me.get("last_name")] if x) or first_name(me)
    pdf = render_certificate(dog_name=dog["name"], owner_name=owner, pod_name=pod["name"], category=pod["category"],
                             weeks=pod["duration_weeks"], completed_at=mine["completed_at"],
                             certificate_id=ach.get("id", mine.get("id", pod_id)))
    safe = "".join(ch for ch in dog["name"] if ch.isalnum() or ch in "-_") or "dog"
    resp = HttpResponse(pdf, content_type="application/pdf")
    resp["Content-Disposition"] = f'attachment; filename="wild-hound-certificate-{safe}.pdf"'
    return resp


urlpatterns = [
    api_path("pods/categories", pod_categories),
    api_path("pods", list_pods),
    api_path("pods/<str:pod_id>", get_pod_detail),
    api_path("pods/<str:pod_id>/join", join_pod),
    api_path("pods/<str:pod_id>/leave", leave_pod),
    api_path("pods/<str:pod_id>/me", set_share),
    api_path("pods/<str:pod_id>/checkins", check_in),
    api_path("pods/<str:pod_id>/sessions", pod_sessions, log_pod_session),
    api_path("pods/<str:pod_id>/certificate", pod_certificate),
]
