"""Hourly pod housekeeping, same rules as FastAPI's routers/pods.py: pods reaching their start date with fewer than two
members are cancelled and everyone is moved to the next pod for that skill; every skill always has an upcoming pod."""
import uuid
from datetime import date, datetime, timedelta, timezone

from apps.community.pods import _d, _today, active_members, add_member, set_membership
from apps.core.api import ApiError, row
from apps.core.notify import notify
from apps.data.models import Pod
from apps.training.catalogue import list_skills

MIN_POD = 2
AUTO_WEEKS, AUTO_CAPACITY, AUTO_TARGET = 4, 5, 3
SKILL_CATEGORY = {
    "loose-lead-legends": "Loose Lead Walking", "close-and-behind": "Loose Lead Walking",
    "reliable-recalls": "Recall", "emergency-stop-check-in": "Recall",
    "livestock-calm": "Calm Around Distractions", "polite-passes-dogs": "Calm Around Distractions",
    "polite-passes-people": "Calm Around Distractions", "food-manners": "Calm Around Distractions",
    "settle-and-wait": "Confidence Building", "crate-or-car-calm": "Confidence Building",
    "handling-and-vet-confidence": "Confidence Building", "muzzle-training": "Confidence Building",
}


def _next_start(after: date) -> date:
    """The first Monday at least a week after `after`, so people have time to join."""
    d = after + timedelta(days=7)
    return d + timedelta(days=(7 - d.weekday()) % 7)


def _live():
    return Pod.objects.filter(is_deleted=False, cancelled=False)


def skill_pods(slug: str, exclude: str = "") -> list[dict]:
    qs = _live().filter(skill_slug=slug)
    if exclude:
        qs = qs.exclude(id=exclude)
    return [row(p) for p in qs.order_by("start_date")]


def open_pod_for(skill: dict, exclude: str = "") -> dict:
    """An upcoming pod for this skill with a free place; creates one if needed."""
    today = _today()
    for pod in skill_pods(skill["slug"], exclude=exclude):
        if _d(pod["start_date"]) > today and len(active_members(pod["id"])) < pod["capacity"]:
            return pod
    starts = [_d(p["start_date"]) for p in skill_pods(skill["slug"])]
    start = _next_start(max([today, *[s for s in starts if s > today]]))
    doc = {"id": str(uuid.uuid4()), "name": f"{skill['name']} Pod — {start.strftime('%-d %b')}",
           "objective": f"Work through {skill['name']} together: {skill.get('description', '')}".strip()[:600],
           "category": SKILL_CATEGORY.get(skill["slug"], "Outdoor Adventure Skills"), "skill_slug": skill["slug"],
           "start_date": start.isoformat(), "duration_weeks": AUTO_WEEKS, "capacity": AUTO_CAPACITY,
           "weekly_target_sessions": AUTO_TARGET, "cancelled": False, "auto_created": True,
           "created_by": "system", "created_at": datetime.now(timezone.utc)}
    Pod.objects.create(**_pod_fields(doc, start))
    return doc


def _pod_fields(doc: dict, start: date) -> dict:
    cols = {f.name: f.attname for f in Pod._meta.concrete_fields} | {f.attname: f.attname for f in Pod._meta.concrete_fields}
    return {cols[k]: (start if k == "start_date" else v) for k, v in doc.items() if k in cols}


def pod_housekeeping() -> dict:
    today = _today()
    skills = {s["slug"]: s for s in list_skills()}
    moved = cancelled = 0
    # 1) pods that have reached their start date with fewer than 2 members: move everyone to the next pod for that skill
    # only pods starting now (today, or yesterday if a run was missed) — pods already under way keep running
    due = [row(p) for p in _live().filter(min_checked=False, start_date__gte=today - timedelta(days=1), start_date__lte=today)]
    for pod in due:
        members = active_members(pod["id"])
        if len(members) >= MIN_POD or pod.get("skill_slug") not in skills:
            Pod.objects.filter(id=pod["id"]).update(min_checked=True)
            continue
        # claim the pod first: a second run at the same time finds nothing to do
        if not Pod.objects.filter(id=pod["id"], min_checked=False).update(cancelled=True, min_checked=True, cancel_reason="not_enough_members"):
            continue
        cancelled += 1
        for mem in members:
            set_membership(pod["id"], mem["user_id"], active_only=False, status="moved")
            target = open_pod_for(skills[pod["skill_slug"]], exclude=pod["id"])
            try:
                add_member(target, mem["user_id"], mem["dog_id"])
                msg = (f"Not enough members joined “{pod['name']}”, so we've moved you to “{target['name']}”, "
                       f"starting {_d(target['start_date']).strftime('%-d %B')}.")
                moved += 1
            except ApiError:
                msg = f"Not enough members joined “{pod['name']}”, so it won't run. Join another pod from Connect."
            notify(mem["user_id"], msg, f"/connect/pods/{target['id']}")
    # 2) every skill always has at least one upcoming pod open to join
    for skill in skills.values():
        open_pod_for(skill)
    return {"cancelled": cancelled, "moved": moved}
