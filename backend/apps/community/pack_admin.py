"""Stage 4: monthly Find Your Pack matching (DRAFT packs) and the admin review: run, list, add/remove members, approve
or reject. Same rules and answers as routers/community.py. The automatic 1st-of-the-month run stays on FastAPI's
matching_loop until the Celery job takes over (Stage 6), so matching never runs twice."""
import uuid
from datetime import datetime, timedelta, timezone

from django.db import transaction

from apps.accounts import members as m
from apps.community.packs import area_of, district_of, get_pack, km, pack_members, pack_out, postcode_point, profiles, with_members
from apps.core.api import ApiError, api_path, endpoint, row
from apps.core.notify import notify
from apps.data.models import Dog, Pack as PackRow, PackMember as PackMemberRow, PackProfile as ProfileRow, User
from apps.training.catalogue import set_config
from apps.training.stages import achieve
from models.community import Pack, PackMember, RunOut

MAX_PACK, MIN_PACK = 5, 2
MATCH_RADIUS_KM = 20  # everyone in a pack lives within this distance of each other
LABEL = {"weekday_mornings": "weekday mornings", "weekday_evenings": "weekday evenings", "weekends": "weekends",
         "hill_walks": "hill walks", "woodland": "woodland", "beaches": "beaches", "mantrailing": "mantrailing",
         "training": "training", "social": "social walks"}


def now() -> datetime:
    return datetime.now(timezone.utc)


def month_key(d: datetime | None = None) -> str:
    return (d or now()).strftime("%Y-%m")


# ---------- data helpers (lib/packs_repo.py) ----------
def find_packs(status=None, month=None, member=None, since=None, limit: int = 5000) -> list[dict]:
    qs = PackRow.objects.all()
    if status is not None:
        qs = qs.filter(status__in=list(status))
    if month is not None:
        qs = qs.filter(month=month)
    if since is not None:
        qs = qs.filter(created_at__gte=since)
    if member is not None:
        qs = qs.filter(id__in=PackMemberRow.objects.filter(user_id=member).values("pack_id"))
    return with_members(qs.order_by("-created_at")[:limit])


def write_members(pack_id: str, ids: list[str]) -> None:
    PackMemberRow.objects.filter(pack_id=pack_id).delete()
    PackMemberRow.objects.bulk_create([PackMemberRow(pack_id=pack_id, user_id=u, position=i) for i, u in enumerate(ids)])


def update_pack(pack_id: str, member_ids=None, **changes) -> None:
    with transaction.atomic():
        if changes:
            PackRow.objects.filter(id=pack_id).update(**changes)
        if member_ids is not None:
            write_members(pack_id, member_ids)


# ---------- matching ----------
def candidates() -> list[dict]:
    # only full (paying) members are matched; lapsed members drop out until they rejoin
    users = set(User.objects.filter(m.in_env(), deletion_scheduled_for__isnull=True, membership_status="active")
                .values_list("user_id", flat=True))
    out = []
    for p in (row(x) for x in ProfileRow.objects.filter(opted_in=True)):
        dog_ids = set(Dog.objects.filter(owner_id=p["user_id"]).values_list("id", flat=True))
        included = set(p.get("included_dog_ids") or dog_ids) & dog_ids
        if p["user_id"] in users and area_of(p.get("postcode", "")) and included:
            out.append({**p, "area": area_of(p["postcode"]), "avail": set(p.get("availability") or []),
                        "ints": set(p.get("interests") or []), "pt": postcode_point(p["postcode"]),
                        "included_dog_ids": sorted(included)})
    return sorted(out, key=lambda c: (c["area"], district_of(c["postcode"]), c["user_id"]))


def recent_pairs() -> set[frozenset]:
    pairs = set()
    for p in find_packs(status=["approved"], since=now() - timedelta(days=90)):
        ids = p["member_ids"]
        pairs |= {frozenset((a, b)) for i, a in enumerate(ids) for b in ids[i + 1:]}
    return pairs


def safe_together(a: dict, b: dict) -> bool:
    """Dog safety first: reactive dogs only join calm, dog-friendly dogs; never two reactive dogs."""
    def easy(x):
        return x.get("temperament") == "calm" and x.get("good_with_dogs", True)
    if "reactive" in (a.get("temperament"), b.get("temperament")):
        return easy(a) or easy(b) if a.get("temperament") != b.get("temperament") else False
    if not a.get("good_with_dogs", True) and not b.get("good_with_dogs", True):
        return False
    return True


