"""Stage 3: reward administration. Same rules and answers as routers/rewards.py (admin section)."""
from typing import Literal, Optional

from django.utils import timezone
from pydantic import BaseModel, Field

from apps.accounts import members as m
from apps.core.api import ApiError, api_path, endpoint, row
from apps.core.notify import first_name, notify
from apps.data.models import Dog, Milestone, RewardClaim, User
from models.core import UTCDateTime

ClaimStatus = Literal["requested", "processing", "dispatched", "fulfilled", "cancelled"]


class Address(BaseModel):  # = routers/rewards.py Address
    name: str = Field(min_length=2, max_length=80)
    line1: str = Field(min_length=2, max_length=120)
    line2: str = Field("", max_length=120)
    city: str = Field(min_length=2, max_length=60)
    postcode: str = Field(min_length=4, max_length=10)


class Claim(BaseModel):  # = routers/rewards.py Claim
    id: str
    dog_id: Optional[str] = None
    dog_name: str = ""
    owner_id: str
    owner_name: str = ""
    owner_email: str = ""
    milestone_key: str
    title: str
    reward: str
    physical: bool
    address: Optional[Address] = None
    status: ClaimStatus
    note: str = ""
    created_at: UTCDateTime
    updated_at: Optional[UTCDateTime] = None


class ClaimUpdate(BaseModel):
    status: ClaimStatus
    note: str = Field("", max_length=500)


class MilestoneEdit(BaseModel):
    title: str = Field(min_length=2, max_length=80)
    threshold: Optional[int] = Field(None, ge=1, le=100000)
    reward: str = Field(min_length=2, max_length=200)


@endpoint("GET", access="admin", response=list[Claim])
def admin_claims(request):
    claims = [row(c) for c in RewardClaim.objects.order_by("-created_at")]
    dogs = {d.id: d.name for d in Dog.objects.filter(id__in={c["dog_id"] for c in claims if c["dog_id"]})}
    owners = {u["user_id"]: u for u in User.objects.filter(user_id__in={c["owner_id"] for c in claims})
              .values("user_id", "first_name", "email")}
    return [Claim(**c, dog_name=dogs.get(c["dog_id"], "(all dogs)" if c["dog_id"] is None else "(removed)"), owner_name=first_name(owners.get(c["owner_id"])),
                  owner_email=(owners.get(c["owner_id"]) or {}).get("email", "")) for c in claims]


@endpoint("PATCH", access="admin", body=ClaimUpdate, status=204)
def update_claim(request, claim_id: str):
    c = RewardClaim.objects.filter(id=claim_id).first() if m.is_uuid(claim_id) else None
    if c is None:
        raise ApiError(404, "Claim not found")
    body = request.payload
    RewardClaim.objects.filter(id=claim_id).update(status=body.status, note=body.note.strip(), updated_at=timezone.now())
    if body.status in ("dispatched", "fulfilled") and body.status != c.status:
        notify(c.owner_id, f"Your “{c.title}” reward is {body.status}.", "/rewards")


@endpoint("PUT", access="admin", body=MilestoneEdit, status=204)
def edit_milestone(request, key: str):
    ms = Milestone.objects.filter(key=key).first()
    if ms is None:
        raise ApiError(404, "Milestone not found")
    body = request.payload
    if ms.kind == "rank" and body.threshold is None:
        raise ApiError(400, "Rank milestones need a points threshold")
    Milestone.objects.filter(key=key).update(title=body.title.strip(), reward=body.reward.strip(),
                                             threshold=body.threshold if ms.kind == "rank" else None)


urlpatterns = [
    api_path("admin/reward-claims", admin_claims),
    api_path("admin/reward-claims/<str:claim_id>", update_claim),
    api_path("admin/milestones/<str:key>", edit_milestone),
]
