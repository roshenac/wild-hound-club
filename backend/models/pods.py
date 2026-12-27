import uuid
from datetime import date, datetime, timezone
from typing import Literal, Optional
from urllib.parse import urlsplit

from pydantic import BaseModel, Field, field_validator

from models.core import UTCDateTime

POD_CATEGORIES = [
    "Loose Lead Walking", "Recall", "Confidence Building",
    "Calm Around Distractions", "Enrichment", "Outdoor Adventure Skills",
]
PodStatus = Literal["open", "active", "completed", "cancelled"]
Outcome = Literal["great", "good", "tough"]


class PodIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    objective: str = Field(min_length=5, max_length=600)
    category: str
    skill_slug: Optional[str] = None
    start_date: date
    duration_weeks: int = Field(4, ge=1, le=12)
    capacity: int = Field(5, ge=3, le=5)
    weekly_target_sessions: int = Field(3, ge=1, le=14)

    @field_validator("category")
    @classmethod
    def _cat(cls, v: str) -> str:
        if v not in POD_CATEGORIES:
            raise ValueError("Unknown pod category")
        return v


class PodSummary(BaseModel):
    id: str
    name: str
    objective: str
    category: str
    skill_slug: Optional[str] = None
    start_date: date
    end_date: date
    duration_weeks: int
    capacity: int
    weekly_target_sessions: int
    status: PodStatus
    current_week: int  # 0 before start
    member_count: int
    participation_pct: int
    is_member: bool = False
    my_dog_id: Optional[str] = None
    my_completed: bool = False
    eligible_dog_ids: list[str] = []  # caller's dogs that have this pod's skill unlocked (can join with)


class PodMemberDog(BaseModel):
    id: str
    name: str
    breed: str = ""
    has_photo: bool = False


class PodMemberView(BaseModel):
    user_id: str
    first_name: str
    is_me: bool
    dog: Optional[PodMemberDog] = None
    share_progress: bool
    progress_visible: bool
    checkins_done: Optional[int] = None
    sessions_logged: Optional[int] = None
    completed: Optional[bool] = None


class CheckIn(BaseModel):
    id: str
    week: int
    sessions_done: int
    confidence: int
    note: str = ""
    created_at: UTCDateTime


class PodDetail(PodSummary):
    members: list[PodMemberView]
    my_share_progress: bool = True
    my_checkins: list[CheckIn] = []
    current_week_checked_in: bool = False


class JoinIn(BaseModel):
    dog_id: str


class ShareIn(BaseModel):
    share_progress: bool


class CheckInIn(BaseModel):
    sessions_done: int = Field(ge=0, le=50)
    confidence: int = Field(ge=1, le=5)
    note: str = Field("", max_length=1000)


class TrainingLogIn(BaseModel):
    date: date
    duration_min: int = Field(ge=1, le=600)
    outcome: Outcome
    location: str = Field("", max_length=120)
    notes: str = Field("", max_length=2000)
    video_url: str = Field("", max_length=2048)

    @field_validator("video_url")
    @classmethod
    def _http_video_url(cls, v: str) -> str:
        value = v.strip()
        if value:
            parsed = urlsplit(value)
            if parsed.scheme not in {"http", "https"} or not parsed.netloc:
                raise ValueError("Enter a valid external video link")
        return value

    @field_validator("date")
    @classmethod
    def _past(cls, v: date) -> date:
        if v > datetime.now(timezone.utc).date():
            raise ValueError("Session date cannot be in the future")
        return v


class PracticeLogIn(TrainingLogIn):
    dog_id: str
    skill_slug: Optional[str] = None
    stage: Optional[int] = Field(None, ge=1, le=5)


class TrainingLog(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    owner_id: str
    owner_name: str = ""
    dog_id: str
    dog_name: str = ""
    pod_id: Optional[str] = None
    skill_slug: Optional[str] = None
    stage: Optional[int] = None
    date: date
    duration_min: int
    outcome: Outcome
    location: str = ""
    notes: str = ""
    video_url: str = ""
    created_at: UTCDateTime = Field(default_factory=lambda: datetime.now(timezone.utc))


class MessageIn(BaseModel):
    text: str = Field(min_length=1, max_length=2000)


class PodMessage(BaseModel):
    id: str
    pod_id: str
    user_id: str
    author_name: str
    text: str = ""
    media_id: Optional[str] = None
    media_type: Optional[str] = None
    is_me: bool = False
    created_at: UTCDateTime


class ReportIn(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


class Report(BaseModel):
    id: str
    kind: Literal["pod_message", "pack_message"]
    target_id: str
    pod_id: str
    pod_name: str = ""
    reporter_id: str
    reporter_email: str = ""
    reason: str
    message_text: str = ""
    message_author: str = ""
    media_types: list[str] = Field(default_factory=list)
    status: Literal["open", "dismissed", "removed"]
    created_at: UTCDateTime


class ResolveIn(BaseModel):
    action: Literal["dismiss", "remove_message"]


class AssignIn(BaseModel):
    user_id: str
    dog_id: str


class Notification(BaseModel):
    id: str
    text: str
    link: str = ""
    read: bool = False
    created_at: UTCDateTime
