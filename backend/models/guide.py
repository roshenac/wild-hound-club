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
    dog_id: Optional[str] = None


class ChecklistQuery(BaseModel):
    dog_id: Optional[str] = None


class EmergencyPlan(BaseModel):
    vet_name: str = Field("", max_length=120)
    vet_phone: str = Field("", max_length=30, pattern=r"^[0-9+()\- ]*$")
    ice_name: str = Field("", max_length=120)
    ice_phone: str = Field("", max_length=30, pattern=r"^[0-9+()\- ]*$")
    route: str = Field("", max_length=300)
    parking: str = Field("", max_length=200)
    grid_ref: str = Field("", max_length=60)
    dog_notes: str = Field("", max_length=500)
    finish_time: str = Field("", max_length=40)


PHONE = r"^[0-9+()\- ]*$"


class MedicalCard(BaseModel):
    microchip: str = Field("", max_length=30, pattern=r"^[0-9A-Za-z ]*$")
    owner_phone: str = Field("", max_length=30, pattern=PHONE)
    insurer: str = Field("", max_length=80)
    policy_no: str = Field("", max_length=40)
    allergies: str = Field("", max_length=200)
    medication: str = Field("", max_length=200)
    conditions: str = Field("", max_length=300)


class MedicalCardIn(MedicalCard):
    # Vet details live on the owner's emergency plan; saving them here updates the plan too.
    vet_name: Optional[str] = Field(None, max_length=120)
    vet_phone: Optional[str] = Field(None, max_length=30, pattern=PHONE)


class MedicalCardOut(MedicalCard):
    dog_id: str
    dog_name: str
    breed: str = ""
    date_of_birth: Optional[str] = None
    vet_name: str = ""
    vet_phone: str = ""


class EmergencyPlanOut(EmergencyPlan):
    updated_at: Optional[str] = None
