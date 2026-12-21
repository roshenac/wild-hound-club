"""Side-by-side parity check: the same requests against the FastAPI app and the Django app, compared.

Usage (both servers running, fresh Clerk test tokens in /tmp/tok_member and /tmp/tok_admin):
    python apps/core/parity.py --fastapi http://127.0.0.1:8001 --django http://127.0.0.1:8002 --group core
Exit code 1 on any difference. Each feature group adds its cases to CASES.
"""
import argparse
from uuid import uuid4
import hashlib
import json
import sys

import httpx

HEADERS = ("content-type", "cache-control", "vary", "x-content-type-options", "x-frame-options", "referrer-policy",
           "strict-transport-security", "permissions-policy", "content-disposition", "retry-after",
           "access-control-allow-origin", "access-control-allow-credentials", "access-control-allow-methods",
           "location")


def tok(who):
    return {"Authorization": "Bearer " + open(f"/tmp/tok_{who}").read().strip()} if who else {}


def core_cases(ctx):
    slug = ctx["slug"]
    cur = ctx["monthly"]
    J = {"Content-Type": "application/json"}
    out_slash = [(f"trailing slash {p}", "GET", p, who, {}, None) for p, who in (
        ("/api/config/", None), ("/api/dogs/?a=1&b=2", "member"), ("/api/dogs/x/photo/", "member"),
        ("/api/admin/reports/summary/", "admin"), ("/api/skills/loose-lead-legends/", None), ("/api", None),
        ("/api/nope/", None), ("/api/training-logs/?from=2024-01-01", "member"), ("/api/me/", None))]
    return out_slash + [
        ("root", "GET", "/api/", None, {}, None),
        ("clerk config", "GET", "/api/clerk/config", None, {}, None),
        ("config", "GET", "/api/config", None, {}, None),
        ("signup status", "GET", "/api/signup-status", None, {}, None),
        ("about", "GET", "/api/content/about", None, {}, None),
        ("milestones no token", "GET", "/api/milestones", None, {}, None),
        ("milestones bad token", "GET", "/api/milestones", "bad", {}, None),
        ("milestones bad cookie", "GET", "/api/milestones", None, {"Cookie": "__session=abc"}, None),
        ("milestones member", "GET", "/api/milestones", "member", {}, None),
        ("skills member", "GET", "/api/skills", "member", {}, None),
        ("skill detail", "GET", f"/api/skills/{slug}", "member", {}, None),
        ("skill 404", "GET", "/api/skills/no-such-skill", "member", {}, None),
        ("monthly skill member 403", "PUT", "/api/admin/config/monthly-skill", "member", J, {"slug": slug}),
        ("monthly skill no body", "PUT", "/api/admin/config/monthly-skill", "admin", J, None),
        ("monthly skill bad json", "PUT", "/api/admin/config/monthly-skill", "admin", J, "{bad"),
        ("monthly skill wrong type", "PUT", "/api/admin/config/monthly-skill", "admin", J, {"slug": 5}),
        ("monthly skill missing field", "PUT", "/api/admin/config/monthly-skill", "admin", J, {}),
        ("monthly skill unknown", "PUT", "/api/admin/config/monthly-skill", "admin", J, {"slug": "nope"}),
        ("monthly skill ok (same value)", "PUT", "/api/admin/config/monthly-skill", "admin", J, {"slug": cur}),
        ("about dup ids", "PUT", "/api/admin/content/about", "admin", J,
         {"sections": [{"id": "a", "title": "A", "body": "x"}, {"id": "a", "title": "B", "body": "y"}]}),
        ("about invalid", "PUT", "/api/admin/content/about", "admin", J, {"sections": "nope"}),
        ("about member 403", "PUT", "/api/admin/content/about", "member", J, {"sections": []}),
        ("files list", "GET", "/api/admin/files", "admin", {}, None),
        ("files list member", "GET", "/api/admin/files", "member", {}, None),
        ("upload no file", "POST", "/api/admin/files", "admin", {}, ("multipart", {})),
        ("upload wrong type", "POST", "/api/admin/files", "admin", {}, ("multipart", {"file": ("a.txt", b"hi", "text/plain")})),
        ("upload empty", "POST", "/api/admin/files", "admin", {}, ("multipart", {"file": ("a.png", b"", "image/png")})),
        ("delete bad id", "DELETE", "/api/admin/files/not-a-uuid", "admin", {}, None),
        ("delete unknown", "DELETE", "/api/admin/files/7f0c6a2e-1c1e-4c39-9b1a-1a2b3c4d5e6f", "admin", {}, None),
        ("file unknown", "GET", "/api/files/7f0c6a2e-1c1e-4c39-9b1a-1a2b3c4d5e6f", "member", {}, None),
        ("file no token", "GET", "/api/files/7f0c6a2e-1c1e-4c39-9b1a-1a2b3c4d5e6f", None, {}, None),
        ("logo 192", "GET", "/api/brand/logo-192.png", None, {}, None),
        ("logo 512", "GET", "/api/brand/logo-512.png", None, {}, None),
        ("logo unknown size", "GET", "/api/brand/logo-100.png", None, {}, None),
        ("unknown path", "GET", "/api/no-such-thing", None, {}, None),
        ("wrong method", "POST", "/api/config", None, J, {}),
        ("clerk proxy (dev instance)", "GET", "/api/__clerk/v1/environment", None, {}, None),
        ("cors simple allowed origin", "GET", "/api/config", None, {"Origin": ctx["origin"]}, None),
        ("cors simple other origin", "GET", "/api/config", None, {"Origin": "https://evil.example"}, None),
        ("cors preflight allowed", "OPTIONS", "/api/skills", None,
         {"Origin": ctx["origin"], "Access-Control-Request-Method": "PUT", "Access-Control-Request-Headers": "authorization"}, None),
        ("cors preflight disallowed", "OPTIONS", "/api/skills", None,
         {"Origin": "https://example.com", "Access-Control-Request-Method": "GET", "Access-Control-Request-Headers": "authorization"}, None),
    ]


def members_cases(ctx):
    J = {"Content-Type": "application/json"}
    dog, m2dog, uid, m2 = ctx["dog"], ctx["m2dog"], ctx["uid"], ctx["m2"]
    unknown = "7f0c6a2e-1c1e-4c39-9b1a-1a2b3c4d5e6f"
    png = ("multipart", {"file": ("a.png", b"\x89PNG\r\n\x1a\n" + bytes(64), "image/png")})
    txt = ("multipart", {"file": ("a.png", b"hello there", "image/png")})
    return [
        ("me no token", "GET", "/api/me", None, {}, None),
        ("me bad token", "GET", "/api/me", "bad", {}, None),
        ("me member", "GET", "/api/me", "member", {}, None),
        ("me member2", "GET", "/api/me", "member2", {}, None),
        ("me admin", "GET", "/api/me", "admin", {}, None),
        ("patch me too long", "PATCH", "/api/me", "member", J, {"first_name": "x" * 61}),
        ("patch me wrong type", "PATCH", "/api/me", "member", J, {"phone": 5}),
        ("patch me bad json", "PATCH", "/api/me", "member", J, "{bad"),
        ("my photo upload no file", "POST", "/api/me/photo", "member", {}, ("multipart", {})),
        ("my photo upload not an image", "POST", "/api/me/photo", "member", {}, txt),
        ("export member", "GET", "/api/me/export", "member", {}, None),
        ("export member2", "GET", "/api/me/export", "member2", {}, None),
        ("export no token", "GET", "/api/me/export", None, {}, None),
        ("delete request no body", "POST", "/api/me/delete-request", "member", J, None),
        ("delete request empty", "POST", "/api/me/delete-request", "member", J, {}),
        ("delete request confirm false", "POST", "/api/me/delete-request", "member", J, {"confirm": False}),
        ("delete request confirm string", "POST", "/api/me/delete-request", "member", J, {"confirm": "yes"}),
        ("restore when not scheduled", "POST", "/api/me/restore", "member", {}, None),
        ("dogs member", "GET", "/api/dogs", "member", {}, None),
        ("dogs member2", "GET", "/api/dogs", "member2", {}, None),
        ("dogs admin (own only)", "GET", "/api/dogs", "admin", {}, None),
        ("dogs no token", "GET", "/api/dogs", None, {}, None),
        ("add dog empty name", "POST", "/api/dogs", "member", J, {"name": ""}),
        ("add dog missing name", "POST", "/api/dogs", "member", J, {"breed": "Collie"}),
        ("add dog future birthday", "POST", "/api/dogs", "member", J, {"name": "P", "date_of_birth": "2999-01-01"}),
        ("add dog bad date", "POST", "/api/dogs", "member", J, {"name": "P", "date_of_birth": "31/01/2020"}),
        ("add dog long name", "POST", "/api/dogs", "member", J, {"name": "x" * 61}),
        ("edit dog bad id", "PUT", "/api/dogs/not-a-uuid", "member", J, {"name": "P"}),
        ("edit dog unknown", "PUT", f"/api/dogs/{unknown}", "member", J, {"name": "P"}),
        ("edit other member's dog", "PUT", f"/api/dogs/{dog}", "member2", J, {"name": "Mine"}),
        ("edit dog invalid body", "PUT", f"/api/dogs/{dog}", "member", J, {"name": ""}),
        ("delete other member's dog", "DELETE", f"/api/dogs/{dog}", "member2", {}, None),
        ("admin delete member's dog", "DELETE", f"/api/dogs/{dog}", "admin", {}, None),
        ("delete dog bad id", "DELETE", "/api/dogs/nope", "member", {}, None),
        ("photo to other member's dog", "POST", f"/api/dogs/{dog}/photo", "member2", {}, png),
        ("admin photo to member's dog", "POST", f"/api/dogs/{dog}/photo", "admin", {}, png),
        ("dog photo not an image", "POST", f"/api/dogs/{dog}/photo", "member", {}, txt),
        ("dog photo no file", "POST", f"/api/dogs/{dog}/photo", "member", {}, ("multipart", {})),
        ("dog photo unknown dog", "GET", f"/api/dogs/{unknown}/photo", "member", {}, None),
        ("dog photo bad id", "GET", "/api/dogs/x/photo", "member", {}, None),
        ("existing dog photo (copied from old storage)", "GET", f"/api/dogs/{ctx['photo_dog']}/photo", "member", {}, None),
        ("admin views existing dog photo", "GET", f"/api/dogs/{ctx['photo_dog']}/photo", "admin", {}, None),
        ("dog photo of stranger's dog", "GET", f"/api/dogs/{m2dog}/photo", "parity", {}, None),
        ("admin members", "GET", "/api/admin/members", "admin", {}, None),
        ("admin members as member", "GET", "/api/admin/members", "member", {}, None),
        ("admin member dogs", "GET", f"/api/admin/members/{uid}/dogs", "admin", {}, None),
        ("admin member dogs unknown", "GET", "/api/admin/members/user_nobody/dogs", "admin", {}, None),
        ("admin member dogs as member", "GET", f"/api/admin/members/{uid}/dogs", "member", {}, None),
        ("role invalid", "PATCH", f"/api/admin/members/{m2}/role", "admin", J, {"role": "owner"}),
        ("role as member", "PATCH", f"/api/admin/members/{m2}/role", "member", J, {"role": "admin"}),
        ("role unknown member", "PATCH", "/api/admin/members/user_nobody/role", "admin", J, {"role": "member"}),
        ("role missing body", "PATCH", f"/api/admin/members/{m2}/role", "admin", J, None),
        ("role same value", "PATCH", f"/api/admin/members/{m2}/role", "admin", J, {"role": "member"}),
    ]


