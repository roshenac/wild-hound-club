"""Admins can close new sign-ups; while closed, people join an interest waiting list instead (public, no account)."""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request

from lib.auth import require_role, signups_open
from lib import members
from lib import catalogue
from lib import ops_repo
from models.waitlist import SignupAdmin, SignupStatus, WaitlistArea, WaitlistEntry, WaitlistIn, WaitlistMap, WaitlistOut

router = APIRouter()
PER_IP_PER_HOUR = 10
_bg: set = set()  # keep background email tasks referenced until done


def now() -> datetime:
    return datetime.now(timezone.utc)


@router.get("/signup-status", response_model=SignupStatus)
async def signup_status():
    return SignupStatus(open=await signups_open())


@router.post("/waitlist", response_model=WaitlistOut)
async def join_waitlist(body: WaitlistIn, request: Request):
    ip = (request.headers.get("x-forwarded-for") or (request.client.host if request.client else "")).split(",")[0].strip()
    if not await ops_repo.record_attempt(ip, PER_IP_PER_HOUR):
        raise HTTPException(429, "Too many requests — please try again later")
    entry, created = await ops_repo.join_waitlist(body.email.lower(), body.model_dump(exclude={"email"}))
    if created:  # brand-new entry: friendly "you're on the list" email, in the background
        import asyncio
        from lib.mailers import send_waitlist_welcome
        _bg.add(t := asyncio.create_task(send_waitlist_welcome(entry)))
        t.add_done_callback(_bg.discard)
    return WaitlistOut(ok=True, already=not created)


PACK_RADIUS_KM = 15


@router.get("/admin/waitlist/map", response_model=WaitlistMap)
async def waitlist_map(_: dict = Depends(require_role("admin"))):
    """Waiting-list people grouped by postcode district, with how many are close enough to form a pack."""
    from routers.community import MIN_PACK, _km as km, postcode_point

    def district_of(pc: str) -> str:  # "S10 2TN" / "s102tn" / "S10" -> "S10"
        p = "".join(pc.split()).upper()
        return p[:-3] if len(p) >= 5 else p
    docs = await ops_repo.waitlist()
    groups: dict[str, list[str]] = {}
    unplaced = 0
    for d in docs:
        dist = district_of(d.get("postcode", "")) if d.get("postcode") else ""
        if dist:
            groups.setdefault(dist, []).append(d["name"])
        else:
            unplaced += 1
    pts = {}
    for dist, names in groups.items():
        p = await postcode_point(dist)
        if p:
            pts[dist] = p
        else:
            unplaced += len(names)
    areas = []
    for dist, (lat, lng) in pts.items():
        nearby = sum(len(groups[o]) for o, q in pts.items() if km((lat, lng), q) <= PACK_RADIUS_KM)
        areas.append(WaitlistArea(district=dist, lat=lat, lng=lng, count=len(groups[dist]), nearby=nearby,
                                  pack_ready=nearby >= MIN_PACK, names=groups[dist][:20]))
    return WaitlistMap(areas=sorted(areas, key=lambda a: -a.nearby), unplaced=unplaced, radius_km=PACK_RADIUS_KM, min_pack=MIN_PACK)


@router.get("/admin/signups", response_model=SignupAdmin)
async def admin_signups(_: dict = Depends(require_role("admin"))):
    cfg = await catalogue.get_config()
    docs = await ops_repo.waitlist()
    emails = await members.emails_with_accounts(d["email"] for d in docs)
    return SignupAdmin(open=await signups_open(), closed_since=cfg.get("signups_closed_at"),
                       waitlist=[WaitlistEntry(**{k: v for k, v in d.items() if k in WaitlistEntry.model_fields},
                                               has_account=d["email"] in emails) for d in docs])


@router.put("/admin/signups", response_model=SignupStatus)
async def set_signups(body: SignupStatus, _: dict = Depends(require_role("admin"))):
    await catalogue.set_config(**{"signups_open": body.open, "signups_closed_at": None if body.open else now()})
    return SignupStatus(open=body.open)


@router.delete("/admin/waitlist/{entry_id}", status_code=204)
async def remove_entry(entry_id: str, _: dict = Depends(require_role("admin"))):
    if not await ops_repo.remove_waitlist_entry(entry_id):
        raise HTTPException(404, "Not found")
