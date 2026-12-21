"""Admin reporting: members, payments, progress and reward claims (+ CSV exports)."""
import csv
import io
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Response

from lib.auth import IN_ENV, require_role
from lib.db import db
from models.ops import (ClaimsReport, CountRow, MembersReport, PaymentsReport, ProgressReport, ReportSummary)

router = APIRouter(prefix="/admin/reports")
OPEN_CLAIMS = ["requested", "processing", "dispatched"]


async def _people() -> list[dict]:
    return await db.users.find(IN_ENV, {"_id": 0}).to_list(20000)


async def _dogs(owner_ids: list[str]) -> list[dict]:
    return await db.dogs.find({"owner_id": {"$in": owner_ids}}, {"_id": 0}).to_list(50000)


def _counts(values: list[str]) -> list[CountRow]:
    out: dict[str, int] = {}
    for v in values:
        out[v] = out.get(v, 0) + 1
    return [CountRow(label=k, count=n) for k, n in sorted(out.items(), key=lambda kv: -kv[1])]


@router.get("/summary", response_model=ReportSummary)
async def summary(_: dict = Depends(require_role("admin"))):
    now = datetime.now(timezone.utc)
    since = now - timedelta(days=30)
    people = await _people()
    uids = [p["user_id"] for p in people]
    dogs = await _dogs(uids)
    dog_ids = [d["id"] for d in dogs]

    def _aware(d):
        return d if d is None or d.tzinfo else d.replace(tzinfo=timezone.utc)

    statuses = [p.get("membership_status") or "none" for p in people]
    members = MembersReport(
        total=len(people),
        new_30d=sum(1 for p in people if p.get("created_at") and _aware(p["created_at"]) >= since),
        pending_deletion=sum(1 for p in people if p.get("deletion_scheduled_for")),
        by_status=_counts(statuses),
    )
    active = statuses.count("active")
    paid = await db.payment_transactions.find({"user_id": {"$in": uids}, "payment_status": "paid"},
                                              {"_id": 0, "kind": 1, "amount_paid_cents": 1, "amount_cents": 1, "created_at": 1}).to_list(100000)
    cents = lambda t: int(t.get("amount_paid_cents") or t.get("amount_cents") or 0)  # noqa: E731
    kinds = {"membership": "Membership", "skill_unlock": "Skill unlocks", "shop": "Shop orders"}
    payments = PaymentsReport(
        live=True, active_subscriptions=active,
        note="First payments only: membership renewals are collected by Stripe and shown in your Stripe Dashboard.",
        revenue_30d_gbp=sum(cents(t) for t in paid if t.get("created_at") and _aware(t["created_at"]) >= since) / 100,
        revenue_total_gbp=sum(cents(t) for t in paid) / 100, paid_count=len(paid),
        by_kind=_counts([kinds.get(t.get("kind"), "Other") for t in paid]))

    done = await db.stage_progress.find({"dog_id": {"$in": dog_ids}, "status": "completed"},
                                        {"_id": 0, "skill_slug": 1, "stage": 1}).to_list(200000)
    passes = await db.skill_passes.find({"dog_id": {"$in": dog_ids}}, {"_id": 0, "skill_slug": 1}).to_list(50000)
    names = {s["slug"]: s["name"] for s in await db.skills.find({}, {"_id": 0, "slug": 1, "name": 1}).to_list(100)}
    logs = await db.training_logs.find({"owner_id": {"$in": uids}, "is_deleted": {"$ne": True},
                                        "date": {"$gte": since.date().isoformat()}},
                                       {"_id": 0, "duration_min": 1}).to_list(200000)
    progress = ProgressReport(
        dogs=len(dogs),
        levels_completed=sum(1 for r in done if r["stage"] <= 4),
        skills_passed=len(passes),
        pending_approvals=await db.stage_progress.count_documents({"dog_id": {"$in": dog_ids}, "status": "pending_approval"}),
        logs_30d=len(logs),
        minutes_30d=sum(int(l.get("duration_min") or 0) for l in logs),
        top_skills=_counts([names.get(r["skill_slug"], r["skill_slug"]) for r in done])[:5],
    )

    claims = await db.reward_claims.find({"dog_id": {"$in": dog_ids}}, {"_id": 0, "status": 1}).to_list(50000)
    claim_report = ClaimsReport(total=len(claims), open=sum(1 for c in claims if c["status"] in OPEN_CLAIMS),
                                by_status=_counts([c["status"] for c in claims]))
    return ReportSummary(generated_at=now, members=members, payments=payments, progress=progress, claims=claim_report)


def _csv(name: str, header: list[str], rows: list[list]) -> Response:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(header)
    for r in rows:
        # neutralise spreadsheet formula injection
        w.writerow([("'" + v) if isinstance(v, str) and v[:1] in ("=", "+", "-", "@", "\t", "\r") else v for v in r])
    return Response(content=buf.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="wild-hound-{name}.csv"'})


def _d(v) -> str:
    return v.strftime("%Y-%m-%d") if isinstance(v, datetime) else (v or "")


@router.get("/{kind}.csv")
async def export_csv(kind: str, _: dict = Depends(require_role("admin"))):
    people = await _people()
    uids = [p["user_id"] for p in people]
    dogs = await _dogs(uids)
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
        for r in await db.stage_progress.find({"dog_id": {"$in": dog_ids}, "status": "completed", "stage": {"$lte": 4}},
                                              {"_id": 0, "dog_id": 1}).to_list(200000):
            levels[r["dog_id"]] = levels.get(r["dog_id"], 0) + 1
        passed: dict[str, int] = {}
        for r in await db.skill_passes.find({"dog_id": {"$in": dog_ids}}, {"_id": 0, "dog_id": 1}).to_list(50000):
            passed[r["dog_id"]] = passed.get(r["dog_id"], 0) + 1
        pts = {r["_id"]: r["n"] for r in await db.points_ledger.aggregate(
            [{"$match": {"dog_id": {"$in": dog_ids}}}, {"$group": {"_id": "$dog_id", "n": {"$sum": "$points"}}}]).to_list(50000)}
        return _csv(kind, ["Dog", "Breed", "Owner", "Owner email", "Points", "Levels completed", "Skills passed"],
                    [[d["name"], d.get("breed", ""),
                      " ".join(filter(None, [owners.get(d["owner_id"], {}).get("first_name"), owners.get(d["owner_id"], {}).get("last_name")])),
                      owners.get(d["owner_id"], {}).get("email", ""), pts.get(d["id"], 0), levels.get(d["id"], 0),
                      passed.get(d["id"], 0)] for d in dogs])
    if kind == "claims":
        dog_names = {d["id"]: d["name"] for d in dogs}
        claims = await db.reward_claims.find({"dog_id": {"$in": list(dog_names)}}, {"_id": 0}).sort("created_at", -1).to_list(50000)
        return _csv(kind, ["Claimed", "Reward", "Dog", "Owner email", "Status", "Note"],
                    [[_d(c.get("created_at")), c.get("title", ""), dog_names.get(c["dog_id"], ""),
                      owners.get(c["owner_id"], {}).get("email", ""), c["status"], c.get("note", "")] for c in claims])
    raise HTTPException(404, "Unknown report")
