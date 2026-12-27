"""Stage 3 (part 1): a dog's skill cards, overview, achievements, rewards status and points history.
Same rules and answers as routers/dogs.py (skills, overview, achievements) and routers/rewards.py (GET endpoints)."""
from typing import Literal, Optional

from django.db.models import Sum
from pydantic import BaseModel

from apps.accounts import members as m
from apps.core.api import ApiError, api_path, endpoint, jsonable, row
from apps.data.models import (Achievement, EventBooking, PointsEntry, RewardClaim, SkillPass, SkillUnlock, StageProgress, User,
                              UserFavouriteSkill)
from apps.training.catalogue import get_skill, list_milestones, list_skills
from apps.training.progress import unlocked_slugs
from models.core import Activity, FavouriteIn, NextRank, Overview, RankInfo, SkillCard, SkillRef, UTCDateTime

ClaimStatus = Literal["requested", "processing", "dispatched", "fulfilled", "cancelled"]
DIGITAL_PARTS = {"digital badge", "app title"}


class RewardState(BaseModel):  # = routers/rewards.py RewardState
    key: str
    order: int
    title: str
    threshold: Optional[int] = None
    reward: str
    kind: str
    physical: bool
    eligible: bool
    progress_note: str = ""
    claim_status: Optional[ClaimStatus] = None
    claimed_at: Optional[UTCDateTime] = None


class LedgerRow(BaseModel):  # = routers/rewards.py LedgerRow
    id: str
    points: int
    reason: str
    created_at: UTCDateTime


# ---------- scoring helpers (lib/progress.py) ----------
def owner_points(owner_id: str) -> int:
    """Trail points belong to the person and accumulate across all of their dogs."""
    return int(PointsEntry.objects.filter(owner_id=owner_id).aggregate(n=Sum("points"))["n"] or 0)


def count_bookings(dog_id: str, kind: str, status: Optional[str] = None, attended: Optional[bool] = None) -> int:
    qs = EventBooking.objects.filter(dog_id=dog_id, kind=kind)
    if status is not None:
        qs = qs.filter(status=status)
    if attended is not None:
        qs = qs.filter(attended=attended)
    return qs.count()


def passed_count(dog_id: str) -> int:
    return SkillPass.objects.filter(dog_id=dog_id).count()


def master_requirements(owner_id: str) -> tuple[bool, str]:
    """Trail Dog Master requirements accumulate across the person's dogs."""
    skills = list_skills()
    have = set(SkillUnlock.objects.filter(dog__owner_id=owner_id).values_list("skill_slug_id", flat=True))
    have.update(s["slug"] for s in skills if s.get("default_unlocked"))
    unlocked = len([s for s in skills if s["slug"] in have])
    walks = EventBooking.objects.filter(owner_id=owner_id, kind="walk", attended=True).count()
    return unlocked >= len(skills) and walks >= 5, f"{unlocked}/{len(skills)} skills unlocked · {min(walks, 5)}/5 walks attended"


def own_dog(dog_id: str, member: dict) -> dict:
    dog = m.get_dog(dog_id, owner_id=None if member["role"] == "admin" else member["user_id"])
    if not dog:
        raise ApiError(404, "Dog not found")
    return dog


def physical(reward: str) -> bool:
    return any(p.strip().lower() not in DIGITAL_PARTS for p in reward.split("+"))


def eligibility(ms: dict, dog: dict, points: int) -> tuple[bool, str]:
    owner_id = dog["owner_id"]
    if ms.get("threshold") is not None:
        note = f"{min(points, ms['threshold'])}/{ms['threshold']} pts"
        if ms["key"] == "trail-dog-master":
            ready, extra = master_requirements(owner_id)
            return points >= ms["threshold"] and ready, f"{note} · {extra}"
        return points >= ms["threshold"], note
    if ms["key"] == "membership-active":
        status = User.objects.filter(user_id=dog["owner_id"]).values_list("membership_status", flat=True).first()
        return status == "active", "Needs an active membership"
    if ms["key"] == "attend-10-walks":
        n = EventBooking.objects.filter(owner_id=owner_id, kind="walk", attended=True).count()
        return n >= 10, f"{min(n, 10)}/10 walks attended"
    if ms["key"] == "all-14-skills-passed":
        n = SkillPass.objects.filter(dog__owner_id=owner_id).values("skill_slug_id").distinct().count()
        return n >= 14, f"{min(n, 14)}/14 skills passed"
    return False, ""


