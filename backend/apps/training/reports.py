"""Stage 3: admin reporting (members, payments, progress, reward claims) and CSV exports. Same numbers and files as
routers/reports.py. Payment figures read the existing payment_transactions table (Stripe itself moves in Stage 5)."""
import csv
import io
from datetime import datetime, timedelta, timezone

from django.db.models import F
from django.http import HttpResponse

from apps.accounts import members as m
from apps.core.api import ApiError, api_path, api_re_path, endpoint, row
from apps.data.models import Dog, PaymentTransaction, PointsEntry, RewardClaim, Skill, SkillPass, StageProgress, TrainingLog, User
from models.ops import ClaimsReport, CountRow, MembersReport, PaymentsReport, ProgressReport, ReportSummary

OPEN_CLAIMS = ["requested", "processing", "dispatched"]
KINDS = {"membership": "Membership", "skill_unlock": "Skill unlocks", "shop": "Shop orders"}


def _people() -> list[dict]:
    return [row(u) for u in User.objects.filter(m.in_env()).order_by("created_at")]


def _dogs(owner_ids: list[str]) -> list[dict]:
    return [row(d) for d in Dog.objects.filter(owner_id__in=set(owner_ids)).order_by("created_at")] if owner_ids else []


def _stage_rows(dog_ids: list[str], status: str, max_stage=None) -> list[dict]:
    qs = StageProgress.objects.filter(dog_id__in=dog_ids, status=status).order_by(
        F("submitted_at").asc(nulls_last=True), "updated_at")
    if max_stage is not None:
        qs = qs.filter(stage__lte=max_stage)
    return list(qs.values("dog_id", "stage", "skill_slug_id")) if dog_ids else []


def _claims(dog_ids: list[str]) -> list[dict]:
    return [row(c) for c in RewardClaim.objects.filter(dog_id__in=dog_ids).order_by("-created_at")] if dog_ids else []


def _counts(values: list[str]) -> list[CountRow]:
    out: dict[str, int] = {}
    for v in values:
        out[v] = out.get(v, 0) + 1
    return [CountRow(label=k, count=n) for k, n in sorted(out.items(), key=lambda kv: -kv[1])]


@endpoint("GET", access="admin", response=ReportSummary)
def summary(request):
    now = datetime.now(timezone.utc)
    since = now - timedelta(days=30)
    people = _people()
    uids = [p["user_id"] for p in people]
    dogs = _dogs(uids)
    dog_ids = [d["id"] for d in dogs]
    statuses = [p.get("membership_status") or "none" for p in people]
    members = MembersReport(
        total=len(people),
        new_30d=sum(1 for p in people if p.get("created_at") and p["created_at"] >= since),
        pending_deletion=sum(1 for p in people if p.get("deletion_scheduled_for")),
        by_status=_counts(statuses))
    paid = [row(t) for t in PaymentTransaction.objects.filter(user_id__in=uids, payment_status="paid").order_by("-created_at")] if uids else []
    cents = lambda t: int(t.get("amount_paid_cents") or t.get("amount_cents") or 0)  # noqa: E731
    payments = PaymentsReport(
        live=True, active_subscriptions=statuses.count("active"),
        note="First payments only: membership renewals are collected by Stripe and shown in your Stripe Dashboard.",
        revenue_30d_gbp=sum(cents(t) for t in paid if t.get("created_at") and t["created_at"] >= since) / 100,
        revenue_total_gbp=sum(cents(t) for t in paid) / 100, paid_count=len(paid),
        by_kind=_counts([KINDS.get(t.get("kind"), "Other") for t in paid]))
    done = _stage_rows(dog_ids, "completed")
    names = dict(Skill.objects.values_list("slug", "name"))
    logs = list(TrainingLog.objects.filter(owner_id__in=uids, is_deleted=False, date__gte=since.date())
                .values_list("duration_min", flat=True)[:200000]) if uids else []
    progress = ProgressReport(
        dogs=len(dogs),
        levels_completed=sum(1 for r in done if r["stage"] <= 4),
        skills_passed=SkillPass.objects.filter(dog_id__in=dog_ids).count() if dog_ids else 0,
        pending_approvals=len(_stage_rows(dog_ids, "pending_approval")),
        logs_30d=len(logs),
        minutes_30d=sum(int(x or 0) for x in logs),
        top_skills=_counts([names.get(r["skill_slug_id"], r["skill_slug_id"]) for r in done])[:5])
    claims = _claims(dog_ids)
    claim_report = ClaimsReport(total=len(claims), open=sum(1 for c in claims if c["status"] in OPEN_CLAIMS),
                                by_status=_counts([c["status"] for c in claims]))
    return ReportSummary(generated_at=now, members=members, payments=payments, progress=progress, claims=claim_report)