def training_cases(ctx):
    out = []
    for who, dogs in (("member", ctx["mdogs"]), ("member2", ctx["m2dogs"])):
        for d in dogs:
            for part in ("skills", "overview", "achievements", "rewards", "points-history"):
                out.append((f"{who} dog {d[:8]} {part}", "GET", f"/api/dogs/{d}/{part}", who, {}, None))
    J, slug = {"Content-Type": "application/json"}, ctx["slug"]
    out += [("favourite unknown skill", "PUT", "/api/skills/nope/favourite", "parity", J, {"favourite": True}),
            ("favourite bad body", "PUT", f"/api/skills/{slug}/favourite", "parity", J, {"favourite": "maybe"}),
            ("favourite no body", "PUT", f"/api/skills/{slug}/favourite", "parity", J, None),
            ("favourite no token", "PUT", f"/api/skills/{slug}/favourite", None, J, {"favourite": True}),
            ("favourite on", "PUT", f"/api/skills/{slug}/favourite", "parity", J, {"favourite": True}),
            ("favourite on again", "PUT", f"/api/skills/{slug}/favourite", "parity", J, {"favourite": True}),
            ("favourite off", "PUT", f"/api/skills/{slug}/favourite", "parity", J, {"favourite": False}),
            ("favourite off again", "PUT", f"/api/skills/{slug}/favourite", "parity", J, {"favourite": False})]
    claim, unknown = "09797397-2286-481d-8a10-593c81c8e2b3", "7f0c6a2e-1c1e-4c39-9b1a-1a2b3c4d5e6f"
    out += [("admin claims", "GET", "/api/admin/reward-claims", "admin", {}, None),
            ("admin claims as member", "GET", "/api/admin/reward-claims", "member", {}, None),
            ("claim update same status", "PATCH", f"/api/admin/reward-claims/{claim}", "admin", J, {"status": "dispatched", "note": " posted "}),
            ("claim update bad status", "PATCH", f"/api/admin/reward-claims/{claim}", "admin", J, {"status": "lost"}),
            ("claim update unknown", "PATCH", f"/api/admin/reward-claims/{unknown}", "admin", J, {"status": "fulfilled"}),
            ("claim update bad id", "PATCH", "/api/admin/reward-claims/x", "admin", J, {"status": "fulfilled"}),
            ("claim update as member", "PATCH", f"/api/admin/reward-claims/{claim}", "member", J, {"status": "fulfilled"}),
            ("milestone same values", "PUT", "/api/admin/milestones/trail-dog-starter", "admin", J,
             {"title": "Trail Dog Starter", "threshold": 75, "reward": "Digital Badge + App Title"}),
            ("milestone rank without threshold", "PUT", "/api/admin/milestones/trail-dog-starter", "admin", J,
             {"title": "Trail Dog Starter", "reward": "Digital Badge + App Title"}),
            ("milestone unknown", "PUT", "/api/admin/milestones/nope", "admin", J, {"title": "Ab", "reward": "Ab"}),
            ("milestone invalid", "PUT", "/api/admin/milestones/trail-dog-starter", "admin", J, {"title": "A", "threshold": 0}),
            ("milestone as member", "PUT", "/api/admin/milestones/trail-dog-starter", "member", J, {"title": "Ab", "reward": "Ab"})]
    d = ctx["mdogs"][0]
    for part in ("skills", "overview", "achievements", "rewards", "points-history"):
        out += [(f"admin views member's dog {part}", "GET", f"/api/dogs/{d}/{part}", "admin", {}, None),
                (f"other member {part} 404", "GET", f"/api/dogs/{d}/{part}", "member2", {}, None),
                (f"bad id {part}", "GET", f"/api/dogs/x/{part}", "member", {}, None),
                (f"no token {part}", "GET", f"/api/dogs/{d}/{part}", None, {}, None)]
    d, LL = ctx["mdogs"][0], "loose-lead-legends"
    prog = f"/api/dogs/{d}/skills/{LL}"
    out += [("progress own dog", "GET", prog + "/progress", "member", {}, None),
            ("progress admin views", "GET", prog + "/progress", "admin", {}, None),
            ("progress other member", "GET", prog + "/progress", "member2", {}, None),
            ("progress unknown skill", "GET", f"/api/dogs/{d}/skills/nope/progress", "member", {}, None),
            ("progress no token", "GET", prog + "/progress", None, {}, None),
            ("checks level not a number", "PUT", prog + "/stages/abc/checks", "member", J, {}),
            ("checks bad body", "PUT", prog + "/stages/1/checks", "member", J, {"checked": "all"}),
            ("checks no token", "PUT", prog + "/stages/abc/checks", None, J, {}),
            ("checks admin on member dog", "PUT", prog + "/stages/1/checks", "admin", J, {"checked": []}),
            ("complete unknown level", "POST", prog + "/stages/9/complete", "member", {}, None),
            ("complete level float", "POST", prog + "/stages/1.5/complete", "member", {}, None),
            ("undo other member", "POST", prog + "/stages/1/undo", "member2", {}, None),
            ("approvals queue", "GET", "/api/admin/approvals", "admin", {}, None),
            ("approvals as member", "GET", "/api/admin/approvals", "member", {}, None),
            ("decide unknown", "POST", "/api/admin/approvals/7f0c6a2e-1c1e-4c39-9b1a-1a2b3c4d5e6f", "admin", J, {"approve": True}),
            ("decide bad id", "POST", "/api/admin/approvals/x", "admin", J, {"approve": True}),
            ("decide bad body", "POST", "/api/admin/approvals/x", "admin", J, {"feedback": 3}),
            ("decide as member", "POST", "/api/admin/approvals/x", "member", J, {"approve": True}),
            ("edit skill unknown", "PUT", "/api/admin/skills/nope", "admin", J, {"name": "Ab", "description": "Ab", "stages": []}),
            ("edit skill invalid", "PUT", f"/api/admin/skills/{LL}", "admin", J, {"name": "A", "stages": [{"number": 1, "points": -1}]}),
            ("edit skill as member", "PUT", f"/api/admin/skills/{LL}", "member", J, {"name": "Ab", "description": "Ab", "stages": []}),
            ("unlock open skill", "POST", f"/api/admin/dogs/{d}/unlocks", "admin", J, {"skill_slug": LL}),
            ("unlock unknown skill", "POST", f"/api/admin/dogs/{d}/unlocks", "admin", J, {"skill_slug": "nope"}),
            ("unlock unknown dog", "POST", "/api/admin/dogs/x/unlocks", "admin", J, {"skill_slug": "muzzle-training"}),
            ("unlock bad body", "POST", f"/api/admin/dogs/{d}/unlocks", "admin", J, {}),
            ("unlock as member", "POST", f"/api/admin/dogs/{d}/unlocks", "member", J, {"skill_slug": "muzzle-training"})]
    LOG, MEDIA, DEL = "65299b97-6de2-48fc-b7c1-c25557b8777d", "969eeab4-15ce-4c63-8bfa-bbd95edb773f", "a1ae840b-cfd8-43fd-abfd-b157134b527a"
    unknown, today = "7f0c6a2e-1c1e-4c39-9b1a-1a2b3c4d5e6f", __import__("datetime").date.today()
    lb = {"dog_id": d, "date": today.isoformat(), "duration_min": 10, "outcome": "good"}
    out += [("logs member", "GET", "/api/training-logs", "member", {}, None),
            ("logs by dog", "GET", f"/api/training-logs?dog_id={d}", "member", {}, None),
            ("logs bad dog id", "GET", "/api/training-logs?dog_id=x", "member", {}, None),
            ("logs empty filters", "GET", "/api/training-logs?dog_id=&skill_slug=", "member", {}, None),
            ("logs by skill", "GET", "/api/training-logs?skill_slug=loose-lead-legends", "member", {}, None),
            ("logs date range", "GET", "/api/training-logs?from=2024-01-01&to=2099-12-31", "member", {}, None),
            ("logs bad date", "GET", "/api/training-logs?from=soon&to=", "member", {}, None),
            ("logs member2", "GET", "/api/training-logs", "member2", {}, None),
            ("logs no token", "GET", "/api/training-logs?from=soon", None, {}, None),
            ("log create future", "POST", "/api/training-logs", "member", J, {**lb, "date": "2999-01-01"}),
            ("log create missing", "POST", "/api/training-logs", "member", J, {"dog_id": d}),
            ("log create level no skill", "POST", "/api/training-logs", "member", J, {**lb, "stage": 2}),
            ("log create unknown skill", "POST", "/api/training-logs", "member", J, {**lb, "skill_slug": "nope"}),
            ("log create bad level", "POST", "/api/training-logs", "member", J, {**lb, "skill_slug": "loose-lead-legends", "stage": 6}),
            ("log create other dog", "POST", "/api/training-logs", "member2", J, lb),
            ("log create admin for member dog", "POST", "/api/training-logs", "admin", J, lb),
            ("log update unknown", "PUT", f"/api/training-logs/{unknown}", "member", J, lb),
            ("log update other member", "PUT", f"/api/training-logs/{LOG}", "member2", J, lb),
            ("log update deleted", "PUT", f"/api/training-logs/{DEL}", "member", J, {**lb, "stage": 2}),
            ("log update invalid", "PUT", f"/api/training-logs/{LOG}", "member", J, {"outcome": "meh"}),
            ("log delete unknown", "DELETE", f"/api/training-logs/{unknown}", "member", {}, None),
            ("log delete other member", "DELETE", f"/api/training-logs/{LOG}", "member2", {}, None),
            ("log delete bad id", "DELETE", "/api/training-logs/x", "member", {}, None),
            ("bulk delete others", "POST", "/api/training-logs/bulk-delete", "member2", J, {"ids": [LOG, "x"]}),
            ("bulk delete too many", "POST", "/api/training-logs/bulk-delete", "member", J, {"ids": ["x"] * 201}),
            ("bulk delete bad body", "POST", "/api/training-logs/bulk-delete", "member", J, {}),
            ("put on bulk-delete", "PUT", "/api/training-logs/bulk-delete", "member", J, lb),
            ("delete on bulk-delete", "DELETE", "/api/training-logs/bulk-delete", "member", {}, None),
            ("post on a log", "POST", f"/api/training-logs/{LOG}", "member", J, {}),
            ("media member", "GET", f"/api/training-logs/{LOG}/media/{MEDIA}", "member", {}, None),
            ("media admin", "GET", f"/api/training-logs/{LOG}/media/{MEDIA}", "admin", {}, None),
            ("media member2", "GET", f"/api/training-logs/{LOG}/media/{MEDIA}", "member2", {}, None),
            ("media unknown file", "GET", f"/api/training-logs/{LOG}/media/{unknown}", "member", {}, None),
            ("media bad file id", "GET", f"/api/training-logs/{LOG}/media/x", "member", {}, None),
            ("media upload other member", "POST", f"/api/training-logs/{LOG}/media", "member2", {}, ("multipart", {"file": ("a.png", b"x")})),
            ("media upload no file", "POST", f"/api/training-logs/{LOG}/media", "member", {}, ("multipart", None)),
            ("media upload no token", "POST", f"/api/training-logs/{LOG}/media", None, {}, ("multipart", None))]
    out += [("report summary", "GET", "/api/admin/reports/summary", "admin", {}, None),
            ("report summary as member", "GET", "/api/admin/reports/summary", "member", {}, None),
            ("report summary no token", "GET", "/api/admin/reports/summary", None, {}, None),
            *[(f"csv {k}", "GET", f"/api/admin/reports/{k}.csv", "admin", {}, None) for k in ("members", "progress", "claims")],
            ("csv unknown", "GET", "/api/admin/reports/nope.csv", "admin", {}, None),
            ("csv dotted", "GET", "/api/admin/reports/members.x.csv", "admin", {}, None),
            ("csv summary", "GET", "/api/admin/reports/summary.csv", "admin", {}, None),
            ("csv as member", "GET", "/api/admin/reports/members.csv", "member", {}, None)]
    # ("reports root" /api/admin/reports/ -> 307 needs the pods moderation list: Stage 4 case)
    passes = ctx["passes"]
    for dog_id, slug in passes[:3]:
        out += [(f"certificate {slug} owner", "GET", f"/api/dogs/{dog_id}/skills/{slug}/certificate", "member", {}, None),
                (f"certificate {slug} admin", "GET", f"/api/dogs/{dog_id}/skills/{slug}/certificate", "admin", {}, None),
                (f"certificate {slug} member2", "GET", f"/api/dogs/{dog_id}/skills/{slug}/certificate", "member2", {}, None)]
    out += [("certificate not passed", "GET", f"/api/dogs/{d}/skills/trail-etiquette-pro/certificate", "member", {}, None),
            ("certificate unknown skill", "GET", f"/api/dogs/{d}/skills/nope/certificate", "member", {}, None),
            ("certificate bad dog", "GET", "/api/dogs/x/skills/loose-lead-legends/certificate", "member", {}, None),
            ("claim unknown reward", "POST", f"/api/dogs/{d}/rewards/nope/claim", "member", J, {}),
            ("claim not unlocked", "POST", f"/api/dogs/{d}/rewards/trail-dog-master/claim", "member", J, {}),
            ("claim other member dog", "POST", f"/api/dogs/{d}/rewards/trail-dog-starter/claim", "member2", J, {}),
            ("claim admin on member dog", "POST", f"/api/dogs/{d}/rewards/trail-dog-starter/claim", "admin", J, {}),
            ("claim bad address", "POST", f"/api/dogs/{d}/rewards/trail-dog-master/claim", "member", J, {"address": {"name": "A"}}),
            ("claim no token", "POST", f"/api/dogs/{d}/rewards/trail-dog-starter/claim", None, J, {})]
    return out


# Each run gets its own client address (both servers key rate limits on CF-Connecting-IP), so back-to-back runs
# never share a rate-limit allowance with each other or with real use.
RUN_IP = {"CF-Connecting-IP": f"198.18.{__import__('random').randint(0, 255)}.{__import__('random').randint(1, 254)}"}
VOLATILE = {"id", "media_id", "generated_at", "created_at", "updated_at", "completed_at", "submitted_at", "deletion_requested_at", "deletion_scheduled_for", "joined_at", "left_at"}


def norm(v, ids=()):
    """Ids and times differ per run: keep only whether they are set (and their length for ids)."""
    if isinstance(v, dict):
        return {k: (("<set>" if x else x) if k in VOLATILE else norm(x, ids)) for k, x in v.items()}
    if isinstance(v, list):
        return [norm(x, ids) for x in v]
    if isinstance(v, str):
        for i in ids:
            v = v.replace(i, "<id>")
    return v


def members_flows(base) -> list:
    """One full member journey on one server, with the throwaway account parity+clerk_test@example.com."""
    P, A, J = tok("parity"), tok("admin"), {"Content-Type": "application/json"}
    out, ids = [], []

    def rec(name, r, raw=False):
        if raw:
            body = (hashlib.sha256(r.content).hexdigest(), r.headers.get("content-type"), r.headers.get("cache-control"))
        else:
            body = norm(r.json(), ids) if r.content else ""
        out.append((name, r.status_code, body))
        return r

    req = lambda m, path, headers=None, **kw: httpx.request(m, base + path, timeout=60, headers={**RUN_IP, **(headers or {})}, **kw)  # noqa: E731
    rec("update profile", req("PATCH", "/api/me", headers={**P, **J},
                              json={"first_name": " Parity ", "last_name": "Test", "country": "United Kingdom"}))
    rec("me", req("GET", "/api/me", headers=P))
    d = rec("add dog", req("POST", "/api/dogs", headers={**P, **J},
                           json={"name": " TEST_parity ", "breed": "Collie", "date_of_birth": "2020-01-02"})).json()
    ids.append(d["id"])
    dog = f"/api/dogs/{d['id']}"
    rec("edit dog", req("PUT", dog, headers={**P, **J}, json={"name": "TEST_parity 2", "breed": ""}))
    rec("list dogs", req("GET", "/api/dogs", headers=P))
    rec("dog photo before upload", req("GET", dog + "/photo", headers=P))
    png = b"\x89PNG\r\n\x1a\n" + bytes(range(256)) * 8
    jpg = b"\xff\xd8\xff\xe0" + bytes(range(256)) * 8
    rec("upload dog photo", req("POST", dog + "/photo", headers=P, files={"file": ("IMG_0001", png, "application/octet-stream")}))
    rec("download dog photo", req("GET", dog + "/photo", headers=P), raw=True)
    rec("admin downloads dog photo", req("GET", dog + "/photo", headers=A), raw=True)
    rec("replace dog photo", req("POST", dog + "/photo", headers=P, files={"file": ("b.jpg", jpg, "image/jpeg")}))
    rec("download replaced photo", req("GET", dog + "/photo", headers=P), raw=True)
    rec("upload my photo", req("POST", "/api/me/photo", headers=P, files={"file": ("me.jpg", jpg, "image/jpeg")}))
    rec("download my photo", req("GET", "/api/me/photo", headers=P), raw=True)
    rec("remove my photo", req("DELETE", "/api/me/photo", headers=P))
    rec("my photo after removal", req("GET", "/api/me/photo", headers=P))
    rec("export", req("GET", "/api/me/export", headers=P))
    members = req("GET", "/api/admin/members", headers=A).json()
    mine = [m for m in members["members"] if m["email"].startswith("parity+")]
    out.append(("admin sees member with 1 dog", 200, (members["roles"], norm(mine))))
    rec("admin member dogs", req("GET", f"/api/admin/members/{mine[0]['user_id']}/dogs", headers=A))
    rec("admin edits dog", req("PUT", dog, headers={**A, **J}, json={"name": "TEST_parity 3"}))
    rec("delete dog", req("DELETE", dog, headers=P))
    rec("dog gone", req("GET", dog + "/photo", headers=P))
    rec("request deletion", req("POST", "/api/me/delete-request", headers={**P, **J}, json={"confirm": True}))
    rec("dogs while pending", req("GET", "/api/dogs", headers=P))
    rec("profile edit while pending", req("PATCH", "/api/me", headers={**P, **J}, json={}))
    rec("me while pending", req("GET", "/api/me", headers=P))
    rec("export while pending", req("GET", "/api/me/export", headers=P))
    rec("restore", req("POST", "/api/me/restore", headers=P))
    rec("restore again", req("POST", "/api/me/restore", headers=P))
    rec("dogs after restore", req("GET", "/api/dogs", headers=P))
    return out


