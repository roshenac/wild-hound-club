"""Explore adventures + Find Your Pack (profiles, monthly matching, pack chat)."""
from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator

from models.core import UTCDateTime

Difficulty = Literal["easy", "moderate", "challenging"]
Availability = Literal["weekday_mornings", "weekday_evenings", "weekends"]
Interest = Literal["hill_walks", "woodland", "beaches", "mantrailing", "training", "social"]
Temperament = Literal["calm", "some_reactivity", "reactive"]
PackStatus = Literal["draft", "approved", "rejected", "superseded"]


class AdventureIn(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    area: str = Field("", max_length=120)
    terrain: str = Field("", max_length=120)
    difficulty: Difficulty = "moderate"
    distance_km: float = Field(0, ge=0, le=100)
    duration_hours: float = Field(0, ge=0, le=24)
    dog_suitability: str = Field("", max_length=300)
    description: str = Field("", max_length=3000)
    map_url: str = Field("", max_length=500)
    image_file_id: Optional[str] = None
    active: bool = True
    lat: Optional[float] = Field(None, ge=49, le=61.5)   # UK map pin
    lng: Optional[float] = Field(None, ge=-9, le=2.5)
    route: list[tuple[float, float]] = Field(default_factory=list, max_length=2000)  # walking route [lat, lng] points (from GPX)

    @field_validator("map_url")
    @classmethod
    def _https(cls, v: str) -> str:
        v = v.strip()
        if v and not v.startswith("https://"):
            raise ValueError("Map link must start with https://")
        return v


class Adventure(AdventureIn):
    seed_key: Optional[str] = None
    id: str
    created_at: UTCDateTime
    is_favourite: bool = False
    rating_avg: Optional[float] = None  # approved reviews only
    rating_count: int = 0


class PackProfileIn(BaseModel):
    opted_in: bool = False
    postcode: str = Field("", max_length=8)
    included_dog_ids: list[str] = Field(default_factory=list, max_length=10)
    availability: list[Availability] = Field(default_factory=list, max_length=3)
    interests: list[Interest] = Field(default_factory=list, max_length=6)
    temperament: Temperament = "calm"
    good_with_dogs: bool = True
    behaviour_notes: str = Field("", max_length=500)
    share_behaviour: bool = False
    bio: str = Field("", max_length=300)

    @field_validator("postcode")
    @classmethod
    def _pc(cls, v: str) -> str:
        return v.strip().upper()


class PackProfile(PackProfileIn):
    updated_at: Optional[UTCDateTime] = None


class PackDog(BaseModel):
    name: str
    breed: str = ""


class PackMember(BaseModel):
    user_id: str
    first_name: str
    area: str = ""
    bio: str = ""
    dogs: list[PackDog] = []
    temperament: Optional[Temperament] = None  # only when shared (always for admins)
    behaviour_notes: str = ""
    is_me: bool = False
    waiting_since: Optional[str] = None  # admin view: month they first missed out on a pack (matched first next run)


class MeetingPoint(BaseModel):
    kind: Literal["adventure", "area"]
    name: str
    lat: float
    lng: float
    adventure_id: Optional[str] = None
    max_km: float  # furthest any member lives from it


class Pack(BaseModel):
    id: str
    name: str
    month: str
    status: PackStatus
    reasons: list[str] = []
    members: list[PackMember]
    created_at: UTCDateTime
    meeting_point: Optional[MeetingPoint] = None


class RunOut(BaseModel):
    month: str
    drafts: int
    matched: int
    unmatched: int


class PackMessage(BaseModel):
    id: str
    pack_id: str
    user_id: str
    author_name: str
    text: str
    is_me: bool
    created_at: UTCDateTime
    photo_ids: list[str] = []
    walk_title: str = ""


class PackMessageIn(BaseModel):
    text: str = Field(min_length=1, max_length=1000)


class ReportIn(BaseModel):
    reason: str = Field(min_length=1, max_length=300)


WalkResponse = Literal["in", "maybe", "out"]


class PackWalkIn(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    start_at: UTCDateTime
    meeting_point: str = Field("", max_length=200)
    adventure_id: Optional[str] = None
    note: str = Field("", max_length=500)


class WalkReply(BaseModel):
    user_id: str
    first_name: str
    response: WalkResponse


class PackWalk(BaseModel):
    id: str
    pack_id: str
    title: str
    start_at: UTCDateTime
    meeting_point: str = ""
    adventure_id: Optional[str] = None
    adventure_title: str = ""
    adventure_lat: Optional[float] = None
    adventure_lng: Optional[float] = None
    note: str = ""
    created_by: str
    created_by_name: str
    is_mine: bool
    my_response: Optional[WalkResponse] = None
    replies: list[WalkReply] = []
    cancelled: bool = False


class RespondIn(BaseModel):
    response: WalkResponse
