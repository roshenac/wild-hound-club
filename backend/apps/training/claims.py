"""Stage 3: a member claims a reward, and downloads a Skill Master certificate. Same rules and answers as
routers/rewards.py (claim) and routers/training.py (certificate)."""
from typing import Optional

from django.db import IntegrityError, transaction
from django.http import HttpResponse
from django.utils import timezone
from pydantic import BaseModel

from apps.core.api import ApiError, api_path, endpoint, row
from apps.core.certificate import render_certificate
from apps.data.models import Milestone, RewardClaim, SkillPass, User
from apps.training.admin_rewards import Address
from apps.training.catalogue import get_skill
from apps.training.dog_views import RewardState, dog_points, eligibility, own_dog, physical as is_physical
from apps.training.stages import achieve


class ClaimIn(BaseModel):  # = routers/rewards.py ClaimIn
    address: Optional[Address] = None


@endpoint("POST", access="member", body=ClaimIn, response=RewardState)
def claim_reward(request, dog_id: str, key: str):
    dog = own_dog(dog_id, {**request.member, "role": "member"})
    ms = Milestone.objects.filter(key=key, active=True).first()
    if ms is None:
        raise ApiError(404, "Reward not found")
    m = row(ms)
    ok, _ = eligibility(m, dog, dog_points(dog_id))
    if not ok:
        raise ApiError(403, "This reward isn't unlocked yet")
    body = request.payload
    physical = is_physical(m["reward"])
    if physical and not body.address:
        raise ApiError(400, "Please add a UK delivery address for this reward")
    now = timezone.now()
    status = "requested" if physical else "fulfilled"
    try:
        with transaction.atomic():  # unique dog + milestone: a reward is claimed once
            RewardClaim.objects.create(dog_id=dog_id, owner_id=dog["owner_id"], milestone_key_id=key, title=m["title"],
                                       reward=m["reward"], physical=physical,
                                       address=body.address.model_dump() if physical and body.address else None,
                                       status=status, note="", created_at=now, updated_at=now)
    except IntegrityError:
        raise ApiError(409, "Already claimed")
    achieve(dog["owner_id"], dog["id"], f"reward:{dog_id}:{key}", f"reward-{key}", m["title"], m["reward"])
    return RewardState(**m, physical=physical, eligible=True, claim_status=status, claimed_at=now)


@endpoint("GET", access="member")
def skill_certificate(request, dog_id: str, slug: str):
    """Skill Master certificate for the caller's own dog once all four formal levels are complete."""
    me = request.member
    dog = own_dog(dog_id, me)
    skill = get_skill(slug)
    passed = SkillPass.objects.filter(dog_id=dog_id, skill_slug_id=slug).first()
    if not skill:
        raise ApiError(404, "Skill not found")
    if not passed:
        raise ApiError(403, "The certificate unlocks once all four levels of this skill are complete")
    owner_doc = me if dog["owner_id"] == me["user_id"] else (
        User.objects.filter(user_id=dog["owner_id"]).values("first_name", "last_name").first() or {})
    owner = " ".join(x for x in [owner_doc.get("first_name"), owner_doc.get("last_name")] if x) or "their owner"
    pdf = render_certificate(
        dog_name=dog["name"], owner_name=owner, pod_name=skill["name"],
        category="Level 1 Foundation · Level 2 Developing · Level 3 Advanced · Level 4 Mastery", weeks=0,
        completed_at=passed.created_at or timezone.now(), certificate_id=passed.id,
        line=f"trained by {owner}, has mastered all four levels of the skill", badge="SKILL MASTER")
    safe = "".join(ch for ch in dog["name"] if ch.isalnum() or ch in "-_") or "dog"
    resp = HttpResponse(pdf, content_type="application/pdf")
    resp["Content-Disposition"] = f'attachment; filename="wild-hound-{slug}-{safe}.pdf"'
    return resp


urlpatterns = [
    api_path("dogs/<str:dog_id>/rewards/<str:key>/claim", claim_reward),
    api_path("dogs/<str:dog_id>/skills/<str:slug>/certificate", skill_certificate),
]
