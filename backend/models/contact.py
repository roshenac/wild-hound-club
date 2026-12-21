"""Contact form on About & FAQ — messages are emailed to the club inbox (CONTACT_EMAIL) and kept for reference."""
from typing import Literal

from pydantic import BaseModel, EmailStr, Field, field_validator

ContactTopic = Literal["general", "membership", "booking", "shop", "training", "other"]


class ContactIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    email: EmailStr
    topic: ContactTopic = "general"
    message: str = Field(min_length=10, max_length=3000)

    @field_validator("name", "message")
    @classmethod
    def _strip(cls, v: str) -> str:
        return v.strip()


class ContactOut(BaseModel):
    id: str
    sent: bool
