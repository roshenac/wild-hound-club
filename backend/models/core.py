import re
import uuid
from datetime import date, datetime, timezone
from typing import Literal, Optional
from urllib.parse import urlparse

from typing import Annotated

from pydantic import computed_field, AfterValidator, BaseModel, Field, field_validator, model_validator
from models.names import capitalize_name

# Datetimes are stored as UTC; tag any naive value so JSON always carries the offset.
UTCDateTime = Annotated[datetime, AfterValidator(lambda d: d if d.tzinfo else d.replace(tzinfo=timezone.utc))]

MembershipStatus = Literal["none", "active", "past_due", "cancelled", "expired"]


# ---------- Profile ----------
class Profile(BaseModel):
    user_id: str
    email: str = ""
    first_name: str = ""
    last_name: str = ""
    phone: str = ""
    country: str = ""
    instagram_handle: str = ""
    role: str
    membership_status: MembershipStatus = "none"
    membership_provider: str = "none"
    membership_renews_at: Optional[UTCDateTime] = None
    created_at: Optional[UTCDateTime] = None
    deletion_requested_at: Optional[UTCDateTime] = None
    deletion_scheduled_for: Optional[UTCDateTime] = None
    membership_cancels_at_period_end: bool = False
    photo_path: Optional[str] = Field(None, exclude=True)

    @computed_field
    @property
    def has_photo(self) -> bool:
        return bool(self.photo_path)

    @field_validator("first_name", "last_name")
    @classmethod
    def _capitalise_names(cls, value: str) -> str:
        return capitalize_name(value)


class ProfileUpdate(BaseModel):
    first_name: str = Field("", max_length=60)
    last_name: str = Field("", max_length=60)
    phone: str = Field("", max_length=30)
    country: str = Field("", max_length=60)
    instagram_handle: str = Field("", max_length=30)

    @field_validator("first_name", "last_name")
    @classmethod
    def _capitalise_names(cls, value: str) -> str:
        return capitalize_name(value)

    @field_validator("instagram_handle")
    @classmethod
    def _instagram_handle(cls, value: str) -> str:
        value = value.strip().removeprefix("@").strip()
        if value and not re.fullmatch(r"[A-Za-z0-9._]{1,30}", value):
            raise ValueError("Enter an Instagram handle using letters, numbers, periods or underscores")
        return value


# ---------- Dogs ----------
class DogIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    breed: str = Field("", max_length=80)
    date_of_birth: Optional[date] = None

    @field_validator("name", "breed")
    @classmethod
    def _strip(cls, v: str) -> str:
        return v.strip()

    @field_validator("name")
    @classmethod
    def _not_blank(cls, v: str) -> str:
        if not v:
            raise ValueError("Please enter your dog's name")
        return v

    @field_validator("date_of_birth")
    @classmethod
    def _not_future(cls, v: Optional[date]) -> Optional[date]:
        if v and v > datetime.now(timezone.utc).date():
            raise ValueError("Date of birth cannot be in the future")
        return v


class Dog(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    owner_id: str
    name: str
    breed: str = ""
    date_of_birth: Optional[date] = None
    has_photo: bool = False
    created_at: UTCDateTime = Field(default_factory=lambda: datetime.now(timezone.utc))


# ---------- Catalogue ----------
class Stage(BaseModel):
    number: int
    title: str
    points: int
    optional: bool = False
    objectives: str = ""
    instructions: str = ""
    exercises: list[str] = []
    guidance: str = ""


SkillStatus = Literal["locked", "not_started", "in_progress", "passed"]


class SkillCard(BaseModel):
    slug: str
    order: int
    name: str
    description: str
    requires_all_previous: bool
    status: SkillStatus
    is_favourite: bool = False


class FavouriteIn(BaseModel):
    favourite: bool


class SkillDetail(BaseModel):
    slug: str
    order: int
    name: str
    description: str
    requires_all_previous: bool = False
    stages: list[Stage]


class Milestone(BaseModel):
    key: str
    order: int
    title: str
    threshold: Optional[int] = None
    reward: str
    kind: Literal["rank", "special"]


class AppConfig(BaseModel):
    membership_price_gbp: float
    skill_unlock_price_gbp: float
    walk_price_gbp: float
    assessment_price_gbp: float
    unlock_skill_points: int
    membership_points: int
    walk_booking_points: int
    reward_delivery_note: str = ""
    shop_visible: bool = False
    adventures_visible: bool = False
    rewards_visible: bool = False
    ad_banner_enabled: bool = False
    ad_banner_label: Literal["advertisement", "recommendation"] = "advertisement"
    ad_banner_title: str = ""
    ad_banner_text: str = ""
    ad_banner_url: str = ""


class AdBannerIn(BaseModel):
    enabled: bool = False
    label: Literal["advertisement", "recommendation"] = "advertisement"
    title: str = Field("", max_length=100)
    text: str = Field("", max_length=240)
    url: str = Field("", max_length=500)

    @field_validator("title", "text", "url")
    @classmethod
    def _strip_ad_field(cls, value: str) -> str:
        return value.strip()

    @model_validator(mode="after")
    def _valid_enabled_ad(self):
        if self.enabled:
            parts = urlparse(self.url)
            if not self.title or parts.scheme not in ("http", "https") or not parts.netloc:
                raise ValueError("An enabled advert needs a title and an http(s) destination URL")
        return self


class ShopVisibilityIn(BaseModel):
    visible: bool


class AdventuresVisibilityIn(BaseModel):
    visible: bool


# ---------- Overview ----------
class SkillRef(BaseModel):
    slug: str
    name: str
    description: str = ""


class RankInfo(BaseModel):
    title: Optional[str] = None
    threshold: int = 0


class NextRank(BaseModel):
    title: str
    threshold: int
    points_to_go: int


class Activity(BaseModel):
    assessments_booked: int = 0
    walks_booked: int = 0
    walks_attended: int = 0
    skills_passed: int = 0


class Overview(BaseModel):
    dog_id: str
    points: int
    rank: RankInfo
    next_rank: Optional[NextRank] = None
    progress_pct: int
    skills_unlocked: int
    skills_total: int
    unlocked_skills: list[SkillRef]
    activity: Activity


# ---------- Admin ----------
class MemberRow(BaseModel):
    access_state: str = "active"
    user_id: str
    email: str = ""
    first_name: str = ""
    last_name: str = ""
    instagram_handle: str = ""
    role: str
    membership_status: MembershipStatus = "none"
    dog_count: int = 0
    created_at: Optional[UTCDateTime] = None
    deletion_scheduled_for: Optional[UTCDateTime] = None

    @field_validator("first_name", "last_name")
    @classmethod
    def _capitalise_names(cls, value: str) -> str:
        return capitalize_name(value)


class MembersResponse(BaseModel):
    roles: list[str]
    members: list[MemberRow]


class RoleIn(BaseModel):
    role: str
