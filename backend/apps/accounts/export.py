"""GDPR data export: a copy of everything the app stores about one member, section for section the same as the
FastAPI export (routers/me.py export_my_data). Other members' data is never included."""
from django.db.models import F

from apps.accounts.members import dog_out, dogs_of
from apps.core.api import row
from apps.data.models import (Achievement, AdventureFavourite, AdventureReview, DogPackingChecklist, EmergencyPlan, EventBooking, File,
                              MedicalCard, Notification, PackingChecklist, PackMessage, PackProfile, PackWalk,
                              PaymentTransaction, PodCheckin, PodMember, PodMessage, RewardClaim, ShopOrder,
                              ShopOrderLine, SkillPass, SkillUnlock, StageProgress, PointsEntry, TrainingLog)
from models.core import Dog, Profile

LIMIT = 10000


def _rows(qs) -> list[dict]:
    return [row(x) for x in qs]


def _training_logs(uid: str) -> list[dict]:
    logs = [{**row(x), "date": x.date.isoformat(), "media": []} for x in
            TrainingLog.objects.filter(owner_id=uid, is_deleted=False).order_by("-date", "-created_at")[:100000]]
    by_id = {d["id"]: d for d in logs}
    if by_id:
        for fid, log_id, ctype in File.objects.filter(log_id__in=list(by_id), is_deleted=False) \
                .order_by("created_at").values_list("id", "log_id", "content_type"):
            by_id[log_id]["media"].append({"id": fid, "content_type": ctype})
    return logs


def _shop_orders(uid: str) -> list[dict]:
    orders = list(ShopOrder.objects.filter(user_id=uid).order_by("-created_at")[:LIMIT])
    lines: dict[str, list] = {o.id: [] for o in orders}
    for ln in ShopOrderLine.objects.filter(order_id__in=list(lines)).order_by("position"):
        lines[ln.order_id].append(ln)
    out = []
    for o in orders:
        d = row(o)
        out.append({**d, "user_id": d["user_id"] or "",
                    "lines": [{"product_id": ln.product_id or "", "size": ln.size, "name": ln.name,
                               "quantity": ln.quantity, "unit_gbp": ln.unit_pence / 100} for ln in lines[o.id]],
                    "subtotal_gbp": d["subtotal_pence"] / 100, "delivery_gbp": d["delivery_pence"] / 100,
                    "total_gbp": d["total_pence"] / 100})
    return out


def _payments(uid: str) -> list[dict]:
    out = []
    for d in _rows(PaymentTransaction.objects.filter(user_id=uid).order_by("-created_at")):
        d = {**d, "lines": (d.get("meta") or {}).get("lines", [])}
        out.append({k: v for k, v in d.items() if not k.startswith("fulfil_")})  # internal fulfilment state
    return out


def build_export(member: dict) -> dict:
    uid = member["user_id"]
    dogs = dogs_of(uid)
    ids = [d["id"] for d in dogs]
    return {
        "profile": Profile(**member).model_dump(mode="json"),
        "dogs": [Dog(**dog_out(d)).model_dump(mode="json") for d in dogs],
        "event_bookings": _rows(EventBooking.objects.filter(owner_id=uid).order_by("created_at")[:LIMIT]),
        "skill_unlocks": _rows(SkillUnlock.objects.filter(dog_id__in=ids)),
        "points_ledger": _rows(PointsEntry.objects.filter(owner_id=uid).order_by("-created_at")),
        "reward_claims": _rows(RewardClaim.objects.filter(owner_id=uid).order_by("-created_at")),
        "training_logs": _training_logs(uid),
        "stage_progress": _rows(StageProgress.objects.filter(dog_id__in=ids)
                                .order_by(F("submitted_at").asc(nulls_last=True), "updated_at")),
        "skill_passes": _rows(SkillPass.objects.filter(dog_id__in=ids)),
        "achievements": _rows(Achievement.objects.filter(user_id=uid).order_by("-created_at")),
        "shop_orders": _shop_orders(uid),
        "payments": _payments(uid),
        "medical_cards": _rows(MedicalCard.objects.filter(user_id=uid)[:LIMIT]),
        "emergency_plan": _rows(EmergencyPlan.objects.filter(user_id=uid)[:LIMIT]),
        "packing_checklist": _rows(PackingChecklist.objects.filter(user_id=uid)[:LIMIT]),
        "dog_packing_checklists": _rows(DogPackingChecklist.objects.filter(dog_id__in=ids)[:LIMIT]),
        "pack_profile": _rows(PackProfile.objects.filter(user_id=uid)[:LIMIT]),
        "pack_messages": _rows(PackMessage.objects.filter(user_id=uid, is_deleted=False)[:LIMIT]),
        "pack_walks_proposed": _rows(PackWalk.objects.filter(created_by=uid)[:LIMIT]),
        "pod_memberships": _rows(PodMember.objects.filter(user_id=uid)[:LIMIT]),
        "pod_checkins": _rows(PodCheckin.objects.filter(user_id=uid)[:LIMIT]),
        "pod_messages": _rows(PodMessage.objects.filter(user_id=uid, is_deleted=False)[:LIMIT]),
        "walk_reviews": _rows(AdventureReview.objects.filter(user_id=uid)[:LIMIT]),
        "adventure_favourites": _rows(AdventureFavourite.objects.filter(user_id=uid)[:LIMIT]),
        "notifications": _rows(Notification.objects.filter(user_id=uid)[:LIMIT]),
    }
