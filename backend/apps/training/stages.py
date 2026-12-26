"""Stage 3: skill progression (levels, checklists, completion and undo), Mastery approvals, the skill editor and manual
unlocks. Same rules and answers as routers/training.py:
- A skill's levels open in order: Level n needs Level n-1 completed; Stretch Goal (5) needs Level 4.
- Members complete Levels 1-3 and the Stretch Goal by ticking every checklist item.
- Level 4 (Mastery) goes to an admin for approval; approval passes the skill (Skill Master).
- Points come only from points_ledger with a unique source_key, so each level pays out once."""
from typing import Literal, Optional
from urllib.parse import urlsplit

from django.db import IntegrityError, transaction
from django.db.models import F
from django.utils import timezone
from pydantic import BaseModel, Field

from apps.accounts import members as m
from apps.core.api import ApiError, api_path, endpoint, row
from apps.core.notify import first_name, notify
from apps.data.models import Achievement, PointsEntry, Skill, SkillPass, StageProgress, TrainingLog, User
from apps.training.catalogue import get_config, get_skill, list_skills
from apps.training.dog_views import own_dog
from apps.training.progress import award, unlock, unlocked_slugs
from models.core import SkillDetail, Stage, UTCDateTime

STRETCH = 5
MASTERY = 4
FALLBACK_CHECK = "I've worked through this level's objectives"


# ---------- models (= routers/training.py) ----------
class StageState(BaseModel):
    number: int
    accessible: bool
    status: str  # locked | available | in_progress | pending_approval | completed
    checked: list[int] = []
    checklist: list[str]
    submission_method: str = ""
    video_url: str = ""
    feedback: str = ""
    completed_at: Optional[UTCDateTime] = None


class SkillProgress(BaseModel):
    skill: SkillDetail
    unlocked: bool
    passed: bool
    stages: list[StageState]


class ChecksIn(BaseModel):
    checked: list[int]


class MasterySubmission(BaseModel):
    method: Literal["video"]
    video_url: str = ""


class Approval(BaseModel):
    id: str
    dog_id: str
    dog_name: str
    owner_name: str
    owner_email: str
    skill_slug: str
    skill_name: str
    submitted_at: Optional[UTCDateTime] = None
    practice_logs: int
    submission_method: str = ""
    video_url: str = ""


class DecisionIn(BaseModel):
    approve: bool
    feedback: str = Field("", max_length=1000)


class StageEdit(BaseModel):
    number: int
    points: int = Field(ge=0, le=500)
    objectives: str = Field("", max_length=4000)
    instructions: str = Field("", max_length=6000)
    exercises: list[str] = Field(default_factory=list, max_length=20)
    guidance: str = Field("", max_length=4000)