def _notices(email: str) -> int:
    import subprocess
    q = ("select count(*) from notifications n join users u on u.user_id = n.user_id "
         f"where u.email = '{email}'")
    return int(subprocess.run(["sudo", "-u", "postgres", "psql", "-d", "wildhound", "-Atc", q],
                              capture_output=True, text=True).stdout.strip() or 0)


def training_flows(base) -> list:
    """A full skill journey on one server with the parity account: ticks, levels, undo, Mastery reject/approve,
    Stretch Goal, a manual unlock and the skill editor (saved back unchanged). The dog is deleted at the end."""
    P, A, J = tok("parity"), tok("admin"), {"Content-Type": "application/json"}
    out, ids = [], []
    LL = "loose-lead-legends"

    def rec(name, r):
        out.append((name, r.status_code, norm(r.json(), ids) if r.content else "", r.headers.get("content-type")))
        return r

    req = lambda m, path, headers=None, **kw: httpx.request(m, base + path, timeout=60, headers={**RUN_IP, **(headers or {})}, **kw)  # noqa: E731
    notices = _notices("parity+clerk_test@example.com")
    d = req("POST", "/api/dogs", headers={**P, **J}, json={"name": "TEST_training", "breed": "Collie"}).json()
    ids.append(d["id"])
    skill = f"/api/dogs/{d['id']}/skills/{LL}"
    p = rec("progress", req("GET", skill + "/progress", headers=P)).json()
    sizes = [len(s["checklist"]) for s in p["stages"]]
    rec("tick some", req("PUT", skill + "/stages/1/checks", headers={**P, **J}, json={"checked": [0, 0, 99, -1]}))
    rec("complete too early", req("POST", skill + "/stages/1/complete", headers=P))
    rec("level 2 before 1", req("POST", skill + "/stages/2/complete", headers=P))
    for n in (1, 2, 3, 4):
        rec(f"tick all {n}", req("PUT", skill + f"/stages/{n}/checks", headers={**P, **J}, json={"checked": list(range(sizes[n - 1]))}))
        rec(f"complete {n}", req("POST", skill + f"/stages/{n}/complete", headers=P))
    rec("complete again", req("POST", skill + "/stages/3/complete", headers=P))
    rec("undo earlier level", req("POST", skill + "/stages/2/undo", headers=P))
    rec("withdraw mastery", req("POST", skill + "/stages/4/undo", headers=P))
    rec("resubmit mastery", req("POST", skill + "/stages/4/complete", headers=P))
    mine = [q for q in req("GET", "/api/admin/approvals", headers=A).json() if q["dog_id"] == d["id"]]
    out.append(("approval queued", 200, norm(mine, ids), None))
    ids.append(mine[0]["id"])
    decide = f"/api/admin/approvals/{mine[0]['id']}"
    rec("reject", req("POST", decide, headers={**A, **J}, json={"approve": False, "feedback": " more loose lead "}))
    rec("feedback shown", req("GET", skill + "/progress", headers=P))
    rec("decide after reject", req("POST", decide, headers={**A, **J}, json={"approve": True}))
    rec("resubmit after feedback", req("POST", skill + "/stages/4/complete", headers=P))
    rec("approve", req("POST", decide, headers={**A, **J}, json={"approve": True, "feedback": "Lovely"}))
    rec("undo approved mastery", req("POST", skill + "/stages/4/undo", headers=P))
    rec("tick stretch", req("PUT", skill + "/stages/5/checks", headers={**P, **J}, json={"checked": list(range(sizes[4]))}))
    rec("complete stretch", req("POST", skill + "/stages/5/complete", headers=P))
    rec("undo stretch", req("POST", skill + "/stages/5/undo", headers=P))
    rec("complete stretch again", req("POST", skill + "/stages/5/complete", headers=P))
    unlock = f"/api/admin/dogs/{d['id']}/unlocks"
    rec("admin unlock", req("POST", unlock, headers={**A, **J}, json={"skill_slug": "muzzle-training"}))
    rec("admin unlock again", req("POST", unlock, headers={**A, **J}, json={"skill_slug": "muzzle-training"}))
    rec("unlocked skill progress", req("GET", f"/api/dogs/{d['id']}/skills/muzzle-training/progress", headers=P))
    for part in ("overview", "achievements", "points-history", "skills", "rewards"):
        rec(f"after journey {part}", req("GET", f"/api/dogs/{d['id']}/{part}", headers=P))
    current = req("GET", f"/api/skills/{LL}", headers=P).json()
    keep = ("number", "points", "objectives", "instructions", "exercises", "guidance")
    rec("edit skill unchanged", req("PUT", f"/api/admin/skills/{LL}", headers={**A, **J}, json={
        "name": current["name"], "description": current["description"],
        "stages": [{k: st[k] for k in keep} for st in current["stages"]]}))
    out.append(("notifications sent", 200, _notices("parity+clerk_test@example.com") - notices, None))
    # practice logs: daily points once per day, edits move them, media, soft and bulk delete
    today = __import__("datetime").date.today()
    yday = (today - __import__("datetime").timedelta(days=1)).isoformat()
    lb = {"dog_id": d["id"], "date": today.isoformat(), "duration_min": 20, "outcome": "great", "notes": " calm "}
    first = rec("log create", req("POST", "/api/training-logs", headers={**P, **J},
                                  json={**lb, "skill_slug": LL, "stage": 2})).json()
    ids.append(first["id"])
    second = rec("log create same day", req("POST", "/api/training-logs", headers={**P, **J}, json=lb)).json()
    ids.append(second["id"])
    rec("points after two logs", req("GET", f"/api/dogs/{d['id']}/points-history", headers=P))
    rec("log edit date", req("PUT", f"/api/training-logs/{first['id']}", headers={**P, **J}, json={**lb, "date": yday}))
    rec("points after edit", req("GET", f"/api/dogs/{d['id']}/points-history", headers=P))
    media = f"/api/training-logs/{first['id']}/media"
    png = b"\x89PNG\r\n\x1a\n" + bytes(range(256)) * 4
    rec("media wrong type", req("POST", media, headers=P, files={"file": ("a.gif", b"GIF89a", "image/gif")}))
    up = rec("media upload", req("POST", media, headers=P, files={"file": ("walk.PNG", png, "image/png")})).json()
    ids += [x["id"] for x in up.get("media", [])]
    for who, h in (("owner", P), ("admin", A)):
        r = req("GET", f"{media}/{up['media'][0]['id']}", headers=h)
        out.append((f"media download {who}", r.status_code, (hashlib.sha256(r.content).hexdigest(),
                    r.headers.get("content-type"), r.headers.get("cache-control")), None))
    for i in range(5):
        r = req("POST", media, headers=P, files={"file": (f"p{i}.jpg", png, "image/jpeg")})
        ids += [x["id"] for x in r.json().get("media", [])]
    rec("media seventh", req("POST", media, headers=P, files={"file": ("v.mp4", png, "video/mp4")}))
    rec("logs list", req("GET", f"/api/training-logs?dog_id={d['id']}", headers=P))
    rec("log delete", req("DELETE", f"/api/training-logs/{first['id']}", headers=P))
    rec("log delete again", req("DELETE", f"/api/training-logs/{first['id']}", headers=P))
    rec("media of deleted log", req("GET", f"{media}/{up['media'][0]['id']}", headers=P))
    rec("bulk delete", req("POST", "/api/training-logs/bulk-delete", headers={**P, **J}, json={"ids": [second["id"], first["id"], "x"]}))
    rec("points after deletes", req("GET", f"/api/dogs/{d['id']}/points-history", headers=P))
    rec("logs after deletes", req("GET", f"/api/training-logs?dog_id={d['id']}", headers=P))
    # rewards and certificates: unlocks earn enough points for the first ranks
    for sk in req("GET", "/api/skills", headers=P).json():
        if sk["slug"] not in (LL, "muzzle-training"):
            req("POST", unlock, headers={**A, **J}, json={"skill_slug": sk["slug"]})
    rewards = rec("rewards after unlocks", req("GET", f"/api/dogs/{d['id']}/rewards", headers=P)).json()
    digital = [x["key"] for x in rewards if x["eligible"] and not x["physical"] and not x["claim_status"]]
    physical = [x["key"] for x in rewards if x["eligible"] and x["physical"] and not x["claim_status"]]
    out.append(("eligible rewards", 200, (digital, physical), None))
    claim = lambda key, body: req("POST", f"/api/dogs/{d['id']}/rewards/{key}/claim", headers={**P, **J}, json=body)  # noqa: E731
    addr = {"name": "Parity Test", "line1": "1 Test Lane", "city": "Testville", "postcode": "TE5 7AA"}
    if digital:
        rec("claim digital", claim(digital[0], {}))
        rec("claim digital again", claim(digital[0], {}))
    if physical:
        rec("claim physical no address", claim(physical[0], {}))
        rec("claim physical", claim(physical[0], {"address": addr}))
    mine = [c for c in req("GET", "/api/admin/reward-claims", headers=A).json() if c["dog_id"] == d["id"]]
    ids += [c["id"] for c in mine]
    out.append(("claims recorded", 200, norm(mine, ids), None))
    rec("achievements after claims", req("GET", f"/api/dogs/{d['id']}/achievements", headers=P))
    for who, h in (("owner", P), ("admin", A)):
        r = req("GET", f"/api/dogs/{d['id']}/skills/{LL}/certificate", headers=h)
        out.append((f"certificate {who}", r.status_code, (pdf_summary(r.content), r.headers.get("content-disposition")), None))
    rec("certificate not passed", req("GET", f"/api/dogs/{d['id']}/skills/muzzle-training/certificate", headers=P))
    rec("delete dog", req("DELETE", f"/api/dogs/{d['id']}", headers=P))
    return out


POD_MEMBER, POD_DONE, POD_OPEN = ("b88773b8-1246-448b-8207-9e4568a06ab7", "f75c7981-5770-4d64-ae5f-9a2a30d94a22",
                                   "b49f45f5-cb28-4501-a92d-fe60e3c16f01")


def pods_cases(ctx):
    J, d = {"Content-Type": "application/json"}, ctx["mdogs"][0]
    out = [("categories", "GET", "/api/pods/categories", None, {}, None)]
    for who in ("member", "member2", "admin", "parity", None):
        out.append((f"list pods {who}", "GET", "/api/pods", who, {}, None))
    for name, pod in (("member pod", POD_MEMBER), ("done pod", POD_DONE), ("open pod", POD_OPEN)):
        for who in ("member", "member2", "admin"):
            out += [(f"{name} detail {who}", "GET", f"/api/pods/{pod}", who, {}, None),
                    (f"{name} sessions {who}", "GET", f"/api/pods/{pod}/sessions", who, {}, None),
                    (f"{name} certificate {who}", "GET", f"/api/pods/{pod}/certificate", who, {}, None)]
    out += [("detail unknown", "GET", "/api/pods/7f0c6a2e-1c1e-4c39-9b1a-1a2b3c4d5e6f", "member", {}, None),
            ("detail bad id", "GET", "/api/pods/x", "member", {}, None),
            ("join unknown", "POST", "/api/pods/x/join", "member", J, {"dog_id": d}),
            ("join bad body", "POST", f"/api/pods/{POD_OPEN}/join", "member", J, {}),
            ("join already member", "POST", f"/api/pods/{POD_MEMBER}/join", "member", J, {"dog_id": d}),
            ("join other member dog", "POST", f"/api/pods/{POD_OPEN}/join", "member2", J, {"dog_id": d}),
            ("join cancelled", "POST", f"/api/pods/{POD_DONE}/join", "member", J, {"dog_id": d}),
            ("checkin before start", "POST", f"/api/pods/{POD_MEMBER}/checkins", "member", J, {"sessions_done": 2, "confidence": 4}),
            ("checkin bad body", "POST", f"/api/pods/{POD_MEMBER}/checkins", "member", J, {"confidence": 9}),
            ("checkin not member", "POST", f"/api/pods/{POD_MEMBER}/checkins", "member2", J, {"sessions_done": 2, "confidence": 4}),
            ("session before start", "POST", f"/api/pods/{POD_MEMBER}/sessions", "member", J,
             {"date": "2026-12-01", "duration_min": 10, "outcome": "good"}),
            ("leave not member", "POST", f"/api/pods/{POD_MEMBER}/leave", "member2", {}, None),
            ("share not member", "PATCH", f"/api/pods/{POD_MEMBER}/me", "member2", J, {"share_progress": False}),
            ("share bad body", "PATCH", f"/api/pods/{POD_MEMBER}/me", "member", J, {"share_progress": "maybe"}),
            ("pods no token", "GET", "/api/pods", None, {}, None),
            ("messages member", "GET", f"/api/pods/{POD_MEMBER}/messages", "member", {}, None),
            ("messages admin", "GET", f"/api/pods/{POD_MEMBER}/messages", "admin", {}, None),
            ("messages not member", "GET", f"/api/pods/{POD_MEMBER}/messages", "member2", {}, None),
            ("post as admin not member", "POST", f"/api/pods/{POD_MEMBER}/messages", "admin", J, {"text": "hi"}),
            ("post empty", "POST", f"/api/pods/{POD_MEMBER}/messages", "member", J, {"text": ""}),
            ("post not member", "POST", f"/api/pods/{POD_MEMBER}/messages", "member2", J, {"text": "hi"}),
            ("media no file", "POST", f"/api/pods/{POD_MEMBER}/messages/media", "member", {}, ("multipart", None)),
            ("media not member", "POST", f"/api/pods/{POD_MEMBER}/messages/media", "member2", {}, ("multipart", {"file": ("a.png", b"x")})),
            ("media get unknown", "GET", f"/api/pods/{POD_MEMBER}/media/7f0c6a2e-1c1e-4c39-9b1a-1a2b3c4d5e6f", "member", {}, None),
            ("media get not member", "GET", f"/api/pods/{POD_MEMBER}/media/x", "member2", {}, None),
            ("report unknown message", "POST", f"/api/pods/{POD_MEMBER}/messages/x/report", "member", J, {"reason": "rude words"}),
            ("report short reason", "POST", f"/api/pods/{POD_MEMBER}/messages/x/report", "member", J, {"reason": "no"}),
            ("notifications member", "GET", "/api/notifications", "member", {}, None),
            ("notifications admin", "GET", "/api/notifications", "admin", {}, None),
            ("notifications no token", "GET", "/api/notifications", None, {}, None),
            ("read-all no token", "POST", "/api/notifications/read-all", None, {}, None),
            ("admin pods", "GET", "/api/admin/pods", "admin", {}, None),
            ("admin pods as member", "GET", "/api/admin/pods", "member", {}, None),
            ("create pod invalid", "POST", "/api/admin/pods", "admin", J, {"name": "A", "category": "Nope", "capacity": 6}),
            ("create pod unknown skill", "POST", "/api/admin/pods", "admin", J, {"name": "TEST x", "objective": "Parity check",
             "category": "Recall", "skill_slug": "nope", "start_date": "2027-01-04"}),
            ("update pod unknown", "PUT", "/api/admin/pods/x", "admin", J, {"name": "TEST x", "objective": "Parity check",
             "category": "Recall", "start_date": "2027-01-04"}),
            ("cancel pod unknown", "POST", "/api/admin/pods/x/cancel", "admin", {}, None),
            ("delete pod unknown", "DELETE", "/api/admin/pods/x", "admin", {}, None),
            ("assign unknown pod", "POST", "/api/admin/pods/x/members", "admin", J, {"user_id": "u", "dog_id": d}),
            ("assign bad body", "POST", f"/api/admin/pods/{POD_OPEN}/members", "admin", J, {}),
            ("remove not in pod", "DELETE", f"/api/admin/pods/{POD_MEMBER}/members/nobody", "admin", {}, None),
            ("reports", "GET", "/api/admin/reports", "admin", {}, None),
            ("reports as member", "GET", "/api/admin/reports", "member", {}, None),
            ("reports trailing slash", "GET", "/api/admin/reports/", "admin", {}, None),
            ("resolve unknown", "POST", "/api/admin/reports/x/resolve", "admin", J, {"action": "dismiss"}),
            ("resolve bad action", "POST", "/api/admin/reports/x/resolve", "admin", J, {"action": "ban"})]
    return out


