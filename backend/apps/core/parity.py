"""Side-by-side parity check: the same requests against the FastAPI app and the Django app, compared.

Usage (both servers running, fresh Clerk test tokens in /tmp/tok_member and /tmp/tok_admin):
    python apps/core/parity.py --fastapi http://127.0.0.1:8001 --django http://127.0.0.1:8002 --group core
Exit code 1 on any difference. Each feature group adds its cases to CASES.
"""
import argparse
import hashlib
import json
import sys

import httpx

HEADERS = ("content-type", "cache-control", "vary", "x-content-type-options", "x-frame-options", "referrer-policy",
           "strict-transport-security", "permissions-policy", "content-disposition", "retry-after",
           "access-control-allow-origin", "access-control-allow-credentials", "access-control-allow-methods")


def tok(who):
    return {"Authorization": "Bearer " + open(f"/tmp/tok_{who}").read().strip()} if who else {}


def core_cases(ctx):
    slug = ctx["slug"]
    cur = ctx["monthly"]
    J = {"Content-Type": "application/json"}
    return [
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


def call(base, method, path, who, headers, body):
    h = {**(tok(who) if who not in (None, "bad") else {}), **headers}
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
        "sha256:" + hashlib.sha256(r.content).hexdigest() if r.content else "")
    return r.status_code, payload, {k: r.headers.get(k) for k in HEADERS if r.headers.get(k) is not None}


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
    cases = {"core": core_cases}[a.group](ctx)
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
    if a.group == "core":
        for (name, *fv), (_, *dv) in zip(core_flows(a.fastapi), core_flows(a.django)):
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