class SkillEdit(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    description: str = Field(min_length=2, max_length=300)
    stages: list[StageEdit]


class UnlockIn(BaseModel):
    skill_slug: str


# ---------- data helpers (lib/progress.py) ----------
def stage_rows(dog_id: str, slug: str) -> dict[int, dict]:
    return {x.stage: row(x) for x in StageProgress.objects.filter(dog_id=dog_id, skill_slug_id=slug)}


def set_stage(dog_id: str, slug: str, n: int, **changes) -> None:
    StageProgress.objects.filter(dog_id=dog_id, skill_slug_id=slug, stage=n).update(updated_at=timezone.now(), **changes)


def set_stage_by_id(stage_id: str, **changes) -> None:
    StageProgress.objects.filter(id=stage_id).update(updated_at=timezone.now(), **changes)


def save_checks(dog_id: str, owner_id: str, slug: str, n: int, checked: list[int], status: str) -> None:
    StageProgress.objects.update_or_create(dog_id=dog_id, skill_slug_id=slug, stage=n, defaults=dict(
        checked=checked, status=status, owner_id=owner_id, updated_at=timezone.now()))


def achieve(user_id: str, dog_id: Optional[str], key: str, badge: str, title: str, detail: str) -> bool:
    try:
        with transaction.atomic():
            Achievement.objects.create(key=key, badge=badge, title=title, detail=detail, user_id=user_id, dog_id=dog_id)
        return True
    except IntegrityError:  # already earned
        return False


def add_pass(dog_id: str, slug: str, source: str) -> bool:
    try:
        with transaction.atomic():
            SkillPass.objects.create(dog_id=dog_id, skill_slug_id=slug, source=source)
        return True
    except IntegrityError:
        return False


def approve_in_person_assessment(dog: dict, slug: str, approved_by: str) -> None:
    """Complete Stage 4 and award its normal rewards after a booked assessment passes."""
    skill = _skill(slug)
    StageProgress.objects.update_or_create(
        dog_id=dog["id"], skill_slug_id=slug, stage=MASTERY,
        defaults={
            "owner_id": dog["owner_id"], "status": "completed", "completed_at": timezone.now(),
            "approved_by_id": approved_by, "feedback": "", "submission_method": "in_person", "video_url": "",
        },
    )
    stage = next(x for x in skill["stages"] if x["number"] == MASTERY)
    _award(dog, f"stage:{dog['id']}:{slug}:{MASTERY}", stage["points"], f"{skill['name']} – {stage['title']}")
    add_pass(dog["id"], slug, "in_person_assessment")
    achieve(dog["owner_id"], dog["id"], f"skill-master:{dog['id']}:{slug}", "skill-master", "Skill Master", skill["name"])


def count_logs(dog_id: str, skill_slug: str) -> int:
    return TrainingLog.objects.filter(is_deleted=False, dog_id=dog_id, skill_slug_id=skill_slug).count()


def _award(dog: dict, key: str, points: int, reason: str) -> None:
    if points > 0:
        award(dog, key, points, reason)  # idempotent: never twice


def _skill(slug: str) -> dict:
    s = get_skill(slug, active_only=True)
    if not s:
        raise ApiError(404, "Skill not found")
    return s


def _checklist(stage: dict) -> list[str]:
    return [e for e in stage.get("exercises", []) if e.strip()] or [FALLBACK_CHECK]


def _progress(dog: dict, skill: dict) -> SkillProgress:
    unlocked = skill["slug"] in unlocked_slugs(dog["id"], list_skills())
    rows = stage_rows(dog["id"], skill["slug"])
    states, prev_done = [], True
    for st in sorted(skill["stages"], key=lambda s: s["number"]):
        n = st["number"]
        r = rows.get(n, {})
        accessible = unlocked and (prev_done if n != STRETCH else rows.get(MASTERY, {}).get("status") == "completed")
        status = r.get("status") or ("available" if accessible else "locked")
        if not accessible and status != "completed":
            status = "locked"
        states.append(StageState(number=n, accessible=accessible, status=status, checked=r.get("checked", []),
                                 checklist=_checklist(st), submission_method=r.get("submission_method", ""),
                                 video_url=r.get("video_url", ""), feedback=r.get("feedback", ""),
                                 completed_at=r.get("completed_at")))
        if n != STRETCH:
            prev_done = status == "completed"
    passed = SkillPass.objects.filter(dog_id=dog["id"], skill_slug_id=skill["slug"]).exists()
    return SkillProgress(skill=SkillDetail(**skill), unlocked=unlocked, passed=passed, stages=states)


def _state(p: SkillProgress, n: int) -> StageState:
    s = next((x for x in p.stages if x.number == n), None)
    if not s:
        raise ApiError(404, "Level not found")
    if not s.accessible:
        raise ApiError(403, "Complete the previous level first" if p.unlocked else "Unlock this skill first")
    return s


def _as_member(request) -> dict:
    return {**request.member, "role": "member"}  # progression is the owner's own; admins act through approvals


# ---------- progression ----------
@endpoint("GET", access="member", response=SkillProgress)
def skill_progress(request, dog_id: str, slug: str):
    return _progress(own_dog(dog_id, request.member), _skill(slug))


@endpoint("PUT", access="member", body=ChecksIn, response=SkillProgress, path={"n": int})
def set_checks(request, dog_id: str, slug: str, n: int):
    dog, skill = own_dog(dog_id, _as_member(request)), _skill(slug)
    s = _state(_progress(dog, skill), n)
    if s.status in ("completed", "pending_approval"):
        raise ApiError(409, "This level is already submitted")
    checked = sorted({i for i in request.payload.checked if 0 <= i < len(s.checklist)})
    save_checks(dog_id, dog["owner_id"], slug, n, checked, "in_progress" if checked else "available")
    return _progress(dog, skill)


@endpoint("POST", access="member", response=SkillProgress, path={"n": int})
def complete_stage(request, dog_id: str, slug: str, n: int):
    dog, skill = own_dog(dog_id, _as_member(request)), _skill(slug)
    s = _state(_progress(dog, skill), n)
    if s.status in ("completed", "pending_approval"):
        raise ApiError(409, "This level is already submitted")
    if len(s.checked) < len(s.checklist):
        raise ApiError(400, "Tick every item on the checklist first")
    if n == MASTERY:
        raise ApiError(400, "Choose an assessment method and submit Stage 4 for review")
    stage = next(x for x in skill["stages"] if x["number"] == n)
    now = timezone.now()
    set_stage(dog_id, slug, n, status="completed", completed_at=now)
    _award(dog, f"stage:{dog_id}:{slug}:{n}", stage["points"], f"{skill['name']} – {stage['title']}")
    if n == STRETCH:
        achieve(dog["owner_id"], dog["id"], f"stretch:{dog_id}:{slug}", "stretch-star", "Stretch Star", skill["name"])
    return _progress(dog, skill)


@endpoint("POST", access="member", body=MasterySubmission, response=SkillProgress, path={"n": int})
def submit_mastery(request, dog_id: str, slug: str, n: int):
    if n != MASTERY:
        raise ApiError(404, "Mastery submission not found")
    dog, skill = own_dog(dog_id, _as_member(request)), _skill(slug)
    s = _state(_progress(dog, skill), n)
    if s.status in ("completed", "pending_approval"):
        raise ApiError(409, "This level is already submitted")
    if len(s.checked) < len(s.checklist):
        raise ApiError(400, "Tick every item on the checklist first")

    method = request.payload.method
    video_url = request.payload.video_url.strip()
    parsed = urlsplit(video_url)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        raise ApiError(400, "Enter a public HTTPS link to your video")

    set_stage(dog_id, slug, n, status="pending_approval", submitted_at=timezone.now(), feedback="",
              submission_method=method, video_url=video_url)
    return _progress(dog, skill)


@endpoint("POST", access="member", response=SkillProgress, path={"n": int})
def undo_stage(request, dog_id: str, slug: str, n: int):
    """Undo an accidental 'Complete level' (or withdraw a Mastery submission). Only the latest step can be undone;
    approved Mastery can only be changed by a trainer."""
    dog, skill = own_dog(dog_id, _as_member(request)), _skill(slug)
    p = _progress(dog, skill)
    s = _state(p, n)
    if n == MASTERY and s.status == "completed":
        raise ApiError(409, "Mastery has been approved by a trainer — contact the Wild Hound team to change it")
    if s.status not in ("completed", "pending_approval"):
        raise ApiError(409, "This level isn't completed")
    if n != STRETCH and [x for x in p.stages if x.number > n and x.number != STRETCH
                         and x.status in ("completed", "pending_approval")]:
        raise ApiError(409, "Undo the later level first")
    set_stage(dog_id, slug, n, status="in_progress", completed_at=None, submitted_at=None,
              submission_method="", video_url="")
    PointsEntry.objects.filter(source_key=f"stage:{dog_id}:{slug}:{n}").delete()
    if n == STRETCH:
        Achievement.objects.filter(key=f"stretch:{dog_id}:{slug}").delete()
    return _progress(dog, skill)


# ---------- admin: Mastery approvals, skill content, manual unlocks ----------
@endpoint("GET", access="admin", response=list[Approval])
def approvals(request):
    rows = StageProgress.objects.filter(stage=MASTERY, status="pending_approval").order_by(
        F("submitted_at").asc(nulls_last=True), "updated_at")
    out = []
    for r in rows:
        dog = m.get_dog(r.dog_id)
        if not dog:
            continue
        owner = User.objects.filter(user_id=dog["owner_id"]).values("first_name", "email").first() or {}
        skill = get_skill(r.skill_slug_id) or {}
        out.append(Approval(id=r.id, dog_id=dog["id"], dog_name=dog["name"], owner_name=first_name(owner),
                            owner_email=owner.get("email", ""), skill_slug=r.skill_slug_id,
                            skill_name=skill.get("name", r.skill_slug_id), submitted_at=r.submitted_at,
                            practice_logs=count_logs(dog["id"], r.skill_slug_id),
                            submission_method=r.submission_method, video_url=r.video_url))
    return out


@endpoint("POST", access="admin", body=DecisionIn, status=204, bare_204=True)
def decide(request, approval_id: str):
    r = StageProgress.objects.filter(id=approval_id, status="pending_approval").first() if m.is_uuid(approval_id) else None
    if r is None:
        raise ApiError(404, "Nothing waiting for approval")
    dog, skill = m.get_dog(r.dog_id), get_skill(r.skill_slug_id)
    if not dog or not skill:
        raise ApiError(404, "Dog or skill no longer exists")
    body = request.payload
    if not body.approve:
        set_stage_by_id(approval_id, status="in_progress", feedback=body.feedback.strip())
        notify(dog["owner_id"], f"{skill['name']} Mastery for {dog['name']} needs a little more work. See the trainer's feedback.",
               f"/skills/{skill['slug']}")
        return None
    set_stage_by_id(approval_id, status="completed", completed_at=timezone.now(), approved_by_id=request.member["user_id"],
                    feedback=body.feedback.strip())
    stage = next(x for x in skill["stages"] if x["number"] == MASTERY)
    _award(dog, f"stage:{dog['id']}:{skill['slug']}:{MASTERY}", stage["points"], f"{skill['name']} – {stage['title']}")
    add_pass(dog["id"], skill["slug"], "mastery_approval")
    achieve(dog["owner_id"], dog["id"], f"skill-master:{dog['id']}:{skill['slug']}", "skill-master", "Skill Master", skill["name"])
    notify(dog["owner_id"], f"{dog['name']} passed {skill['name']}! Skill Master earned.", f"/skills/{skill['slug']}")
    return None


@endpoint("PUT", access="admin", body=SkillEdit, response=SkillDetail)
def edit_skill(request, slug: str):
    skill, body = _skill(slug), request.payload
    edits = {s.number: s for s in body.stages}
    stages = []
    for st in skill["stages"]:
        e = edits.get(st["number"])
        stages.append({**st, **(e.model_dump(exclude={"number"}) if e else {})})
    Skill.objects.filter(slug=slug).update(name=body.name.strip(), description=body.description.strip(), stages=stages)
    return SkillDetail(**{**skill, "name": body.name.strip(), "description": body.description.strip(),
                          "stages": [Stage(**s) for s in stages]})


@endpoint("POST", access="admin", body=UnlockIn, status=201)
def admin_unlock(request, dog_id: str):
    """Manual unlock (e.g. hill-walk freebie or goodwill). Awards the unlock points once."""
    dog = m.get_dog(dog_id)
    skill = _skill(request.payload.skill_slug)
    if not dog:
        raise ApiError(404, "Dog not found")
    if skill.get("default_unlocked"):
        raise ApiError(409, "This skill is already open to every dog")
    if not unlock(dog, skill["slug"], "admin", granted_by=request.member["user_id"]):
        raise ApiError(409, "Already unlocked for this dog")
    _award(dog, f"unlock:{dog_id}:{skill['slug']}", int(get_config().get("unlock_skill_points", 10)), f"Unlocked {skill['name']}")
    notify(dog["owner_id"], f"{skill['name']} is now unlocked for {dog['name']}.", f"/skills/{skill['slug']}")
    return {"ok": True}


urlpatterns = [
    api_path("dogs/<str:dog_id>/skills/<str:slug>/progress", skill_progress),
    api_path("dogs/<str:dog_id>/skills/<str:slug>/stages/<str:n>/checks", set_checks),
    api_path("dogs/<str:dog_id>/skills/<str:slug>/stages/<str:n>/complete", complete_stage),
    api_path("dogs/<str:dog_id>/skills/<str:slug>/stages/<str:n>/submit-mastery", submit_mastery),
    api_path("dogs/<str:dog_id>/skills/<str:slug>/stages/<str:n>/undo", undo_stage),
    api_path("admin/approvals", approvals),
    api_path("admin/approvals/<str:approval_id>", decide),
    api_path("admin/skills/<str:slug>", edit_skill),
    api_path("admin/dogs/<str:dog_id>/unlocks", admin_unlock),
]