def pods_flows(base) -> list:
    """Join/leave/share on an open pod, then check-in, graduation, certificate and sessions on a pod that starts
    today (created and removed through FastAPI's admin endpoints until those move to Django)."""
    P, A, M2, J = tok("parity"), tok("admin"), tok("member2"), {"Content-Type": "application/json"}
    out, ids = [], []
    FAST = "http://127.0.0.1:8001"

    def rec(name, r):
        body = pdf_summary(r.content) if r.headers.get("content-type") == "application/pdf" else (
            norm(r.json(), ids) if r.content else "")
        out.append((name, r.status_code, body, r.headers.get("content-type"), r.headers.get("content-disposition")))
        return r

    req = lambda m, path, headers=None, **kw: httpx.request(m, base + path, timeout=60, headers={**RUN_IP, **(headers or {})}, **kw)  # noqa: E731
    fast = lambda m, path, **kw: httpx.request(m, FAST + path, timeout=60, headers={**RUN_IP, **A, **J}, **kw)  # noqa: E731
    notices = _notices("parity+clerk_test@example.com")
    d = req("POST", "/api/dogs", headers={**P, **J}, json={"name": "TEST_pods", "breed": "Collie"}).json()
    ids.append(d["id"])
    rec("join locked skill", req("POST", f"/api/pods/{POD_OPEN}/join", headers={**P, **J}, json={"dog_id": d["id"]}))
    req("POST", f"/api/admin/dogs/{d['id']}/unlocks", headers={**A, **J}, json={"skill_slug": "muzzle-training"})
    rec("join", req("POST", f"/api/pods/{POD_OPEN}/join", headers={**P, **J}, json={"dog_id": d["id"]}))
    rec("join again", req("POST", f"/api/pods/{POD_OPEN}/join", headers={**P, **J}, json={"dog_id": d["id"]}))
    rec("join second pod same dog", req("POST", f"/api/pods/{POD_MEMBER}/join", headers={**P, **J}, json={"dog_id": d["id"]}))
    rec("detail as member", req("GET", f"/api/pods/{POD_OPEN}", headers=P))
    rec("share off", req("PATCH", f"/api/pods/{POD_OPEN}/me", headers={**P, **J}, json={"share_progress": False}))
    rec("detail as admin after share off", req("GET", f"/api/pods/{POD_OPEN}", headers=A))
    rec("my pods", req("GET", "/api/pods", headers=P))
    rec("leave", req("POST", f"/api/pods/{POD_OPEN}/leave", headers=P))
    rec("leave again", req("POST", f"/api/pods/{POD_OPEN}/leave", headers=P))
    rec("rejoin", req("POST", f"/api/pods/{POD_OPEN}/join", headers={**P, **J}, json={"dog_id": d["id"]}))
    rec("detail after rejoin", req("GET", f"/api/pods/{POD_OPEN}", headers=P))
    req("POST", f"/api/pods/{POD_OPEN}/leave", headers=P)
    # a one-week pod starting today
    today = __import__("datetime").date.today().isoformat()
    spec = {"name": "TEST_parity pod", "objective": "Parity check pod", "category": "Recall", "start_date": today,
            "duration_weeks": 1, "capacity": 3}
    pod = rec("admin create pod", req("POST", "/api/admin/pods", headers={**A, **J}, json=spec)).json()
    ids.append(pod["id"])
    rec("admin edit pod", req("PUT", f"/api/admin/pods/{pod['id']}", headers={**A, **J}, json={**spec, "weekly_target_sessions": 4}))
    run = f"/api/pods/{pod['id']}"
    rec("join running pod", req("POST", run + "/join", headers={**P, **J}, json={"dog_id": d["id"]}))
    rec("certificate before finishing", req("GET", run + "/certificate", headers=P))
    log = rec("log pod session", req("POST", run + "/sessions", headers={**P, **J},
                                     json={"date": today, "duration_min": 15, "outcome": "great", "notes": "pod"})).json()
    ids.append(log.get("id", ""))
    rec("pod sessions", req("GET", run + "/sessions", headers=P))
    rec("pod sessions not member", req("GET", run + "/sessions", headers=M2))
    # pod chat: text, a photo, reading it back, reporting, and the bell
    rec("post message", req("POST", run + "/messages", headers={**P, **J}, json={"text": "  Hello pod  "}))
    png = b"\x89PNG\r\n\x1a\n" + bytes(range(256)) * 4
    rec("post wrong media", req("POST", run + "/messages/media", headers=P, files={"file": ("a.gif", b"GIF89a", "image/gif")}))
    mm = rec("post photo", req("POST", run + "/messages/media", headers=P, files={"file": ("walk.png", png, "image/png")},
                               data={"text": " look "})).json()
    ids += [mm.get("id", ""), mm.get("media_id") or ""]
    msgs = rec("read chat", req("GET", run + "/messages", headers=P)).json()
    ids += [x["id"] for x in msgs]
    r = req("GET", f"{run}/media/{mm['media_id']}", headers=A)
    out.append(("admin views chat photo", r.status_code, (hashlib.sha256(r.content).hexdigest(), r.headers.get("content-type"),
                r.headers.get("cache-control")), None, None))
    rec("report message", req("POST", f"{run}/messages/{msgs[0]['id']}/report", headers={**P, **J}, json={"reason": " not nice "}))
    rec("chat not member", req("GET", run + "/messages", headers=M2))
    mine = [x for x in req("GET", "/api/admin/reports", headers=A).json() if x["target_id"] == msgs[0]["id"]]
    ids += [x["id"] for x in mine]
    out.append(("report queued", 200, norm(mine, ids), None, None))
    rec("resolve remove message", req("POST", f"/api/admin/reports/{mine[0]['id']}/resolve", headers={**A, **J},
                                      json={"action": "remove_message"}))
    rec("chat after removal", req("GET", run + "/messages", headers=P))
    rec("delete running pod", req("DELETE", f"/api/admin/pods/{pod['id']}", headers=A))
    rec("check in", req("POST", run + "/checkins", headers={**P, **J}, json={"sessions_done": 3, "confidence": 4, "note": " good "}))
    rec("check in again", req("POST", run + "/checkins", headers={**P, **J}, json={"sessions_done": 1, "confidence": 2}))
    rec("detail after graduating", req("GET", run, headers=P))
    rec("certificate", req("GET", run + "/certificate", headers=P))
    rec("achievements", req("GET", f"/api/dogs/{d['id']}/achievements", headers=P))
    sent = _notices("parity+clerk_test@example.com") - notices
    out.append(("notifications sent", 200, sent, None, None))
    # the bell lists the newest 30; only this run's notices are comparable (the other server's run came first)
    bell = req("GET", "/api/notifications", headers=P)
    out.append(("bell", bell.status_code, norm(bell.json()[:sent], ids), None, None))
    rec("read all", req("POST", "/api/notifications/read-all", headers=P))
    bell = req("GET", "/api/notifications", headers=P)
    out.append(("bell after read", bell.status_code, norm(bell.json()[:sent], ids), None, None))
    rec("admin cancel pod", req("POST", f"/api/admin/pods/{pod['id']}/cancel", headers=A))
    rec("admin delete pod", req("DELETE", f"/api/admin/pods/{pod['id']}", headers=A))
    rec("admin delete pod again", req("DELETE", f"/api/admin/pods/{pod['id']}", headers=A))
    rec("certificate after pod removed", req("GET", run + "/certificate", headers=P))
    rec("delete dog", req("DELETE", f"/api/dogs/{d['id']}", headers=P))
    return out


def packs_cases(ctx):
    J, pk = {"Content-Type": "application/json"}, ctx["pack"]
    out = []
    for who in ("member", "member2", "parity", "admin", None):
        out += [(f"pack profile {who}", "GET", "/api/pack/profile", who, {}, None),
                (f"my packs {who}", "GET", "/api/pack/mine", who, {}, None),
                (f"pack messages {who}", "GET", f"/api/packs/{pk}/messages", who, {}, None)]
    out += [("pack messages bad id", "GET", "/api/packs/x/messages", "member", {}, None),
            ("post pack message not member", "POST", f"/api/packs/{pk}/messages", "parity", J, {"text": "hi"}),
            ("post pack message empty", "POST", f"/api/packs/{pk}/messages", "member", J, {"text": ""}),
            ("report unknown pack message", "POST", f"/api/packs/{pk}/messages/x/report", "member", J, {"reason": "rude words"}),
            ("report not member", "POST", f"/api/packs/{pk}/messages/x/report", "parity", J, {"reason": "rude words"}),
            ("profile bad body", "PUT", "/api/pack/profile", "parity", J, {"availability": ["never"], "postcode": "X" * 9}),
            ("profile opt in incomplete", "PUT", "/api/pack/profile", "parity", J, {"opted_in": True}),
            ("profile opt in not paid", "PUT", "/api/pack/profile", "parity", J, {"opted_in": True, "postcode": "BB7 1AA",
             "availability": ["weekends"], "interests": ["woodland"]})]
    return out


def packs_flows(base) -> list:
    P, J = tok("parity"), {"Content-Type": "application/json"}
    out = []
    req = lambda m, path, headers=None, **kw: httpx.request(m, base + path, timeout=60, headers={**RUN_IP, **(headers or {})}, **kw)  # noqa: E731
    for name, body in (("save profile", {"postcode": "bb7 1aa", "availability": ["weekends"], "interests": ["woodland"],
                                         "temperament": "calm", "bio": " Parity "}),
                       ("save profile opted out", {"opted_in": False})):
        r = req("PUT", "/api/pack/profile", headers={**P, **J}, json=body)
        out.append((name, r.status_code, norm(r.json()), r.headers.get("content-type")))
        r = req("GET", "/api/pack/profile", headers=P)
        out.append((name + " read back", r.status_code, norm(r.json()), None))
    return out


def sql(q: str) -> str:
    return __import__("subprocess").run(["sudo", "-u", "postgres", "psql", "-d", "wildhound", "-Atqc", q],
                                        capture_output=True, text=True, check=True).stdout.strip()