# ---------- endpoints ----------
@endpoint("GET", access="member", response=list[SkillCard])
def dog_skills(request, dog_id: str):
    own_dog(dog_id, request.member)
    skills = list_skills()
    unlocked = unlocked_slugs(dog_id, skills)
    passed = set(SkillPass.objects.filter(dog_id=dog_id).values_list("skill_slug_id", flat=True))
    started = set(StageProgress.objects.filter(dog_id=dog_id, status__in=("in_progress", "completed", "pending_approval"))
                  .values_list("skill_slug_id", flat=True))

    def status(slug: str) -> str:
        if slug in passed:
            return "passed"
        if slug not in unlocked:
            return "locked"
        return "in_progress" if slug in started else "not_started"

    favs = set(request.member.get("favourite_skills") or [])
    return [SkillCard(slug=s["slug"], order=s["order"], name=s["name"], description=s["description"],
                      requires_all_previous=s.get("requires_all_previous", False), status=status(s["slug"]),
                      is_favourite=s["slug"] in favs) for s in skills]


@endpoint("GET", access="member", response=Overview)
def dog_overview(request, dog_id: str):
    dog = own_dog(dog_id, request.member)
    skills = list_skills()
    unlocked = unlocked_slugs(dog_id, skills)
    points = owner_points(dog["owner_id"])
    ranks = list_milestones(kind="rank", by_threshold=True)
    master_ok = master_requirements(dog["owner_id"])[0]
    reached = [r for r in ranks if r["threshold"] is not None and points >= r["threshold"]
               and (r["key"] != "trail-dog-master" or master_ok)]
    upcoming = [r for r in ranks if r["threshold"] is not None and r not in reached]
    current = reached[-1] if reached else None
    base = current["threshold"] if current else 0
    nxt = upcoming[0] if upcoming else None
    pct = 100 if not nxt else int(100 * (points - base) / max(1, nxt["threshold"] - base))
    return Overview(
        dog_id=dog_id, points=points,
        rank=RankInfo(title=current["title"], threshold=base) if current else RankInfo(),
        next_rank=NextRank(title=nxt["title"], threshold=nxt["threshold"], points_to_go=max(0, nxt["threshold"] - points)) if nxt else None,
        progress_pct=max(0, min(100, pct)),
        skills_unlocked=len([s for s in skills if s["slug"] in unlocked]),
        skills_total=len(skills),
        unlocked_skills=[SkillRef(slug=s["slug"], name=s["name"]) for s in skills if s["slug"] in unlocked],
        activity=Activity(
            assessments_booked=count_bookings(dog_id, "assessment", status="confirmed"),
            walks_booked=count_bookings(dog_id, "walk", status="confirmed"),
            walks_attended=count_bookings(dog_id, "walk", attended=True),
            skills_passed=passed_count(dog_id),
        ),
    )


@endpoint("GET", access="member")
def dog_achievements(request, dog_id: str):
    own_dog(dog_id, request.member)
    return jsonable([{k: v for k, v in row(a).items() if k != "user_id"}
                     for a in Achievement.objects.filter(dog_id=dog_id).order_by("-created_at")])


@endpoint("GET", access="member", response=list[RewardState])
def dog_rewards(request, dog_id: str):
    dog = own_dog(dog_id, request.member)
    points = owner_points(dog["owner_id"])
    claims = {c.milestone_key_id: c for c in RewardClaim.objects.filter(owner_id=dog["owner_id"]).order_by("-created_at")}
    out = []
    for ms in list_milestones():
        ok, note = eligibility(ms, dog, points)
        c = claims.get(ms["key"])
        out.append(RewardState(**ms, physical=physical(ms["reward"]), eligible=ok, progress_note=note,
                               claim_status=c.status if c else None, claimed_at=c.created_at if c else None))
    return out


@endpoint("GET", access="member", response=list[LedgerRow])
def points_history(request, dog_id: str):
    dog = own_dog(dog_id, request.member)
    return [LedgerRow(id=d.id or d.source_key, points=d.points, reason=d.reason or "", created_at=d.created_at)
            for d in PointsEntry.objects.filter(owner_id=dog["owner_id"]).order_by("-created_at")]


@endpoint("PUT", access="member", body=FavouriteIn, status=204, bare_204=True)
def favourite_skill(request, slug: str):
    """Favourite skills are per member (shared across all their dogs) and are listed first."""
    if not get_skill(slug, active_only=True):
        raise ApiError(404, "Skill not found")
    uid = request.member["user_id"]
    if request.payload.favourite:
        UserFavouriteSkill.objects.bulk_create([UserFavouriteSkill(user_id=uid, skill_slug_id=slug)], ignore_conflicts=True)
    else:
        UserFavouriteSkill.objects.filter(user_id=uid, skill_slug_id=slug).delete()


urlpatterns = [
    api_path("skills/<str:slug>/favourite", favourite_skill),
    api_path("dogs/<str:dog_id>/skills", dog_skills),
    api_path("dogs/<str:dog_id>/overview", dog_overview),
    api_path("dogs/<str:dog_id>/achievements", dog_achievements),
    api_path("dogs/<str:dog_id>/rewards", dog_rewards),
    api_path("dogs/<str:dog_id>/points-history", points_history),
]
