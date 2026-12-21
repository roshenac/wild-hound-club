"""Trail-Ready Dog Starter Guide: members-only PDF + tickable packing checklist."""

from typing import Optional

from pydantic import BaseModel, Field


class ChecklistItem(BaseModel):
    id: str
    label: str


class ChecklistGroup(BaseModel):
    title: str
    items: list[ChecklistItem]


class ChecklistSection(BaseModel):
    key: str
    title: str
    groups: list[ChecklistGroup]


class PackingChecklist(BaseModel):
    sections: list[ChecklistSection]
    checked: list[str]


class ChecklistIn(BaseModel):
    checked: list[str] = Field(default_factory=list, max_length=200)


class EmergencyPlan(BaseModel):
    vet_name: str = Field("", max_length=120)
    vet_phone: str = Field("", max_length=30, pattern=r"^[0-9+()\- ]*$")
    ice_name: str = Field("", max_length=120)
    ice_phone: str = Field("", max_length=30, pattern=r"^[0-9+()\- ]*$")
    route: str = Field("", max_length=300)
    parking: str = Field("", max_length=200)
    grid_ref: str = Field("", max_length=60)
    dog_notes: str = Field("", max_length=500)


class EmergencyPlanOut(EmergencyPlan):
    updated_at: Optional[str] = None
