"""Phase 5: hill walks and assessment days."""
from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator

from models.core import UTCDateTime

EventKind = Literal["walk", "assessment", "workshop"]
EventSource = Literal["official", "community"]
BookingStatus = Literal["pending_payment", "confirmed", "cancelled"]
AssessmentResult = Literal["passed", "not_yet"]


class EventIn(BaseModel):
    kind: EventKind
    title: str = Field(min_length=1, max_length=120)
    description: str = Field("", max_length=2000)
    location: str = Field("", max_length=200)
    lat: Optional[float] = Field(default=None, ge=-90, le=90)
    lng: Optional[float] = Field(default=None, ge=-180, le=180)
    start_at: UTCDateTime
    duration_min: int = Field(120, ge=15, le=720)
    capacity: int = Field(10, ge=1, le=200)
    distance_km: Optional[float] = Field(default=None, ge=0.1, le=100)
    difficulty: str = Field("", max_length=40)
    dog_suitability: str = Field("", max_length=500)
    lead_requirements: str = Field("", max_length=500)
    price_gbp: Optional[float] = Field(default=None, ge=0, le=5000)
    skill_slug: Optional[str] = None  # walks unlock a skill; assessments evaluate one skill

    @field_validator("title", "description", "location")
    @classmethod
    def _strip(cls, v: str) -> str:
        return v.strip()


class Event(BaseModel):
    id: str
    kind: EventKind
    source: EventSource = "official"
    title: str
    description: str = ""
    location: str = ""
    lat: Optional[float] = None
    lng: Optional[float] = None
    start_at: UTCDateTime
    duration_min: int
    capacity: int
    distance_km: Optional[float] = None
    difficulty: str = ""
    dog_suitability: str = ""
    lead_requirements: str = ""
    skill_slug: Optional[str] = None
    skill_name: str = ""
    price_gbp: float
    member_free: bool
    cancelled: bool = False
    spots_left: int
    booked_dog_ids: list[str] = []  # the signed-in member's dogs already booked
    can_manage: bool = False


class EventReportIn(BaseModel):
    reason: str = Field(min_length=3, max_length=120)
    details: str = Field("", max_length=1000)


class EventReportRow(BaseModel):
    id: str
    event_id: str
    event_title: str
    reporter_id: str
    reason: str
    details: str = ""
    created_at: UTCDateTime


class EventReportStatusIn(BaseModel):
    status: Literal["dismissed"]


class BookIn(BaseModel):
    dog_id: str
    origin_url: str = Field(max_length=300)
    terms_version: str = Field("", max_length=20)
    admin_free: bool = False  # admins only: confirm without payment


class BookOut(BaseModel):
    status: Literal["confirmed", "checkout"]
    checkout_url: Optional[str] = None
    booking_id: str


class Booking(BaseModel):
    id: str
    kind: EventKind
    event_id: str
    event_title: str
    start_at: UTCDateTime
    location: str = ""
    dog_id: str
    dog_name: str = ""
    owner_name: str = ""
    owner_email: str = ""
    status: BookingStatus
    paid: bool = False
    amount_gbp: float = 0
    refunded: bool = False
    attended: Optional[bool] = None
    result: Optional[AssessmentResult] = None
    event_cancelled: bool = False
    created_at: UTCDateTime


class CancelOut(BaseModel):
    refunded: bool
    message: str


class AttendanceIn(BaseModel):
    attended: Optional[bool] = None
    result: Optional[AssessmentResult] = None


class AssessmentWaitlistStatus(BaseModel):
    joined: bool
    event_available: bool = False


class AssessmentWaitlistRow(BaseModel):
    id: str
    dog_id: str
    dog_name: str
    owner_name: str
    owner_email: str
    skill_slug: str
    skill_name: str
    created_at: UTCDateTime