def pack_review_cases(ctx):
    """Read-only and refused admin pack requests (the monthly run itself is only run on test data, see the flow)."""
    J, pk, x = {"Content-Type": "application/json"}, ctx["pack"], "7f0c6a2e-0000-4c39-9b1a-1a2b3c4d5e6f"
    out = []
    for who in ("admin", "member", "parity", None, "bad"):
        out += [(f"admin packs {who}", "GET", "/api/admin/packs", who, {}, None),
                (f"admin available {who}", "GET", "/api/admin/packs/available", who, {}, None)]
    for who in ("member", None):
        out.append((f"run matching {who}", "POST", "/api/admin/packs/run", who, {}, None))
    out += [("run matching GET", "GET", "/api/admin/packs/run", "admin", {}, None),
            ("available POST", "POST", "/api/admin/packs/available", "admin", {}, None),
            ("decide unknown action", "POST", f"/api/admin/packs/{x}/maybe", "admin", {}, None),
            ("decide bad id", "POST", "/api/admin/packs/nope/approve", "admin", {}, None),
            ("approve approved pack", "POST", f"/api/admin/packs/{pk}/approve", "admin", {}, None),
            ("reject approved pack", "POST", f"/api/admin/packs/{pk}/reject", "admin", {}, None),
            ("decide as member", "POST", f"/api/admin/packs/{pk}/reject", "member", {}, None),
            ("remove from approved", "POST", f"/api/admin/packs/{pk}/remove/{ctx['uid']}", "admin", {}, None),
            ("add to approved", "POST", f"/api/admin/packs/{pk}/add/{ctx['uid']}", "admin", {}, None),
            ("add to unknown", "POST", f"/api/admin/packs/{x}/add/someone", "admin", {}, None),
            ("decide GET", "GET", f"/api/admin/packs/{pk}/approve", "admin", {}, None),
            ("decide trailing slash", "POST", f"/api/admin/packs/{pk}/approve/", "admin", {}, None)]
    # pack walks and photos: reads on the members' real pack, refusals everywhere else (nothing is written)
    for who in ("member", "member2", "parity", "admin", None):
        out.append((f"walks {who}", "GET", f"/api/packs/{pk}/walks", who, {}, None))
    w = "/api/packs/" + pk + "/walks"
    out += [("propose not member", "POST", w, "parity", J, {"title": "TEST_ x", "start_at": "2031-01-01T10:00:00Z"}),
            ("propose bad body", "POST", w, "member", J, {"title": "", "start_at": "soon", "note": "x" * 501}),
            ("propose no body", "POST", w, "member", J, None),
            ("propose past", "POST", w, "member", J, {"title": "TEST_ x", "start_at": "2020-01-01T10:00:00Z"}),
            ("propose bad adventure", "POST", w, "member", J, {"title": "TEST_ x", "start_at": "2031-01-01T10:00:00Z", "adventure_id": x}),
            ("propose unknown pack", "POST", f"/api/packs/{x}/walks", "member", J, {"title": "TEST_ x", "start_at": "2031-01-01T10:00:00Z"}),
            ("respond unknown walk", "POST", f"{w}/{x}/respond", "member", J, {"response": "in"}),
            ("respond bad value", "POST", f"{w}/{x}/respond", "member", J, {"response": "perhaps"}),
            ("respond bad walk id", "POST", f"{w}/nope/respond", "member", J, {"response": "in"}),
            ("cancel unknown walk", "POST", f"{w}/{x}/cancel", "member", {}, None),
            ("cancel not member", "POST", f"{w}/{x}/cancel", "parity", {}, None),
            ("calendar unknown walk", "GET", f"{w}/{x}/calendar.ics", "member", {}, None),
            ("calendar not member", "GET", f"{w}/{x}/calendar.ics", "parity", {}, None),
            ("photo unknown", "GET", f"/api/packs/{pk}/photos/{x}", "member", {}, None),
            ("photo bad id", "GET", f"/api/packs/{pk}/photos/nope", "member", {}, None),
            ("photo not member", "GET", f"/api/packs/{pk}/photos/{x}", "parity", {}, None),
            ("photos not member", "POST", f"/api/packs/{pk}/photos", "parity", {}, ("multipart", None)),
            ("photos none", "POST", f"/api/packs/{pk}/photos", "member", {}, ("multipart", None)),
            ("photos text too long", "POST", f"/api/packs/{pk}/photos", "member", {}, ("multipart", {"text": (None, "x" * 1001)})),
            ("photos gif", "POST", f"/api/packs/{pk}/photos", "member", {}, ("multipart", {"files": ("a.gif", b"GIF89a", "image/gif")})),
            ("photos walk not in pack", "POST", f"/api/packs/{pk}/photos", "member", {},
             ("multipart", [("files", ("a.png", b"\x89PNG\r\n\x1a\n", "image/png")), ("walk_id", (None, x))]))]
    # weather (real Open-Meteo; the outage cases are in apps/community/tests) and the admin place lookup
    at = ctx["at"]
    wx = lambda q: "/api/weather?" + __import__("urllib.parse").parse.urlencode(q)  # noqa: E731
    out += [("weather no time", "GET", wx({"place": "Clitheroe"}), "member", {}, None),
            ("weather bad time", "GET", wx({"at": "tomorrow"}), "member", {}, None),
            ("weather bad lat", "GET", wx({"at": at, "lat": "north", "lng": "1"}), "member", {}, None),
            ("weather place too long", "GET", wx({"at": at, "place": "x" * 201}), "member", {}, None),
            ("weather signed out", "GET", wx({"at": at, "place": "Clitheroe"}), None, {}, None),
            ("weather no location", "GET", wx({"at": at}), "member", {}, None),
            ("weather blank place", "GET", wx({"at": at, "place": "   "}), "member", {}, None),
            ("weather far ahead", "GET", wx({"at": "2031-06-01T10:00:00Z", "place": "Clitheroe"}), "member", {}, None),
            ("weather passed", "GET", wx({"at": "2024-06-01T10:00:00Z", "place": "Clitheroe"}), "member", {}, None),
            ("weather naive time", "GET", wx({"at": at.replace("Z", ""), "lat": "53.87", "lng": "-2.39"}), "member", {}, None),
            ("weather pinned", "GET", wx({"at": at, "lat": "53.87", "lng": "-2.39", "place": "Spring Wood"}), "member", {}, None),
            ("weather place", "GET", wx({"at": at, "place": "Clitheroe Castle, Clitheroe"}), "member", {}, None),
            ("weather unknown place", "GET", wx({"at": at, "place": "Qqzzxx Wwvvyy"}), "member", {}, None),
            ("geocode", "GET", "/api/admin/geocode?q=Pendle%20Hill", "admin", {}, None),
            ("geocode unknown", "GET", "/api/admin/geocode?q=Qqzzxx", "admin", {}, None),
            ("geocode missing", "GET", "/api/admin/geocode", "admin", {}, None),
            ("geocode short", "GET", "/api/admin/geocode?q=x", "admin", {}, None),
            ("geocode member", "GET", "/api/admin/geocode?q=Pendle", "member", {}, None)]
    return out


TEST_PC = {"TEST_pk_ann": ("ZQ1 1TA", 54.2, -2.10, "calm"), "TEST_pk_bob": ("ZQ1 2TA", 54.21, -2.11, "calm"),
           "TEST_pk_cy": ("ZQ1 3TA", 54.22, -2.12, "reactive"), "TEST_pk_dot": ("ZQ1 4TA", 54.23, -2.10, "reactive")}


def pack_review_flows(base) -> list:
    """Admin review on throwaway TEST_ members and TEST_ draft packs only (created here, deleted at the end):
    available list, unsafe add refused, move between drafts, remove, approve (notifications, Pack Starter) and reject."""
    A, month = tok("admin"), __import__("datetime").datetime.now(__import__("datetime").timezone.utc).strftime("%Y-%m")
    out, ids = [], list(TEST_PC)
    req = lambda m, path, headers=None, **kw: httpx.request(m, base + path, timeout=60, headers={**RUN_IP, **A, **(headers or {})}, **kw)  # noqa: E731
    try:
        for uid, (pc, lat, lng, temper) in TEST_PC.items():
            name = uid.split("_")[2].title()
            sql(f"insert into users (user_id, email, first_name, role, env, membership_status) values "
                f"('{uid}', '{uid}@example.invalid', '{name}', 'member', 'preview', 'active');"
                f"insert into dogs (owner_id, name, breed) values ('{uid}', 'TEST_ dog {name}', 'Collie');"
                f"insert into pack_profiles (user_id, opted_in, postcode, availability, interests, temperament, good_with_dogs) "
                f"values ('{uid}', true, '{pc}', '{{weekends}}', '{{woodland}}', '{temper}', true);"
                f"insert into geo_cache (q, lat, lng, name) values ('pc:{pc.replace(' ', '')}', {lat}, {lng}, '') on conflict do nothing")
        d1 = sql(f"insert into packs (name, month, status, reasons) values ('TEST_ Draft 1', '{month}', 'draft', '{{test}}') returning id")
        d2 = sql(f"insert into packs (name, month, status, reasons) values ('TEST_ Draft 2', '{month}', 'draft', '{{test}}') returning id")
        sql(f"insert into pack_members (pack_id, user_id, position) values ('{d1}', 'TEST_pk_ann', 0), ('{d1}', 'TEST_pk_cy', 1),"
            f" ('{d2}', 'TEST_pk_bob', 0)")
        keep = lambda xs: [x for x in xs if str(x.get("user_id", x.get("name", ""))).startswith("TEST_")]  # noqa: E731
        r = req("GET", "/api/admin/packs/available")
        out.append(("available", r.status_code, keep(r.json())))
        for name, path in (("unsafe add", f"{d1}/add/TEST_pk_dot"), ("move from other draft", f"{d1}/add/TEST_pk_bob"),
                           ("add again", f"{d1}/add/TEST_pk_bob"), ("approve emptied draft", f"{d2}/approve"),
                           ("remove", f"{d1}/remove/TEST_pk_cy"), ("remove again", f"{d1}/remove/TEST_pk_cy"),
                           ("approve", f"{d1}/approve"), ("approve again", f"{d1}/approve"), ("reject", f"{d2}/reject")):
            r = req("POST", f"/api/admin/packs/{path}")
            out.append((name, r.status_code, norm(r.json(), (d1, d2))))
        r = req("GET", "/api/admin/packs")
        out.append(("listed", r.status_code, norm(keep(r.json()), (d1, d2))))
        out.append(("effects", 200, sql("select string_agg(x, ';' order by x) from ("
                                        "select user_id || ':' || text as x from notifications where user_id like 'TEST_pk_%' union all "
                                        "select user_id || ':' || badge || ':' || detail from achievements where user_id like 'TEST_pk_%' union all "
                                        "select user_id || ':' || coalesce(pack_waiting_since, '-') from users where user_id like 'TEST_pk_%') t")))
    finally:
        sql("delete from packs where name like 'TEST\\_ Draft %'; delete from users where user_id like 'TEST\\_pk\\_%';"
            "delete from geo_cache where q like 'pc:ZQ1%TA'")
    return out


def pack_walk_flows(base) -> list:
    """Walk planner on a throwaway TEST_ pack of the two test members (deleted at the end, with the notifications it
    caused): invite, replies, calendar file, photos, cancel, permissions."""
    M1, M2, J = tok("member"), tok("member2"), {"Content-Type": "application/json"}
    req = lambda m, path, who, headers=None, **kw: httpx.request(m, base + path, timeout=60, headers={**RUN_IP, **who, **(headers or {})}, **kw)  # noqa: E731
    u1, u2 = (req("GET", "/api/me", t).json()["user_id"] for t in (M1, M2))
    month = __import__("datetime").datetime.now(__import__("datetime").timezone.utc).strftime("%Y-%m")
    out = []
    pk = sql(f"insert into packs (name, month, status, reasons) values ('TEST_ Walk Pack', '{month}', 'approved', '{{test}}') returning id")
    try:
        sql(f"insert into pack_members (pack_id, user_id, position) values ('{pk}', '{u1}', 0), ('{pk}', '{u2}', 1)")
        w = f"/api/packs/{pk}/walks"
        body = {"title": " TEST_ parity walk; hills, woods ", "start_at": WALK_AT, "meeting_point": " Car park, Spring Lane ",
                "note": " Towels\nand treats "}
        r = req("POST", w, M1, J, json=body)
        walk = r.json()
        wid = walk.get("id", "")
        ids = (pk, wid, u1, u2)
        out.append(("propose", r.status_code, norm(walk, ids)))
        out.append(("invitation", 200, sql(f"select string_agg(user_id || ':' || text || ':' || link, ';') from notifications "
                                           f"where text like '%TEST\\_ parity walk%' and user_id in ('{u1}', '{u2}')").replace(u2, "<u2>")))
        for name, who, b in (("reply maybe", M2, {"response": "maybe"}), ("reply out", M2, {"response": "out"}),
                             ("reply bad", M2, {"response": "never"})):
            r = req("POST", f"{w}/{wid}/respond", who, J, json=b)
            out.append((name, r.status_code, norm(r.json(), ids)))
        for name, who in (("list member", M1), ("list member2", M2)):
            r = req("GET", w, who)
            out.append((name, r.status_code, norm(r.json(), ids)))
        r = req("GET", f"{w}/{wid}/calendar.ics", M2)
        import re
        ics = re.sub(r"DTSTAMP:\d{8}T\d{6}Z", "DTSTAMP:<now>", r.text.replace(wid, "<id>"))
        out.append(("calendar", r.status_code, ics, r.headers.get("content-type"), r.headers.get("content-disposition")))
        png = b"\x89PNG\r\n\x1a\n" + bytes(range(64))
        r = req("POST", f"/api/packs/{pk}/photos", M2, files=[("files", ("TEST_a.png", png, "image/png")),
                                                              ("files", ("TEST_b.webp", b"RIFF0000WEBP", "image/webp")),
                                                              ("text", (None, " TEST_ photos ")), ("walk_id", (None, wid))])
        msg = r.json()
        out.append(("photos", r.status_code, norm({**msg, "photo_ids": len(msg.get("photo_ids", []))}, ids)))
        r = req("GET", f"/api/packs/{pk}/photos/{(msg.get('photo_ids') or ['x'])[0]}", M1)
        out.append(("photo", r.status_code, hashlib.sha256(r.content).hexdigest(), r.headers.get("content-type")))
        r = req("POST", f"/api/packs/{pk}/photos", M1, files=[("files", (f"TEST_{i}.png", png, "image/png")) for i in range(5)])
        out.append(("five photos", r.status_code, r.json()))
        r = req("GET", f"/api/packs/{pk}/messages", M1)
        out.append(("chat shows photos", r.status_code, [(x["text"], x["walk_title"], len(x["photo_ids"])) for x in r.json()]))
        for name, who in (("cancel by other member", M2), ("cancel by proposer", M1), ("cancel again", M1)):
            r = req("POST", f"{w}/{wid}/cancel", who)
            out.append((name, r.status_code, r.content, r.headers.get("content-type")))
        for name, m, path, b in (("list after cancel", "GET", w, None), ("reply after cancel", "POST", f"{w}/{wid}/respond", {"response": "in"}),
                                 ("calendar after cancel", "GET", f"{w}/{wid}/calendar.ics", None)):
            r = req(m, path, M2, J if b else None, json=b) if b else req(m, path, M2)
            out.append((name, r.status_code, r.json()))
        out.append(("no cancel notification", 200, sql(f"select count(*) from notifications where text like '%TEST\\_ parity walk%'")))
    finally:
        sql(f"delete from notifications where text like '%TEST\\_ parity walk%' and user_id in ('{u1}', '{u2}');"
            f"delete from packs where id = '{pk}'")
    return out


def packs2_flows(base) -> list:
    return pack_review_flows(base) + pack_walk_flows(base)


WALK_AT = (__import__("datetime").datetime.now(__import__("datetime").timezone.utc) + __import__("datetime").timedelta(days=4)
           ).replace(hour=10, minute=0, second=0, microsecond=0).strftime("%Y-%m-%dT%H:%M:%SZ")


def shop_cases(ctx):
    J, x = {"Content-Type": "application/json"}, "7f0c6a2e-0000-4c39-9b1a-1a2b3c4d5e6f"
    good = {"name": "TEST_ x", "price_gbp": 5, "stock": 1}
    out = []
    for who in ("member", "member2", "parity", "admin", None, "bad"):
        out += [(f"products {who}", "GET", "/api/shop/products", who, {}, None),
                (f"orders {who}", "GET", "/api/shop/orders", who, {}, None),
                (f"admin products {who}", "GET", "/api/admin/shop/products", who, {}, None),
                (f"admin orders {who}", "GET", "/api/admin/shop/orders", who, {}, None)]
    out += [("create as member", "POST", "/api/admin/shop/products", "member", J, good),
            ("create bad body", "POST", "/api/admin/shop/products", "admin", J, {"name": "", "price_gbp": 0, "stock": -1}),
            ("create bad sizes", "POST", "/api/admin/shop/products", "admin", J, {**good, "sizes": {"XXXL": 1}}),
            ("create bad image", "POST", "/api/admin/shop/products", "admin", J, {**good, "image_file_id": x}),
            ("create bad skill", "POST", "/api/admin/shop/products", "admin", J, {**good, "requires_skill": "no-such-skill"}),
            ("create no body", "POST", "/api/admin/shop/products", "admin", J, None),
            ("update unknown", "PUT", f"/api/admin/shop/products/{x}", "admin", J, good),
            ("delete unknown", "DELETE", f"/api/admin/shop/products/{x}", "admin", {}, None),
            ("order unknown", "PATCH", f"/api/admin/shop/orders/{x}", "admin", J, {"status": "dispatched"}),
            ("order bad id", "PATCH", "/api/admin/shop/orders/nope", "admin", J, {"status": "dispatched"}),
            ("order bad status", "PATCH", f"/api/admin/shop/orders/{x}", "admin", J, {"status": "lost"}),
            ("order as member", "PATCH", f"/api/admin/shop/orders/{x}", "member", J, {"status": "dispatched"}),
            ("delivery bad", "PUT", "/api/admin/shop/delivery", "admin", J, {"delivery_gbp": 101}),
            ("delivery as member", "PUT", "/api/admin/shop/delivery", "member", J, {"delivery_gbp": 3.95})]
    return out