def near(a: dict, b: dict) -> bool:
    if a["pt"] and b["pt"]:
        return km(a["pt"], b["pt"]) <= MATCH_RADIUS_KM
    return district_of(a["postcode"]) == district_of(b["postcode"])  # no coordinates: same postcode district only


def fits(c: dict, group: list[dict], recent: set) -> bool:
    """Location first (everyone near each other), then dog safety and a shared time to walk. Interests are a tie-breaker."""
    return all(near(c, g) and c["avail"] & g["avail"] and safe_together(c, g)
               and frozenset((c["user_id"], g["user_id"])) not in recent for g in group)


def closeness(c: dict, group: list[dict]) -> tuple:
    dist = max((km(c["pt"], g["pt"]) for g in group if c["pt"] and g["pt"]), default=MATCH_RADIUS_KM)
    shared = sum(len(c["ints"] & g["ints"]) for g in group)
    return (round(dist, 1), -shared)


def run_matching(month: str) -> RunOut:
    PackRow.objects.filter(month=month, status="draft").update(status="superseded")
    already = {uid for p in find_packs(status=["approved"], month=month) for uid in p["member_ids"]}
    pool = [c for c in candidates() if c["user_id"] not in already]
    waiting = dict(User.objects.filter(pack_waiting_since__isnull=False).values_list("user_id", "pack_waiting_since"))
    # members who missed out last time go first, so they seed (and are placed in) the first packs
    pool.sort(key=lambda c: (c["user_id"] not in waiting, waiting.get(c["user_id"], "")))
    recent = recent_pairs()
    used: set[str] = set()
    drafts = matched = 0
    for seed in pool:
        if seed["user_id"] in used:
            continue
        group = [seed]
        while len(group) < MAX_PACK:
            options = [c for c in pool if c["user_id"] not in used and c not in group and fits(c, group, recent)]
            if not options:
                break
            group.append(min(options, key=lambda c: closeness(c, group)))  # nearest first
        if len(group) < MIN_PACK:
            continue
        used |= {g["user_id"] for g in group}
        avail = set.intersection(*[g["avail"] for g in group])
        ints = set.intersection(*[g["ints"] for g in group])
        pts = [g["pt"] for g in group if g["pt"]]
        span = max((km(a, b) for i, a in enumerate(pts) for b in pts[i + 1:]), default=0)
        reasons = [f"Everyone lives within {max(1, round(span))} km of each other" if len(pts) == len(group)
                   else f"All in the {district_of(seed['postcode'])} postcode district",
                   "Can all walk " + (", ".join(LABEL[a] for a in sorted(avail)) or "at overlapping times"),
                   "Shared interests: " + (", ".join(LABEL[i] for i in sorted(ints)) or "mixed — a chance to try something new")]
        if any(g.get("temperament") != "calm" for g in group):
            reasons.append("Includes a dog that needs space — paired only with calm, dog-friendly dogs")
        drafts += 1
        matched += len(group)
        with transaction.atomic():
            pack = PackRow.objects.create(id=str(uuid.uuid4()), name=f"{seed['area']} Pack {drafts}", month=month,
                                          status="draft", reasons=reasons, created_at=now())
            write_members(pack.id, [g["user_id"] for g in group])
    for c in pool:
        if c["user_id"] in used:
            continue
        notified = User.objects.filter(user_id=c["user_id"]).values_list("pack_waiting_notified", flat=True).first()
        User.objects.filter(user_id=c["user_id"], pack_waiting_since__isnull=True).update(pack_waiting_since=month)
        if notified != month:  # tell them once per month
            User.objects.filter(user_id=c["user_id"]).update(pack_waiting_notified=month)
            notify(c["user_id"], "We couldn't find enough members near you for a pack this month. You'll be first in line next month, "
                                 "and the Wild Hound team may place you by hand before then.", "/connect/pack")
    set_config(last_pack_run=month)
    return RunOut(month=month, drafts=drafts, matched=matched, unmatched=len(pool) - matched)


# ---------- admin review ----------
@endpoint("POST", access="admin", response=RunOut)
def admin_run(request):
    return run_matching(month_key())


@endpoint("GET", access="admin", response=list[Pack])
def admin_packs(request):
    return [pack_out(d, request.member) for d in find_packs(status=["draft", "approved", "rejected"], limit=300)]


