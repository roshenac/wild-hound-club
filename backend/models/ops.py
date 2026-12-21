"""Phase 6: editable About content, admin file library and reporting."""
from typing import Optional

from pydantic import BaseModel, Field, field_validator

from models.core import UTCDateTime


class AboutSection(BaseModel):
    id: str = Field(min_length=1, max_length=40, pattern=r"^[a-z0-9-]+$")
    title: str = Field(min_length=1, max_length=120)
    body: str = Field("", max_length=5000)
    file_id: Optional[str] = None
    file_name: str = ""
    file_type: str = ""

    @field_validator("title", "body")
    @classmethod
    def _strip(cls, v: str) -> str:
        return v.strip()


class AboutContent(BaseModel):
    sections: list[AboutSection]
    updated_at: Optional[UTCDateTime] = None


class AboutIn(BaseModel):
    sections: list[AboutSection] = Field(max_length=30)


class AdminFile(BaseModel):
    id: str
    name: str
    content_type: str
    size: int
    url: str
    created_at: UTCDateTime


# ---------- Reports ----------
class CountRow(BaseModel):
    label: str
    count: int


class MembersReport(BaseModel):
    total: int
    new_30d: int
    pending_deletion: int
    by_status: list[CountRow]


class PaymentsReport(BaseModel):
    live: bool = False
    active_subscriptions: int
    note: str
    revenue_30d_gbp: float = 0
    revenue_total_gbp: float = 0
    paid_count: int = 0
    by_kind: list[CountRow] = []


class ProgressReport(BaseModel):
    dogs: int
    levels_completed: int
    skills_passed: int
    pending_approvals: int
    logs_30d: int
    minutes_30d: int
    top_skills: list[CountRow]


class ClaimsReport(BaseModel):
    total: int
    open: int
    by_status: list[CountRow]


class ReportSummary(BaseModel):
    generated_at: UTCDateTime
    members: MembersReport
    payments: PaymentsReport
    progress: ProgressReport
    claims: ClaimsReport
