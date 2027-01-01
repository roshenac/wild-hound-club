"""Sign-up switch + interest waiting list (used while new sign-ups are closed)."""
from typing import Literal, Optional

from pydantic import BaseModel, EmailStr, Field, field_validator

from models.core import UTCDateTime
from models.names import capitalize_name


class ConfirmMissingInvitation(BaseModel):
    confirmation: str = Field(min_length=1, max_length=256)
    confirmed_missing: Literal[True]


class SignupStatus(BaseModel):
    open: bool


class WaitlistIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    email: EmailStr
    postcode: str = Field("", max_length=10)
    dogs: str = Field("", max_length=200)  # e.g. "Bramble, 2yo spaniel"
    interests: str = Field("", max_length=500)

    @field_validator("name", "postcode", "dogs", "interests")
    @classmethod
    def _strip(cls, v: str) -> str:
        return v.strip()


class WaitlistOut(BaseModel):
    ok: bool
    already: bool = False


class WaitlistEntry(BaseModel):
    id: str
    name: str
    email: str
    postcode: str = ""
    dogs: str = ""
    interests: str = ""
    created_at: UTCDateTime
    has_account: bool = False


class WaitlistArea(BaseModel):
    district: str  # postcode district, e.g. "S10"
    lat: float
    lng: float
    count: int  # people on the list in this district
    nearby: int  # people on the list within PACK_RADIUS_KM (incl. this district)
    pack_ready: bool  # enough people nearby to start a pack
    names: list[str]


class WaitlistMap(BaseModel):
    areas: list[WaitlistArea]
    unplaced: int  # entries with no or unknown postcode
    radius_km: int
    min_pack: int


class RegistrationRequestIn(BaseModel):
    first_name: str = Field(min_length=1, max_length=80)
    last_name: str = Field("", max_length=80)
    email: EmailStr

    @field_validator("first_name", "last_name")
    @classmethod
    def _strip(cls, v: str) -> str:
        return capitalize_name(v)


class RegistrationRequest(BaseModel):
    id: str
    first_name: str
    last_name: str = ""
    email: str
    status: Literal["pending", "approved", "denied"]
    created_at: UTCDateTime
    reviewed_at: Optional[UTCDateTime] = None
    reviewed_by: Optional[str] = None

    @field_validator("first_name", "last_name")
    @classmethod
    def _capitalise_names(cls, value: str) -> str:
        return capitalize_name(value)


class SignupAdmin(BaseModel):
    open: bool
    waitlist: list[WaitlistEntry]
    registration_requests: list[RegistrationRequest] = Field(default_factory=list)
    closed_since: Optional[UTCDateTime] = None