def shop_flows(base) -> list:
    """Admin product lifecycle and order handling on TEST_ records only (deleted at the end). Delivery is saved
    with its current value, so nothing changes."""
    A, M, J = tok("admin"), tok("member"), {"Content-Type": "application/json"}
    req = lambda m, path, who, **kw: httpx.request(m, base + path, timeout=60, headers={**RUN_IP, **who, **J}, **kw)  # noqa: E731
    out, pid = [], ""
    uid = req("GET", "/api/me", M).json()["user_id"]
    oid = sql(f"insert into shop_orders (session_id, user_id, customer_name, subtotal_pence, delivery_pence, total_pence, status) "
              f"values ('TEST_parity_{uuid4()}', '{uid}', 'TEST_ order', 1400, 395, 1795, 'paid') returning id")
    try:
        sql(f"insert into shop_order_lines (order_id, product_id, size, name, quantity, unit_pence, position) "
            f"values ('{oid}', null, 'M', 'TEST_ hoodie (M)', 1, 1400, 0)")
        r = req("POST", "/api/admin/shop/products", A, json={"name": " TEST_ parity hoodie", "price_gbp": 45.5, "stock": 999,
                                                             "sizes": {"L": 2, "S": 3}, "description": "TEST_"})
        pid = r.json().get("id", "")
        out.append(("create sized", r.status_code, norm(r.json(), (pid,))))
        r = req("PUT", f"/api/admin/shop/products/{pid}", A, json={"name": "TEST_ parity mug", "price_gbp": 14, "stock": 7,
                                                                   "members_only": True, "active": False})
        out.append(("update to unsized", r.status_code, norm(r.json(), (pid,))))
        r = req("GET", "/api/shop/products", M)
        out.append(("inactive hidden from members", r.status_code, any(p["id"] == pid for p in r.json())))
        r = req("DELETE", f"/api/admin/shop/products/{pid}", A)
        out.append(("delete", r.status_code, r.content, r.headers.get("content-type")))
        r = req("PUT", f"/api/admin/shop/products/{pid}", A, json={"name": "TEST_ again", "price_gbp": 1, "stock": 1})
        out.append(("update deleted", r.status_code, r.json()))
        out.append(("deleted gone from admin", 200, any(p["id"] == pid for p in req("GET", "/api/admin/shop/products", A).json())))
        for name, body in (("dispatch", {"status": "dispatched", "note": " TEST_ sent "}), ("dispatch again", {"status": "dispatched"}),
                           ("fulfil", {"status": "fulfilled"}), ("back to paid", {"status": "paid"})):
            r = req("PATCH", f"/api/admin/shop/orders/{oid}", A, json=body)
            out.append((name, r.status_code, r.content, r.headers.get("content-type")))
        mine = [o for o in req("GET", "/api/shop/orders", M).json() if o["id"] == oid]
        out.append(("member sees order", 200, norm(mine, (oid,))))
        out.append(("order notices", 200, sql(f"select string_agg(text, ';' order by created_at) from notifications where user_id = '{uid}' "
                                               f"and text like 'Your Wild Hound order is %' and created_at > now() - interval '1 minute'")))
        cur = httpx.get("http://127.0.0.1:8001/api/payments/pricing", timeout=30).json()["delivery_gbp"]
        r = req("PUT", "/api/admin/shop/delivery", A, json={"delivery_gbp": cur})
        out.append(("delivery unchanged", r.status_code, r.content, cur))
    finally:
        sql(f"delete from notifications where user_id = '{uid}' and text like 'Your Wild Hound order is %' "
            f"and created_at > now() - interval '5 minutes'; delete from shop_orders where id = '{oid}';"
            f"delete from shop_products where name like 'TEST\\_ %'")
    return out


def commerce_cases(ctx):
    J, x, o = {"Content-Type": "application/json"}, "7f0c6a2e-0000-4c39-9b1a-1a2b3c4d5e6f", "http://127.0.0.1:3000"
    out = []
    for who in ("member", "parity", "admin", None):
        out += [(f"pricing {who}", "GET", "/api/payments/pricing", who, {}, None),
                (f"events {who}", "GET", "/api/events", who, {}, None),
                (f"bookings {who}", "GET", "/api/bookings", who, {}, None),
                (f"admin events {who}", "GET", "/api/admin/events", who, {}, None),
                (f"stuck {who}", "GET", "/api/admin/payments/stuck", who, {}, None)]
    ck = "/api/payments/checkout"
    out += [("checkout bad origin", "POST", ck, "member", J, {"kind": "membership", "origin_url": "https://evil.example"}),
            ("checkout no terms", "POST", ck, "parity", J, {"kind": "membership", "origin_url": o}),
            ("checkout admin_free not admin", "POST", ck, "member", J, {"kind": "membership", "origin_url": o, "admin_free": True}),
            ("checkout already member", "POST", ck, "member", J, {"kind": "membership", "origin_url": o, "terms_version": TERMS}),
            ("checkout bad kind", "POST", ck, "member", J, {"kind": "gift", "origin_url": o}),
            ("checkout unlock no dog", "POST", ck, "member", J, {"kind": "skill_unlock", "origin_url": o, "terms_version": TERMS, "dog_id": x}),
            ("checkout unlock no skill", "POST", ck, "member", J, {"kind": "skill_unlock", "origin_url": o, "terms_version": TERMS,
                                                                   "dog_id": ctx["mdogs"][0], "skill_slug": "nope"}),
            ("checkout empty basket", "POST", ck, "member", J, {"kind": "shop", "origin_url": o, "terms_version": TERMS}),
            ("checkout gone product", "POST", ck, "member", J, {"kind": "shop", "origin_url": o, "terms_version": TERMS,
                                                                "items": [{"product_id": "nope", "quantity": 1}]}),
            ("checkout no size", "POST", ck, "member", J, {"kind": "shop", "origin_url": o, "terms_version": TERMS,
                                                           "items": [{"product_id": "whc-hoodie", "quantity": 1}]}),
            ("checkout size on unsized", "POST", ck, "member", J, {"kind": "shop", "origin_url": o, "terms_version": TERMS,
                                                                   "items": [{"product_id": "whc-mug", "quantity": 1, "size": "M"}]}),
            ("checkout too many", "POST", ck, "member", J, {"kind": "shop", "origin_url": o, "terms_version": TERMS,
                                                            "items": [{"product_id": "whc-mug", "quantity": 99}, {"product_id": "whc-mug", "quantity": 99}]}),
            ("checkout members only", "POST", ck, "parity", J, {"kind": "shop", "origin_url": o, "terms_version": TERMS,
                                                                "items": [{"product_id": "whc-skills-book", "quantity": 1}]}),
            ("checkout signed out", "POST", ck, None, J, {"kind": "membership", "origin_url": o}),
            ("status unknown", "GET", "/api/payments/status/cs_test_nope", None, {}, None),
            ("retry unknown", "POST", "/api/admin/payments/cs_test_nope/retry", "admin", {}, None),
            ("retry as member", "POST", "/api/admin/payments/cs_test_nope/retry", "member", {}, None),
            ("portal no billing", "POST", "/api/payments/portal", "parity", J, {"origin_url": o}),
            ("portal bad origin", "POST", "/api/payments/portal", "member", J, {"origin_url": "https://evil.example"}),
            ("end membership not admin", "POST", "/api/admin/shortcuts/end-membership", "member", {}, None),
            ("webhook unsigned", "POST", "/api/stripe/webhook", None, J, {"id": "evt_x", "type": "checkout.session.completed"}),
            ("webhook bad signature", "POST", "/api/stripe/webhook", None, {**J, "Stripe-Signature": "t=1,v1=abc"}, {"id": "evt_x"}),
            ("book unknown event", "POST", f"/api/events/{x}/book", "member", J, {"dog_id": x, "origin_url": o, "terms_version": TERMS}),
            ("book no terms", "POST", f"/api/events/{x}/book", "member", J, {"dog_id": x, "origin_url": o}),
            ("cancel bad kind", "POST", f"/api/bookings/party/{x}/cancel", "member", {}, None),
            ("cancel unknown", "POST", f"/api/bookings/walk/{x}/cancel", "member", {}, None),
            ("event update unknown", "PUT", f"/api/admin/events/{x}", "admin", J, {"kind": "walk", "title": "t", "start_at": "2031-01-01T10:00:00Z", "duration_min": 60, "capacity": 5}),
            ("event create bad", "POST", "/api/admin/events", "admin", J, {"kind": "party"}),
            ("event create bad skill", "POST", "/api/admin/events", "admin", J, {"kind": "walk", "title": "TEST_", "start_at": "2031-01-01T10:00:00Z", "duration_min": 60, "capacity": 5, "skill_slug": "nope"}),
            ("event cancel unknown", "POST", f"/api/admin/events/{x}/cancel", "admin", {}, None),
            ("event bookings unknown", "GET", f"/api/admin/events/{x}/bookings", "admin", {}, None),
            ("attendance bad kind", "PATCH", f"/api/admin/bookings/party/{x}", "admin", J, {"attended": True}),
            ("attendance unknown", "PATCH", f"/api/admin/bookings/walk/{x}", "admin", J, {"attended": True}),
            ("events as member POST", "POST", "/api/events", "member", {}, None)]
    return out


TERMS = "2026-12-21"


def signed(event: dict) -> tuple[str, dict]:
    import hmac
    import time
    from dotenv import dotenv_values
    secret = __import__("os").environ.get("STRIPE_WEBHOOK_SECRET") or dotenv_values("/app/backend/.env").get("STRIPE_WEBHOOK_SECRET", "")
    payload, t = json.dumps(event), int(time.time())
    sig = hmac.new(secret.encode(), f"{t}.{payload}".encode(), hashlib.sha256).hexdigest()
    return payload, {"Stripe-Signature": f"t={t},v1={sig}", "Content-Type": "application/json"}


def commerce_flows(base) -> list:
    """Bookings and payments on throwaway TEST_ records only: a TEST_ dog of the test member, TEST_ events, TEST_ payment
    records and real Stripe test-mode checkout sessions (no money moves). Everything is deleted at the end."""
    A, M, P, J = tok("admin"), tok("member"), tok("parity"), {"Content-Type": "application/json"}
    req = lambda m, path, who, **kw: httpx.request(m, base + path, timeout=60, headers={**RUN_IP, **J, **who}, **kw)  # noqa: E731
    o, out, sids = "http://127.0.0.1:3000", [], []
    uid = req("GET", "/api/me", M).json()["user_id"]
    puid = req("GET", "/api/me", P).json()["user_id"]
    terms = sql(f"select coalesce(quote_literal(terms_version), 'null') || ',' || coalesce(quote_literal(terms_accepted_at), 'null') "
                f"from users where user_id = '{puid}'").split(",")
    dog = sql(f"insert into dogs (owner_id, name, breed) values ('{uid}', 'TEST_ Parity Pup', 'Collie') returning id")
    skill = sql("select slug from skills where active and not default_unlocked and not requires_all_previous order by \"order\" limit 1")
    ids = (dog, uid)
    try:
        start = (__import__("datetime").datetime.now(__import__("datetime").timezone.utc) + __import__("datetime").timedelta(days=5)).strftime("%Y-%m-%dT10:00:00Z")
        r = req("POST", "/api/admin/events", A, json={"kind": "walk", "title": "TEST_ parity walk", "start_at": start, "duration_min": 90, "capacity": 2, "location": "TEST_"})
        walk = r.json().get("id", "")
        out.append(("create walk", r.status_code, norm(r.json(), (walk,))))
        r = req("POST", "/api/admin/events", A, json={"kind": "assessment", "title": "TEST_ parity assessment", "start_at": start, "duration_min": 60, "capacity": 1})
        ass = r.json().get("id", "")
        ids += (walk, ass)
        out.append(("update walk kind", req("PUT", f"/api/admin/events/{walk}", A, json={"kind": "assessment", "title": "x", "start_at": start, "duration_min": 60, "capacity": 2}).json(),))
        out.append(("listed for member", 200, norm([e for e in req("GET", "/api/events", M).json() if e["id"] in (walk, ass)], ids)))
        bk = {"dog_id": dog, "origin_url": o, "terms_version": TERMS}
        r = req("POST", f"/api/events/{walk}/book", M, json=bk)
        bid = r.json().get("booking_id", "")
        ids += (bid,)
        out.append(("book free walk", r.status_code, norm(r.json(), ids)))
        out.append(("book again", req("POST", f"/api/events/{walk}/book", M, json=bk).json(),))
        r = req("POST", f"/api/events/{ass}/book", M, json=bk)
        pay = r.json()
        abid = pay.get("booking_id", "")
        ids += (abid,)
        out.append(("book paid assessment", r.status_code, pay.get("status"), (pay.get("checkout_url") or "")[:31]))
        asid = sql(f"select session_id from event_bookings where id = '{abid}'") if abid else ""
        sids.append(asid)
        out.append(("assessment full while held", req("POST", f"/api/events/{ass}/book", P, json=bk).status_code))
        r = req("GET", f"/api/payments/status/{asid}", {})
        out.append(("status pending", r.status_code, norm(r.json(), (asid,))))
        payload, h = signed({"id": "evt_TEST", "object": "event", "type": "checkout.session.expired",
                             "data": {"object": {"id": asid, "object": "checkout.session", "payment_status": "unpaid"}}})
        r = httpx.post(base + "/api/stripe/webhook", content=payload, headers=h, timeout=60)
        out.append(("webhook expired", r.status_code, r.json(), sql(f"select status || ':' || cancel_reason from event_bookings where id = '{abid}'")))
        r = req("PATCH", f"/api/admin/bookings/walk/{bid}", A, json={"attended": True})
        out.append(("attended", r.status_code, norm(r.json(), ids)))
        out.append(("my bookings", 200, norm([b for b in req("GET", "/api/bookings", M).json() if b["event_id"] in (walk, ass)], ids)))
        r = req("POST", f"/api/bookings/walk/{bid}/cancel", M)
        out.append(("member cancel", r.status_code, r.json()))
        r = req("POST", f"/api/admin/events/{walk}/cancel", A)
        out.append(("cancel event", r.status_code, r.json(), req("POST", f"/api/admin/events/{walk}/cancel", A).json()))
        out.append(("event bookings", 200, norm(req("GET", f"/api/admin/events/{walk}/bookings", A).json(), ids)))
        # checkouts: real Stripe test-mode sessions (nothing is paid)
        for name, who, body in (("membership checkout", P, {"kind": "membership"}),
                                ("unlock checkout", M, {"kind": "skill_unlock", "dog_id": dog, "skill_slug": skill}),
                                ("shop checkout", M, {"kind": "shop", "items": [{"product_id": "whc-sticker", "quantity": 2}]})):
            r = req("POST", "/api/payments/checkout", who, json={**body, "origin_url": o, "terms_version": TERMS})
            sid = r.json().get("session_id", "")
            sids.append(sid)
            out.append((name, r.status_code, (r.json().get("checkout_url") or "")[:31], sid[:8],
                        sql(f"select kind || ':' || amount_cents || ':' || status || ':' || coalesce(description, '') from payment_transactions where session_id = '{sid}'")))
        # a paid unlock arrives by webhook: handed over once, even when Stripe redelivers it
        tsid = f"cs_test_TEST_{uuid4().hex}"
        sids.append(tsid)
        sql(f"insert into payment_transactions (session_id, user_id, kind, dog_id, skill_slug, description, amount_cents, currency, status, payment_status) "
            f"values ('{tsid}', '{uid}', 'skill_unlock', '{dog}', '{skill}', 'TEST_ unlock', 499, 'gbp', 'initiated', 'pending')")
        payload, h = signed({"id": "evt_TEST2", "object": "event", "type": "checkout.session.completed",
                             "data": {"object": {"id": tsid, "object": "checkout.session", "payment_status": "paid", "amount_total": 499,
                                                 "payment_intent": f"pi_TEST_{uuid4().hex[:8]}"}}})
        for n in (1, 2):
            r = httpx.post(base + "/api/stripe/webhook", content=payload, headers=h, timeout=60)
            out.append((f"webhook paid #{n}", r.status_code, r.json()))
        out.append(("handed over once", 200, sql(f"select (select count(*) from skill_unlocks where dog_id = '{dog}') || ':' || "
                                                  f"(select coalesce(sum(points), 0) from points_ledger where dog_id = '{dog}') || ':' || "
                                                  f"(select fulfilled || ':' || fulfil_attempts || ':' || status from payment_transactions where session_id = '{tsid}')")))
        out.append(("status fulfilled", 200, norm(req("GET", f"/api/payments/status/{tsid}", {}).json(), (tsid,))))
        out.append(("retry fulfilled", norm(req("POST", f"/api/admin/payments/{tsid}/retry", A).json(), (tsid,))))
        out.append(("member notices", 200, sql(f"select string_agg(text, ';' order by created_at) from notifications where user_id = '{uid}' "
                                                f"and (text like '%TEST\\_ Parity Pup%' or text like '%TEST\\_ parity%') and created_at > now() - interval '2 minutes'")))
    finally:
        sql(f"update users set terms_version = {terms[0]}, terms_accepted_at = {terms[1]} where user_id = '{puid}'")  # as before the run
        sid_list = "','".join(x for x in sids if x)
        sql(f"delete from notifications where user_id = '{uid}' and (text like '%TEST\\_ Parity Pup%' or text like '%TEST\\_ parity%');"
            f"delete from payment_transactions where session_id in ('{sid_list}') or description like '%TEST\\_ Parity Pup%';"
            f"delete from events where title like 'TEST\\_ parity %'; delete from dogs where id = '{dog}'")
    return out


