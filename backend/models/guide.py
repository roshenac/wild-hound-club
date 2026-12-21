"""Trail-Ready Dog Starter Guide: members-only PDF + tickable packing checklist."""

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