@endpoint("POST", access="admin", response=Pack)
def admin_remove_member(request, pack_id: str, user_id: str):
    p = get_pack(pack_id, status="draft")
    if not p or user_id not in p["member_ids"]:
        raise ApiError(404, "Draft pack or member not found")
    ids = [u for u in p["member_ids"] if u != user_id]
    update_pack(pack_id, member_ids=ids)
    return pack_out({**p, "member_ids": ids}, request.member)


@endpoint("GET", access="admin", response=list[PackMember])
def admin_available(request):
    """Opted-in members not in any draft or approved pack this month (for adding to a draft)."""
    taken = {uid for p in find_packs(status=["draft", "approved"], month=month_key()) for uid in p["member_ids"]}
    free = [c for c in candidates() if c["user_id"] not in taken]
    waiting = dict(User.objects.filter(user_id__in=[c["user_id"] for c in free], pack_waiting_since__isnull=False)
                   .exclude(pack_waiting_since="").values_list("user_id", "pack_waiting_since"))
    out = [x.model_copy(update={"waiting_since": waiting.get(x.user_id)})
           for x in pack_members({"member_ids": [c["user_id"] for c in free]}, request.member)]
    return sorted(out, key=lambda x: (x.waiting_since is None, x.waiting_since or ""))


@endpoint("POST", access="admin", response=Pack)
def admin_add_member(request, pack_id: str, user_id: str):
    """Adds a member to a draft pack; if they're in another draft this month they are moved."""
    p = get_pack(pack_id, status="draft")
    if not p:
        raise ApiError(404, "Draft pack not found")
    if user_id in p["member_ids"]:
        raise ApiError(409, "Already in this pack")
    if len(p["member_ids"]) >= MAX_PACK:
        raise ApiError(409, f"Packs have at most {MAX_PACK} members")
    pool = candidates()
    cand = next((c for c in pool if c["user_id"] == user_id), None)
    if not cand:
        raise ApiError(409, "This member isn't opted in to pack matching")
    if find_packs(status=["approved"], month=p["month"], member=user_id):
        raise ApiError(409, "This member is already in an approved pack this month")
    for o in (c for c in pool if c["user_id"] in p["member_ids"]):
        if not safe_together(cand, o):
            name = User.objects.filter(user_id=o["user_id"]).values_list("first_name", flat=True).first()
            raise ApiError(409, f"Not a safe dog match with {name or 'a member'}'s dog (reactivity)")
    note = "Edited by the Wild Hound team"
    ids = [*p["member_ids"], user_id]
    reasons = p.get("reasons", []) + ([note] if note not in p.get("reasons", []) else [])
    with transaction.atomic():
        PackMemberRow.objects.filter(user_id=user_id, pack__month=p["month"], pack__status="draft").exclude(pack_id=pack_id).delete()
        update_pack(pack_id, member_ids=ids, reasons=reasons)
    return pack_out({**p, "member_ids": ids, "reasons": reasons}, request.member)


@endpoint("POST", access="admin", response=Pack)
def admin_decide(request, pack_id: str, decision: str):
    admin = request.member
    if decision not in ("approve", "reject"):
        raise ApiError(404, "Unknown action")
    p = get_pack(pack_id, status="draft")
    if not p:
        raise ApiError(404, "Draft pack not found")
    if decision == "approve" and len(p["member_ids"]) < MIN_PACK:
        raise ApiError(409, "A pack needs at least 2 members")
    status = "approved" if decision == "approve" else "rejected"
    update_pack(pack_id, status=status, decided_by_id=admin["user_id"], decided_at=now())
    if status == "approved":
        User.objects.filter(user_id__in=p["member_ids"]).update(pack_waiting_since=None)
        for uid in p["member_ids"]:
            notify(uid, f"You've been matched with {p['name']}! Say hello in your pack chat.", "/connect/pack")
            for dog in m.dogs_of(uid, limit=10):
                achieve(uid, dog["id"], f"pack-starter:{dog['id']}", "pack-starter", "Pack Starter", p["name"])
    return pack_out({**p, "status": status}, admin)


urlpatterns = [
    api_path("admin/packs/run", admin_run),
    api_path("admin/packs", admin_packs),
    api_path("admin/packs/available", admin_available),
    api_path("admin/packs/<str:pack_id>/remove/<str:user_id>", admin_remove_member),
    api_path("admin/packs/<str:pack_id>/add/<str:user_id>", admin_add_member),
    api_path("admin/packs/<str:pack_id>/<str:decision>", admin_decide),
]