def pdf_summary(content: bytes):
    """A PDF embeds its creation time and id: compare its text (certificate ids masked), pages, title and images."""
    import io
    import re
    from pypdf import PdfReader
    r = PdfReader(io.BytesIO(content))
    text = re.sub(r"Certificate ID [0-9A-F-]{8}", "Certificate ID <id>", "\n".join(pg.extract_text() for pg in r.pages))
    return {"pages": len(r.pages), "title": (r.metadata or {}).get("/Title"), "text": text,
            "images": [len(pg.images) for pg in r.pages]}


def call(base, method, path, who, headers, body):
    h = {**(tok(who) if who not in (None, "bad") else {}), **RUN_IP, **headers}
    if who == "bad":
        h["Authorization"] = "Bearer not.a.token"
    kw = {}
    if isinstance(body, tuple) and body[0] == "multipart":
        kw["files"] = body[1] or {"note": (None, "no file")}  # always multipart; "no file" case has a text part only
    elif isinstance(body, str):
        kw["content"] = body
    elif body is not None:
        kw["content"] = json.dumps(body)
    r = httpx.request(method, base + path, headers=h, timeout=30, **kw)
    ctype = r.headers.get("content-type", "")
    payload = r.json() if ctype.startswith("application/json") and r.content else (
        pdf_summary(r.content) if ctype == "application/pdf" else
        "sha256:" + hashlib.sha256(r.content).hexdigest() if r.content else "")
    if isinstance(payload, dict) and "generated_at" in payload:
        payload["generated_at"] = "<set>" if payload["generated_at"] else payload["generated_at"]
    return r.status_code, payload, {k: r.headers.get(k).replace(base, "<base>") for k in HEADERS if r.headers.get(k) is not None}


def core_flows(base) -> list:
    """Success paths of the write endpoints, run on one server; volatile values (ids, times) are normalised."""
    A, M = tok("admin"), tok("member")
    out = []
    about = httpx.get(base + "/api/content/about", timeout=30).json()
    sections = [{k: v for k, v in s.items() if k in ("id", "title", "body", "file_id")} for s in about["sections"]]
    r = httpx.put(base + "/api/admin/content/about", headers=A, json={"sections": sections}, timeout=30)
    body = r.json()
    out.append(("about save (unchanged content)", r.status_code, {**body, "updated_at": bool(body.get("updated_at"))}))
    png = b"\x89PNG\r\n\x1a\n" + bytes(range(256)) * 4
    r = httpx.post(base + "/api/admin/files", headers=A, files={"file": ("TEST_parity.png", png, "image/png")}, timeout=60)
    f = r.json()
    fid = f.get("id", "")
    out.append(("upload", r.status_code, {**f, "id": len(fid), "created_at": bool(f.get("created_at")),
                                          "url": f.get("url", "").replace(fid, "<id>")}))
    g = httpx.get(base + f"/api/files/{fid}", headers=M, timeout=60)
    out.append(("download", g.status_code, (hashlib.sha256(g.content).hexdigest(), g.headers.get("content-type"),
                                            g.headers.get("content-disposition"))))
    out.append(("listed", 200, any(x["id"] == fid for x in httpx.get(base + "/api/admin/files", headers=A, timeout=30).json())))
    d = httpx.delete(base + f"/api/admin/files/{fid}", headers=A, timeout=30)
    out.append(("delete", d.status_code, d.content))
    g = httpx.get(base + f"/api/files/{fid}", headers=M, timeout=30)
    out.append(("gone after delete", g.status_code, g.json()))
    return out


def explore_cases(ctx):
    J, x = {"Content-Type": "application/json"}, "7f0c6a2e-0000-4c39-9b1a-1a2b3c4d5e6f"
    out = []
    for who in ("member", "parity", "admin", None):
        out += [(f"adventures {who}", "GET", "/api/adventures", who, {}, None),
                (f"admin adventures {who}", "GET", "/api/admin/adventures", who, {}, None)]
    base = {"title": "TEST_ x"}
    out += [("fav unknown", "PUT", f"/api/adventures/{x}/favourite", "member", {}, None),
            ("fav bad id", "PUT", "/api/adventures/nope/favourite", "member", {}, None),
            ("unfav bad id", "DELETE", "/api/adventures/nope/favourite", "member", {}, None),
            ("fav anon", "PUT", f"/api/adventures/{x}/favourite", None, {}, None),
            ("create not admin", "POST", "/api/admin/adventures", "member", J, base),
            ("create empty title", "POST", "/api/admin/adventures", "admin", J, {"title": ""}),
            ("create http map", "POST", "/api/admin/adventures", "admin", J, {**base, "map_url": "http://x"}),
            ("create bad pin", "POST", "/api/admin/adventures", "admin", J, {**base, "lat": 10, "lng": 50}),
            ("create bad difficulty", "POST", "/api/admin/adventures", "admin", J, {**base, "difficulty": "insane"}),
            ("create bad image", "POST", "/api/admin/adventures", "admin", J, {**base, "image_file_id": x}),
            ("create bad json", "POST", "/api/admin/adventures", "admin", J, "{"),
            ("update unknown", "PUT", f"/api/admin/adventures/{x}", "admin", J, base),
            ("update bad id", "PUT", "/api/admin/adventures/nope", "admin", J, base),
            ("delete unknown", "DELETE", f"/api/admin/adventures/{x}", "admin", {}, None),
            ("delete not admin", "DELETE", f"/api/admin/adventures/{x}", "member", {}, None)]
    adv = sql("select id from adventures where active and not is_deleted order by created_at limit 1")
    for who in ("member", "parity", "admin"):
        out.append((f"reviews {who}", "GET", f"/api/adventures/{adv}/reviews", who, {}, None))
    for st in ("pending", "approved", "rejected", "all", "bogus"):
        out.append((f"admin reviews {st}", "GET", f"/api/admin/reviews?status={st}", "admin", {}, None))
    rv = {"rating": 4, "text": "x"}
    out += [("admin reviews member", "GET", "/api/admin/reviews", "member", {}, None),
            ("reviews unknown adv", "GET", f"/api/adventures/{x}/reviews", "member", {}, None),
            ("reviews anon", "GET", f"/api/adventures/{adv}/reviews", None, {}, None),
            ("review unknown adv", "PUT", f"/api/adventures/{x}/reviews/mine", "member", J, rv),
            ("review rating 6", "PUT", f"/api/adventures/{adv}/reviews/mine", "member", J, {"rating": 6}),
            ("review no rating", "PUT", f"/api/adventures/{adv}/reviews/mine", "member", J, {}),
            ("review long text", "PUT", f"/api/adventures/{adv}/reviews/mine", "member", J, {"rating": 3, "text": "y" * 1501}),
            ("review other dog", "PUT", f"/api/adventures/{adv}/reviews/mine", "parity", J, {"rating": 3, "dog_id": x}),
            ("delete review bad id", "DELETE", "/api/adventures/nope/reviews/mine", "member", {}, None),
            ("decide unknown", "POST", f"/api/admin/reviews/{x}/decision", "admin", J, {"status": "approved"}),
            ("decide bad id", "POST", "/api/admin/reviews/nope/decision", "admin", J, {"status": "approved"}),
            ("decide bad status", "POST", f"/api/admin/reviews/{x}/decision", "admin", J, {"status": "pending"}),
            ("decide not admin", "POST", f"/api/admin/reviews/{x}/decision", "member", J, {"status": "approved"})]
    return out


def explore_flows(base) -> list:
    """Adventures on TEST_ records only; the member's own favourites on other adventures are left untouched."""
    A, M, J = tok("admin"), tok("member"), {"Content-Type": "application/json"}
    req = lambda m, path, who, **kw: httpx.request(m, base + path, timeout=60, headers={**RUN_IP, **J, **who}, **kw)  # noqa: E731
    out, adv = [], ""
    try:
        body = {"title": "TEST_ parity fell", "area": "Lakes", "difficulty": "challenging", "distance_km": 12.5, "duration_hours": 5,
                "map_url": "https://maps.example/x", "lat": 54.5, "lng": -3.0, "route": [[54.5, -3.0], [54.51, -3.01]]}
        r = req("POST", "/api/admin/adventures", A, json=body)
        adv = r.json().get("id", "")
        out.append(("create", r.status_code, norm(r.json(), (adv,))))
        mine = lambda: norm([a for a in req("GET", "/api/adventures", M).json() if a["id"] == adv], (adv,))  # noqa: E731
        out.append(("member sees it", mine()))
        r = req("PUT", f"/api/adventures/{adv}/favourite", M)
        out.append(("favourite", r.status_code, r.headers.get("content-type"), mine()))
        out.append(("favourite again", req("PUT", f"/api/adventures/{adv}/favourite", M).status_code, mine()))
        r = req("PUT", f"/api/admin/adventures/{adv}", A, json={**body, "title": "TEST_ parity fell 2", "active": False, "route": []})
        out.append(("update hidden", r.status_code, norm(r.json(), (adv,)), mine()))
        out.append(("fav hidden", req("PUT", f"/api/adventures/{adv}/favourite", M).json()))
        out.append(("admin lists hidden", norm([a for a in req("GET", "/api/admin/adventures", A).json() if a["id"] == adv], (adv,))))
        P = tok("parity")
        req("PUT", f"/api/admin/adventures/{adv}", A, json=body)
        dog = req("GET", "/api/dogs", M).json()[0]["id"]
        r = req("PUT", f"/api/adventures/{adv}/reviews/mine", M, json={"rating": 4, "text": "  Lovely ridge  ", "tip": "Go early", "dog_id": dog})
        rid = r.json().get("id", "")
        ids = (adv, rid, dog)
        out.append(("review saved", r.status_code, norm(r.json(), ids)))
        out.append(("others can't see pending", req("GET", f"/api/adventures/{adv}/reviews", P).json(), norm(req("GET", f"/api/adventures/{adv}/reviews", M).json(), ids)))
        out.append(("pending queue", norm([d for d in req("GET", "/api/admin/reviews", A).json() if d["id"] == rid], ids)))
        r = req("POST", f"/api/admin/reviews/{rid}/decision", A, json={"status": "approved", "note": " fine "})
        out.append(("approved", r.status_code, norm(r.json(), ids), norm(req("GET", f"/api/adventures/{adv}/reviews", P).json(), ids)))
        out.append(("rating counted", [(a["rating_avg"], a["rating_count"]) for a in req("GET", "/api/adventures", P).json() if a["id"] == adv]))
        r = req("PUT", f"/api/adventures/{adv}/reviews/mine", M, json={"rating": 2, "text": "Muddy"})
        out.append(("edit goes back to pending", norm(r.json(), ids), req("GET", f"/api/adventures/{adv}/reviews", P).json(),
                    [(a["rating_avg"], a["rating_count"]) for a in req("GET", "/api/adventures", P).json() if a["id"] == adv]))
        r = req("POST", f"/api/admin/reviews/{rid}/decision", A, json={"status": "rejected", "note": "Please keep it kind"})
        out.append(("rejected", norm(r.json(), ids), norm([d for d in req("GET", "/api/admin/reviews?status=rejected", A).json() if d["id"] == rid], ids)))
        out.append(("notices", sql(f"select string_agg(text || ' ' || link, ' | ' order by created_at) from notifications where text like '%TEST\\_ parity fell%'")))
        r = req("DELETE", f"/api/adventures/{adv}/reviews/mine", M)
        out.append(("review deleted", r.status_code, req("GET", f"/api/adventures/{adv}/reviews", M).json()))
        r = req("DELETE", f"/api/adventures/{adv}/favourite", M)
        out.append(("unfavourite", r.status_code, sql(f"select count(*) from adventure_favourites where adventure_id = '{adv}'")))
        r = req("DELETE", f"/api/admin/adventures/{adv}", A)
        out.append(("delete", r.status_code, r.headers.get("content-type"), req("PUT", f"/api/admin/adventures/{adv}", A, json=body).json(),
                    [a for a in req("GET", "/api/admin/adventures", A).json() if a["id"] == adv]))
    finally:
        sql("delete from notifications where text like '%TEST\\_ parity fell%'")
        sql("delete from adventures where title like 'TEST\\_ parity fell%'")
    return out