def _csv(name: str, header: list[str], rows: list[list]) -> HttpResponse:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(header)
    for r in rows:
        # neutralise spreadsheet formula injection
        w.writerow([("'" + v) if isinstance(v, str) and v[:1] in ("=", "+", "-", "@", "\t", "\r") else v for v in r])
    resp = HttpResponse(buf.getvalue().encode(), content_type="text/csv; charset=utf-8")
    resp["Content-Disposition"] = f'attachment; filename="wild-hound-{name}.csv"'
    return resp


def _d(v) -> str:
    return v.strftime("%Y-%m-%d") if isinstance(v, datetime) else (v or "")


@endpoint("GET", access="admin")
def export_csv(request, kind: str):
    people = _people()
    uids = [p["user_id"] for p in people]
    dogs = _dogs(uids)
    owners = {p["user_id"]: p for p in people}
    if kind == "members":
        counts: dict[str, int] = {}
        for d in dogs:
            counts[d["owner_id"]] = counts.get(d["owner_id"], 0) + 1
        return _csv(kind, ["First name", "Last name", "Email", "Country", "Role", "Membership", "Dogs", "Joined", "Deletion scheduled"],
                    [[p.get("first_name", ""), p.get("last_name", ""), p.get("email", ""), p.get("country", ""),
                      p.get("role", ""), p.get("membership_status", "none"), counts.get(p["user_id"], 0),
                      _d(p.get("created_at")), _d(p.get("deletion_scheduled_for"))] for p in people])
    if kind == "progress":
        dog_ids = [d["id"] for d in dogs]
        levels: dict[str, int] = {}
        for r in _stage_rows(dog_ids, "completed", max_stage=4):
            levels[r["dog_id"]] = levels.get(r["dog_id"], 0) + 1
        passed: dict[str, int] = {}
        for dog_id in SkillPass.objects.filter(dog_id__in=dog_ids).values_list("dog_id", flat=True):
            passed[dog_id] = passed.get(dog_id, 0) + 1
        pts: dict[str, int] = {}
        for dog_id, p in PointsEntry.objects.filter(dog_id__in=dog_ids).values_list("dog_id", "points"):
            pts[dog_id] = pts.get(dog_id, 0) + p
        name = lambda o: " ".join(filter(None, [o.get("first_name"), o.get("last_name")]))  # noqa: E731
        return _csv(kind, ["Dog", "Breed", "Owner", "Owner email", "Points", "Levels completed", "Skills passed"],
                    [[d["name"], d.get("breed", ""), name(owners.get(d["owner_id"], {})),
                      owners.get(d["owner_id"], {}).get("email", ""), pts.get(d["id"], 0), levels.get(d["id"], 0),
                      passed.get(d["id"], 0)] for d in dogs])
    if kind == "claims":
        dog_names = {d["id"]: d["name"] for d in dogs}
        return _csv(kind, ["Claimed", "Reward", "Dog", "Owner email", "Status", "Note"],
                    [[_d(c.get("created_at")), c.get("title", ""), dog_names.get(c["dog_id"], ""),
                      owners.get(c["owner_id"], {}).get("email", ""), c["status"], c.get("note", "")]
                     for c in _claims(list(dog_names))])
    raise ApiError(404, "Unknown report")


urlpatterns = [
    api_path("admin/reports/summary", summary),
    api_re_path(r"admin/reports/(?P<kind>[^/]+)\.csv", export_csv),
]
