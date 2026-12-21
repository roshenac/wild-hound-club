"""Walk reviews: members rate an adventure and share tips; admins approve before others see them."""
from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator

from models.core import UTCDateTime

ReviewStatus = Literal["pending", "approved", "rejected"]


class ReviewIn(BaseModel):
    rating: int = Field(ge=1, le=5)
    text: str = Field("", max_length=1500)
    tip: str = Field("", max_length=300)
    dog_id: Optional[str] = None

    @field_validator("text", "tip")
    @classmethod
    def _strip(cls, v: str) -> str:
        return v.strip()


class Review(BaseModel):
    id: str
    adventure_id: str
    author_name: str = ""
    dog_name: str = ""
    rating: int
    text: str = ""
    tip: str = ""
    status: ReviewStatus
    admin_note: str = ""
    mine: bool = False
    created_at: UTCDateTime


class AdminReview(Review):
    adventure_title: str = ""
    author_email: str = ""


class ReviewDecision(BaseModel):
    status: Literal["approved", "rejected"]
    note: str = Field("", max_length=300)
