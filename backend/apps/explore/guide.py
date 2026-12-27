"""Members-only Trail-Ready Dog Starter Guide: PDF download, a per-member tickable packing list, the emergency plan and
each dog's medical card. Same contract as FastAPI's routers/guide.py; the checklist itself is FastAPI's own list."""
from datetime import datetime, timezone

from django.db import IntegrityError, transaction
from django.http import HttpResponse

from apps.accounts import members as m
from apps.core.api import ApiError, api_path, endpoint, row
from apps.data.models import DogPackingChecklist as DogListRow, EmergencyPlan as PlanRow, MedicalCard as CardRow, PackingChecklist as ListRow
from models.guide import ChecklistIn, ChecklistQuery, EmergencyPlan, EmergencyPlanOut, MedicalCard, MedicalCardIn, MedicalCardOut, PackingChecklist
from apps.explore.checklist import GUIDE_PDF, SECTIONS, VALID_IDS

PLAN_FIELDS = list(EmergencyPlan.model_fields)
CARD_FIELDS = list(MedicalCard.model_fields)


def _upsert(model, keys: dict, data: dict) -> None:
    data = {**data, "updated_at": datetime.now(timezone.utc)}
    for _ in range(2):
        try:
            with transaction.atomic():
                if not model.objects.filter(**keys).update(**data):
                    model.objects.create(**keys, **data)
            return
        except IntegrityError:  # a simultaneous first save: the second becomes an update
            continue


def _first(model, **f) -> dict:
    r = model.objects.filter(**f).first()
    return row(r) if r else {}


def _guide_member(request) -> dict:
    me = request.member
    if not (me.get("membership_status") in ("active", "past_due") or me.get("role") == "admin"):
        raise ApiError(403, "The Trail-Ready guide and packing list are for Wild Hound Club members")
    return me


@endpoint("GET", access="member", response=PackingChecklist, query=ChecklistQuery)
def get_checklist(request):
    me = _guide_member(request)
    checked = list(_first(ListRow, user_id=me["user_id"]).get("checked") or [])
    if not request.params.dog_id:  # legacy clients keep using their original member-wide checklist
        return PackingChecklist(sections=SECTIONS, checked=[item for item in checked if item in VALID_IDS])
    dog = _own_dog(request.params.dog_id, me)
    shared = [item for item in checked if item in VALID_IDS and not item.startswith("dog.")]
    dog_checked = list(_first(DogListRow, dog_id=dog["id"]).get("checked") or [])
    shared.extend(item for item in dog_checked if item in VALID_IDS and item.startswith("dog."))
    return PackingChecklist(sections=SECTIONS, checked=shared)


@endpoint("PUT", access="member", body=ChecklistIn, response=PackingChecklist)
def save_checklist(request):
    me = _guide_member(request)
    checked = sorted({i for i in request.payload.checked if i in VALID_IDS})
    if not request.payload.dog_id:  # legacy clients keep using their original member-wide checklist
        _upsert(ListRow, {"user_id": me["user_id"]}, {"checked": checked})
        return PackingChecklist(sections=SECTIONS, checked=checked)
    dog = _own_dog(request.payload.dog_id, me)
    shared = [item for item in checked if not item.startswith("dog.")]
    _upsert(ListRow, {"user_id": me["user_id"]}, {"checked": shared})
    dog_checked = [item for item in checked if item.startswith("dog.")]
    _upsert(DogListRow, {"dog_id": dog["id"]}, {"checked": dog_checked})
    shared.extend(dog_checked)
    return PackingChecklist(sections=SECTIONS, checked=shared)


@endpoint("GET", access="member")
def download_guide(request):
    _guide_member(request)
    if not GUIDE_PDF.exists():
        raise ApiError(503, "The guide isn't available right now")
    resp = HttpResponse(GUIDE_PDF.read_bytes(), content_type="application/pdf")
    resp["Content-Disposition"] = 'attachment; filename="Wild-Hound-Club-Trail-Ready-Dog-Starter-Guide.pdf"'
    resp["Cache-Control"] = "private, no-store"
    return resp


@endpoint("GET", access="member", response=EmergencyPlanOut)
def get_plan(request):
    doc = _first(PlanRow, user_id=request.member["user_id"])
    ts = doc.get("updated_at")
    return EmergencyPlanOut(**{k: doc.get(k, "") for k in PLAN_FIELDS}, updated_at=ts.isoformat() if ts else None)


@endpoint("PUT", access="member", body=EmergencyPlan, response=EmergencyPlanOut)
def save_plan(request):
    uid = request.member["user_id"]
    data = {k: v.strip() for k, v in request.payload.model_dump().items()}
    _upsert(PlanRow, {"user_id": uid}, data)
    ts = _first(PlanRow, user_id=uid).get("updated_at") or datetime.now(timezone.utc)
    return EmergencyPlanOut(**data, updated_at=ts.isoformat())


def _own_dog(dog_id: str, me: dict) -> dict:
    dog = m.get_dog(dog_id, owner_id=me["user_id"])
    if not dog or dog.get("is_deleted"):
        raise ApiError(404, "Dog not found")
    return dog


def _card_out(dog: dict, me: dict) -> MedicalCardOut:
    doc = _first(CardRow, dog_id=dog["id"], user_id=me["user_id"])
    plan = _first(PlanRow, user_id=me["user_id"])
    dob = dog.get("date_of_birth")
    return MedicalCardOut(**{k: doc.get(k, "") for k in CARD_FIELDS}, dog_id=dog["id"], dog_name=dog["name"], breed=dog.get("breed", ""),
                          date_of_birth=str(dob)[:10] if dob else None, vet_name=plan.get("vet_name", ""), vet_phone=plan.get("vet_phone", ""))


@endpoint("GET", access="member", response=MedicalCardOut)
def get_card(request, dog_id: str):
    return _card_out(_own_dog(dog_id, request.member), request.member)


@endpoint("PUT", access="member", body=MedicalCardIn, response=MedicalCardOut)
def save_card(request, dog_id: str):
    me = request.member
    dog = _own_dog(dog_id, me)
    raw = request.payload.model_dump()
    sent = {k: raw.pop(k, None) for k in ("vet_name", "vet_phone")}  # optional: left out = keep the plan's vet
    vet = {k: v.strip() for k, v in sent.items() if v is not None}
    if vet:
        _upsert(PlanRow, {"user_id": me["user_id"]}, vet)  # only the vet fields change
    _upsert(CardRow, {"dog_id": dog["id"]}, {k: v.strip() for k, v in raw.items()} | {"user_id": me["user_id"]})
    return _card_out(dog, me)


urlpatterns = [
    api_path("guide/checklist", get_checklist, save_checklist),
    api_path("guide/download", download_guide),
    api_path("guide/emergency-plan", get_plan, save_plan),
    api_path("guide/medical-card/<str:dog_id>", get_card, save_card),
]