def guide_cases(ctx):
    J, x = {"Content-Type": "application/json"}, "7f0c6a2e-0000-4c39-9b1a-1a2b3c4d5e6f"
    out = []
    for who in ("member", "parity", "admin", None):
        out += [(f"checklist {who}", "GET", "/api/guide/checklist", who, {}, None),
                (f"plan {who}", "GET", "/api/guide/emergency-plan", who, {}, None),
                (f"download {who}", "GET", "/api/guide/download", who, {}, None)]
    for d in ctx.get("mdogs", [])[:2]:
        out += [(f"card member {d[:4]}", "GET", f"/api/guide/medical-card/{d}", "member", {}, None),
                (f"card parity {d[:4]}", "GET", f"/api/guide/medical-card/{d}", "parity", {}, None),
                (f"card save not own {d[:4]}", "PUT", f"/api/guide/medical-card/{d}", "parity", J, {"microchip": "1"})]
    out += [("card unknown", "GET", f"/api/guide/medical-card/{x}", "member", {}, None),
            ("card bad id", "GET", "/api/guide/medical-card/nope", "member", {}, None),
            ("checklist not member", "PUT", "/api/guide/checklist", "parity", J, {"checked": []}),
            ("checklist too many", "PUT", "/api/guide/checklist", "member", J, {"checked": ["a"] * 201}),
            ("checklist not list", "PUT", "/api/guide/checklist", "member", J, {"checked": "dog"}),
            ("plan bad phone", "PUT", "/api/guide/emergency-plan", "member", J, {"vet_phone": "call me"}),
            ("plan long name", "PUT", "/api/guide/emergency-plan", "member", J, {"vet_name": "v" * 121}),
            ("plan anon", "PUT", "/api/guide/emergency-plan", None, J, {}),
            ("card bad vet phone", "PUT", f"/api/guide/medical-card/{x}", "member", J, {"vet_phone": "abc"})]
    return out


def guide_flows(base) -> list:
    """Writes go to the test accounts only and every touched row is put back exactly as it was: the member's packing
    list and the parity account's emergency plan are saved as JSON first; medical cards use a TEST_ dog."""
    M, P, J = tok("member"), tok("parity"), {"Content-Type": "application/json"}
    req = lambda m, path, who, **kw: httpx.request(m, base + path, timeout=60, headers={**RUN_IP, **J, **who}, **kw)  # noqa: E731
    uid, puid = req("GET", "/api/me", M).json()["user_id"], req("GET", "/api/me", P).json()["user_id"]
    keep = {t: sql(f"select coalesce(json_agg(t), '[]') from {t} t where user_id = '{u}'") for t, u in
            (("packing_checklists", uid), ("emergency_plans", puid))}
    dog = sql(f"insert into dogs (owner_id, name, breed, date_of_birth) values ('{puid}', 'TEST_ Guide Pup', 'Collie', '2022-05-01') returning id")
    out, ids = [], (dog, puid)
    ts = lambda d: {**d, "updated_at": "<set>" if d.get("updated_at") else None}  # noqa: E731
    try:
        ck = req("GET", "/api/guide/checklist", M).json()
        first = [i["id"] for i in ck["sections"][0]["groups"][0]["items"]][:2]
        r = req("PUT", "/api/guide/checklist", M, json={"checked": first + first[:1] + ["not-a-real-item"]})
        out.append(("checklist saved", r.status_code, r.json()["checked"], req("GET", "/api/guide/checklist", M).json()["checked"]))
        out.append(("checklist cleared", req("PUT", "/api/guide/checklist", M, json={"checked": []}).json()["checked"]))
        sql(f"delete from emergency_plans where user_id = '{puid}'")
        out.append(("plan empty", req("GET", "/api/guide/emergency-plan", P).json()))
        r = req("PUT", "/api/guide/emergency-plan", P, json={"vet_name": "  TEST_ Vets  ", "vet_phone": "01200 123456", "route": " Pendle "})
        out.append(("plan saved", r.status_code, ts(r.json()), ts(req("GET", "/api/guide/emergency-plan", P).json())))
        out.append(("card empty", norm(req("GET", f"/api/guide/medical-card/{dog}", P).json(), ids)))
        r = req("PUT", f"/api/guide/medical-card/{dog}", P, json={"microchip": " 981000 ", "allergies": "Chicken"})
        out.append(("card saved keeps vet", r.status_code, norm(r.json(), ids)))
        r = req("PUT", f"/api/guide/medical-card/{dog}", P, json={"microchip": "981001", "vet_name": "TEST_ New Vets", "vet_phone": ""})
        out.append(("card changes vet on plan", norm(r.json(), ids), ts(req("GET", "/api/guide/emergency-plan", P).json())))
        out.append(("card other member", req("GET", f"/api/guide/medical-card/{dog}", M).json()))
        sql(f"update dogs set is_deleted = true where id = '{dog}'")
        out.append(("card deleted dog", req("GET", f"/api/guide/medical-card/{dog}", P).json()))
    finally:
        sql(f"delete from dogs where id = '{dog}'")
        for t, u in (("packing_checklists", uid), ("emergency_plans", puid)):
            sql(f"delete from {t} where user_id = '{u}'")
            rows = keep[t].replace("'", "''")
            sql(f"insert into {t} select * from json_populate_recordset(null::{t}, '{rows}')")
    return out


def ops_cases(ctx):
    J, x = {"Content-Type": "application/json"}, "7f0c6a2e-0000-4c39-9b1a-1a2b3c4d5e6f"
    out = []
    for who in ("member", "admin", None):
        out += [(f"signup status {who}", "GET", "/api/signup-status", who, {}, None),
                (f"admin signups {who}", "GET", "/api/admin/signups", who, {}, None),
                (f"waitlist map {who}", "GET", "/api/admin/waitlist/map", who, {}, None)]
    c = {"name": "TEST_", "email": "delivered+whc-parity@resend.dev", "message": "hello there, a test"}
    # the contact form's success path emails the owner, so only refusals run here (success is covered by pytest)
    out += [("contact anon", "POST", "/api/contact", None, J, c),
            ("contact short", "POST", "/api/contact", "member", J, {**c, "message": "hi"}),
            ("contact bad email", "POST", "/api/contact", "member", J, {**c, "email": "nope"}),
            ("contact bad topic", "POST", "/api/contact", "member", J, {**c, "topic": "gossip"}),
            ("waitlist bad email", "POST", "/api/waitlist", None, J, {"name": "TEST_", "email": "x"}),
            ("waitlist no name", "POST", "/api/waitlist", None, J, {"email": "delivered+whc-parity@resend.dev"}),
            ("waitlist long postcode", "POST", "/api/waitlist", None, J, {"name": "TEST_", "email": "delivered+whc-parity@resend.dev", "postcode": "x" * 11}),
            ("set signups not admin", "PUT", "/api/admin/signups", "member", J, {"open": False}),
            ("set signups bad", "PUT", "/api/admin/signups", "admin", J, {"open": "maybe"}),
            ("remove unknown", "DELETE", f"/api/admin/waitlist/{x}", "admin", {}, None),
            ("remove bad id", "DELETE", "/api/admin/waitlist/nope", "admin", {}, None),
            ("remove not admin", "DELETE", f"/api/admin/waitlist/{x}", "member", {}, None)]
    return out


def ops_flows(base) -> list:
    """Waiting list on Resend's own test inbox (delivered+...@resend.dev, no real person); the sign-ups switch is put
    back exactly as it was; only rows this run created are deleted."""
    A, J = tok("admin"), {"Content-Type": "application/json"}
    req = lambda m, path, who, **kw: httpx.request(m, base + path, timeout=60, headers={**RUN_IP, **J, **who}, **kw)  # noqa: E731
    cfg = sql("select value::text from app_config where key = 'main'")
    t0 = sql("select now()")
    out, mail = [], "delivered+whc-parity-{}@resend.dev"
    mine = lambda: [{k: v for k, v in e.items() if k not in ("id", "created_at")} for e in req("GET", "/api/admin/signups", A).json()["waitlist"]  # noqa: E731
                    if e["email"].startswith("delivered+whc-parity")]
    try:
        for i, pc in enumerate(("BB7 2AA", "bb72ab", "BB7", "ZZ99 9ZZ", "")):
            r = req("POST", "/api/waitlist", {}, json={"name": f"  TEST_ Person {i}  ", "email": mail.format(i).upper() if i == 1 else mail.format(i), "postcode": pc, "dogs": "Pup"})
            out.append((f"join {i}", r.status_code, r.json()))
        out.append(("join again updates", req("POST", "/api/waitlist", {}, json={"name": "TEST_ Person 0b", "email": mail.format(0), "postcode": "BB7 2AA"}).json()))
        out.append(("listed", mine()))
        m = req("GET", "/api/admin/waitlist/map", A).json()
        out.append(("map", [a for a in m["areas"] if any(n.startswith("TEST_") for n in a["names"])], m["radius_km"], m["min_pack"]))
        r = req("PUT", "/api/admin/signups", A, json={"open": False})
        st = req("GET", "/api/admin/signups", A).json()
        out.append(("closed", r.json(), req("GET", "/api/signup-status", {}).json(), st["open"], bool(st["closed_since"])))
        r = req("PUT", "/api/admin/signups", A, json={"open": True})
        out.append(("reopened", r.json(), req("GET", "/api/admin/signups", A).json()["closed_since"]))
        eid = sql(f"select id from waitlist where email = '{mail.format(2)}' and not removed")
        r = req("DELETE", f"/api/admin/waitlist/{eid}", A)
        out.append(("removed", r.status_code, req("DELETE", f"/api/admin/waitlist/{eid}", A).status_code, len(mine())))
        out.append(("rejoin after removal", req("POST", "/api/waitlist", {}, json={"name": "TEST_ Back", "email": mail.format(2)}).json(),
                    sql(f"select count(*) from waitlist where email = '{mail.format(2)}'")))
    finally:
        sql("update app_config set value = '" + cfg.replace("'", "''") + "'::jsonb where key = 'main'")
        sql("delete from waitlist where email like 'delivered+whc-parity%'")
        sql(f"delete from waitlist_attempts where at >= '{t0}' and ip in ('{RUN_IP['CF-Connecting-IP']}', '127.0.0.1')")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fastapi", default="http://127.0.0.1:8001")
    ap.add_argument("--django", default="http://127.0.0.1:8002")
    ap.add_argument("--group", default="core")
    a = ap.parse_args()
    skills = httpx.get(a.fastapi + "/api/skills", headers=tok("member"), timeout=30).json()
    ctx = {"slug": skills[0]["slug"], "monthly": httpx.get(a.fastapi + "/api/config", timeout=30).json().get("monthly_skill_slug") or skills[0]["slug"]}
    from dotenv import dotenv_values
    ctx["origin"] = (dotenv_values("/app/backend/.env").get("CORS_ORIGINS") or "*").split(",")[0].strip()
    if a.group in ("packs", "packs2"):
        ctx["pack"] = __import__("subprocess").run(["sudo", "-u", "postgres", "psql", "-d", "wildhound", "-Atc",
            "select id from packs where status='approved' order by created_at desc limit 1"], capture_output=True, text=True).stdout.strip()
        ctx["uid"] = httpx.get(a.fastapi + "/api/me", headers=tok("member"), timeout=30).json()["user_id"]
        ctx["at"] = WALK_AT
    if a.group in ("pods", "commerce", "guide"):
        ctx["mdogs"] = [d["id"] for d in httpx.get(a.fastapi + "/api/dogs", headers=tok("member"), timeout=30).json()]
    if a.group == "training":
        ctx["mdogs"] = [d["id"] for d in httpx.get(a.fastapi + "/api/dogs", headers=tok("member"), timeout=30).json()]
        ctx["m2dogs"] = [d["id"] for d in httpx.get(a.fastapi + "/api/dogs", headers=tok("member2"), timeout=30).json()]
        ctx["passes"] = [tuple(x.split("|")) for x in __import__("subprocess").run(
            ["sudo", "-u", "postgres", "psql", "-d", "wildhound", "-Atc",
             "select dog_id, skill_slug from skill_passes where dog_id in ('" + "','".join(ctx["mdogs"]) + "') order by created_at"],
            capture_output=True, text=True).stdout.split()]
    if a.group == "members":
        mdogs = httpx.get(a.fastapi + "/api/dogs", headers=tok("member"), timeout=30).json()
        m2dogs = httpx.get(a.fastapi + "/api/dogs", headers=tok("member2"), timeout=30).json()
        ctx["photo_dog"] = next((d["id"] for d in mdogs if d["has_photo"]), mdogs[0]["id"])
        ctx.update(dog=mdogs[0]["id"], m2dog=m2dogs[0]["id"] if m2dogs else "7f0c6a2e-0000-4c39-9b1a-1a2b3c4d5e6f",
                   uid=httpx.get(a.fastapi + "/api/me", headers=tok("member"), timeout=30).json()["user_id"],
                   m2=httpx.get(a.fastapi + "/api/me", headers=tok("member2"), timeout=30).json()["user_id"])
    cases = {"core": core_cases, "members": members_cases, "training": training_cases, "pods": pods_cases, "packs": packs_cases, "packs2": pack_review_cases, "shop": shop_cases, "commerce": commerce_cases, "explore": explore_cases, "guide": guide_cases, "ops": ops_cases}[a.group](ctx)
    failures = 0
    for name, method, path, who, headers, body in cases:
        f, d = call(a.fastapi, method, path, who, headers, body), call(a.django, method, path, who, headers, body)
        if f == d:
            print(f"SAME  {f[0]}  {name}")
            continue
        failures += 1
        diffs = [f"status {f[0]} vs {d[0]}"] if f[0] != d[0] else []
        if f[1] != d[1]:
            diffs.append(f"body {str(f[1])[:300]} vs {str(d[1])[:300]}")
        diffs += [f"header {k}: {f[2].get(k)!r} vs {d[2].get(k)!r}" for k in sorted(set(f[2]) | set(d[2])) if f[2].get(k) != d[2].get(k)]
        print(f"DIFF  {name}: " + " | ".join(diffs))
    flows = {"core": core_flows, "members": members_flows, "training": training_flows, "pods": pods_flows, "packs": packs_flows, "packs2": packs2_flows, "shop": shop_flows, "commerce": commerce_flows, "explore": explore_flows, "guide": guide_flows, "ops": ops_flows}[a.group]
    if True:
        for (name, *fv), (_, *dv) in zip(flows(a.fastapi), flows(a.django)):
            cases.append(name)
            if fv == dv:
                print(f"SAME  {fv[0]}  flow: {name}")
            else:
                failures += 1
                print(f"DIFF  flow: {name}\n   fastapi: {str(fv)[:300]}\n   django:  {str(dv)[:300]}")
    print(f"\n{len(cases) - failures}/{len(cases)} identical")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
