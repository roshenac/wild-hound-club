"""Stage 4: pod administration and chat moderation (pods and packs). Same rules and answers as routers/pods.py.
Pod housekeeping (minimum size, an open pod per skill) is a scheduled job: it stays on FastAPI's loop until the
Stage 6 job cut-over moves it to Celery, so it never runs twice."""
import uuid
from datetime import datetime, timezone

from apps.accounts import members as m
from apps.core.api import ApiError, api_path, endpoint, row
from apps.core.notify import first_name, notify
from apps.community.pods import active_members, add_member, get_pod, get_pod_detail, set_membership, summary, timing
from apps.data.models import Pack, PackMessage, Pod, PodMember, PodMessage, Report as ReportRow, User
from apps.training.catalogue import get_skill
from models.pods import AssignIn, PodDetail, PodIn, PodSummary, Report, ResolveIn

POD_FIELDS = ("name", "objective", "category", "start_date", "duration_weeks", "capacity", "weekly_target_sessions")


@endpoint("GET", access="admin", response=list[PodDetail])
def admin_pods(request):
    pods = Pod.objects.filter(is_deleted=False).order_by("-start_date").values_list("id", flat=True)[:500]
    return [get_pod_detail.fn(request, pid) for pid in pods]


@endpoint("POST", access="admin", body=PodIn, response=PodSummary, status=201)
def create_pod(request):
    body, admin = request.payload, request.member
    if body.skill_slug and not get_skill(body.skill_slug):
        raise ApiError(404, "Skill not found")
    doc = {"id": str(uuid.uuid4()), **body.model_dump(), "start_date": body.start_date.isoformat(),
           "cancelled": False, "created_by": admin["user_id"], "created_at": datetime.now(timezone.utc)}
    Pod.objects.create(id=doc["id"], skill_slug_id=body.skill_slug, cancelled=False, created_by=admin["user_id"],
                       created_at=doc["created_at"], **{k: getattr(body, k) for k in POD_FIELDS})
    return summary(doc, admin, [])


@endpoint("PUT", access="admin", body=PodIn, response=PodSummary)
def update_pod(request, pod_id: str):
    body = request.payload
    pod = get_pod(pod_id)
    if not pod:
        raise ApiError(404, "Pod not found")
    if body.capacity < len(active_members(pod_id)):
        raise ApiError(400, "Capacity can't be below the current number of members")
    changes = {**body.model_dump(), "start_date": body.start_date.isoformat()}
    Pod.objects.filter(id=pod_id).update(skill_slug_id=body.skill_slug, **{k: getattr(body, k) for k in POD_FIELDS})
    return summary({**pod, **changes}, request.member)


@endpoint("POST", access="admin", status=204, bare_204=True)
def cancel_pod(request, pod_id: str):
    pod = get_pod(pod_id)
    if not pod:
        raise ApiError(404, "Pod not found")
    Pod.objects.filter(id=pod_id).update(cancelled=True)
    for x in active_members(pod_id):
        notify(x["user_id"], f"The training pod “{pod['name']}” has been cancelled.", "/connect")


@endpoint("DELETE", access="admin", status=204, bare_204=True)
def delete_pod(request, pod_id: str):
    """Remove a pod that isn't running (upcoming, cancelled or finished). Graduates keep their certificates."""
    pod = get_pod(pod_id)
    if not pod:
        raise ApiError(404, "Pod not found")
    status, _w, _e = timing(pod)
    if status == "active" and not pod.get("cancelled"):
        raise ApiError(409, "This pod is running — cancel it first, then delete it")
    for x in active_members(pod_id):
        if status != "completed":
            notify(x["user_id"], f"The training pod “{pod['name']}” has been removed.", "/connect")
    PodMember.objects.filter(pod_id=pod_id, status="active", completed_at__isnull=True).update(status="removed")
    Pod.objects.filter(id=pod_id).update(is_deleted=True, deleted_at=datetime.now(timezone.utc))


@endpoint("POST", access="admin", body=AssignIn, status=201)
def assign_member(request, pod_id: str):
    pod = get_pod(pod_id)
    if not pod:
        raise ApiError(404, "Pod not found")
    add_member(pod, request.payload.user_id, request.payload.dog_id)
    notify(request.payload.user_id, f"You've been added to the training pod “{pod['name']}”.", f"/connect/pods/{pod_id}")
    return {"ok": True}


@endpoint("DELETE", access="admin", status=204, bare_204=True)
def remove_member(request, pod_id: str, user_id: str):
    if not set_membership(pod_id, user_id, status="removed", left_at=datetime.now(timezone.utc)):
        raise ApiError(404, "Member not in pod")


# ---------- moderation (pod and pack chat) ----------
def _one(model, pk, **filters):
    if not m.is_uuid(pk):
        return {}
    x = model.objects.filter(id=pk, **filters).first()
    return row(x) if x else {}


def _report_target(rep: dict) -> tuple[dict, dict]:
    """(message, pod-or-pack) a report points at."""
    if rep.get("kind") == "pack_message":
        return _one(PackMessage, rep["target_id"]), _one(Pack, rep["pod_id"])
    return _one(PodMessage, rep["target_id"]), _one(Pod, rep["pod_id"])


@endpoint("GET", access="admin", response=list[Report])
def list_reports(request):
    out = []
    for d in [row(x) for x in ReportRow.objects.order_by("-created_at")[:500]]:
        msg, group = _report_target(d)
        rep = User.objects.filter(user_id=d["reporter_id"]).values("email").first() or {}
        author = User.objects.filter(user_id=msg.get("user_id")).values("first_name", "email").first() if msg else None
        out.append(Report(**d, pod_name=group.get("name", ""), reporter_email=rep.get("email", ""),
                          message_text=msg.get("text", "") or ("[media]" if msg.get("media_id") else ""),
                          message_author=first_name(author) if author else ""))
    return out


@endpoint("POST", access="admin", body=ResolveIn, status=204, bare_204=True)
def resolve_report(request, report_id: str):
    rep = _one(ReportRow, report_id)
    if not rep:
        raise ApiError(404, "Report not found")
    if request.payload.action == "remove_message":
        (PackMessage if rep.get("kind") == "pack_message" else PodMessage).objects.filter(id=rep["target_id"]).update(is_deleted=True)
    ReportRow.objects.filter(id=report_id).update(status="removed" if request.payload.action == "remove_message" else "dismissed")


urlpatterns = [
    api_path("admin/pods", admin_pods, create_pod),
    api_path("admin/pods/<str:pod_id>", update_pod, delete_pod),
    api_path("admin/pods/<str:pod_id>/cancel", cancel_pod),
    api_path("admin/pods/<str:pod_id>/members", assign_member),
    api_path("admin/pods/<str:pod_id>/members/<str:user_id>", remove_member),
    api_path("admin/reports", list_reports),
    api_path("admin/reports/<str:report_id>/resolve", resolve_report),
]
