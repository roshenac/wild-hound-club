import uuid, datetime as dt, httpx, pytest
B = "http://localhost:8001/api"
def H(n): return {"Authorization": "Bearer " + open(f"/tmp/tok_{n}").read().strip()}
SK = "loose-lead-legends"

@pytest.fixture(scope="module")
def ctx():
    c = httpx.Client(base_url=B, timeout=60)
    s = uuid.uuid4().hex[:6]
    d = c.post("/dogs", json={"name": f"tscheck-t-{s}"}, headers=H("member")).json()
    yield dict(c=c, d=d["id"], s=s)
    c.delete(f"/dogs/{d['id']}", headers=H("member"))

def pts(c, d):
    return sum(r["points"] for r in c.get(f"/dogs/{d}/points-history", headers=H("member")).json())

def test_progression_and_mastery(ctx):
    c, d = ctx["c"], ctx["d"]
    def prog(): return c.get(f"/dogs/{d}/skills/{SK}/progress", headers=H("member")).json()
    p = prog()
    assert p["stages"][0]["accessible"] and not p["stages"][1]["accessible"]
    # level 2 locked
    assert c.put(f"/dogs/{d}/skills/{SK}/stages/2/checks", json={"checked": [0]}, headers=H("member")).status_code == 403
    # complete needs checklist
    assert c.post(f"/dogs/{d}/skills/{SK}/stages/1/complete", headers=H("member")).status_code == 400
    for n in (1, 2, 3, 4):
        st = prog()["stages"][n - 1]
        r = c.put(f"/dogs/{d}/skills/{SK}/stages/{n}/checks", json={"checked": list(range(len(st["checklist"])))}, headers=H("member"))
        assert r.status_code == 200, r.text
        r = c.post(f"/dogs/{d}/skills/{SK}/stages/{n}/complete", headers=H("member"))
        assert r.status_code == 200, r.text
        if n < 4:
            before = pts(c, d)
            assert c.post(f"/dogs/{d}/skills/{SK}/stages/{n}/complete", headers=H("member")).status_code == 409
            assert pts(c, d) == before
    assert prog()["stages"][3]["status"] == "pending_approval"
    assert c.get("/admin/approvals", headers=H("member")).status_code == 403
    assert c.get("/admin/approvals").status_code == 401
    ap = [a for a in c.get("/admin/approvals", headers=H("admin")).json() if a["dog_id"] == d]
    assert len(ap) == 1
    aid = ap[0]["id"]
    assert c.post(f"/admin/approvals/{aid}", json={"approve": False, "feedback": "tscheck more work"}, headers=H("admin")).status_code == 204
    st = prog()["stages"][3]
    assert st["status"] == "in_progress" and "tscheck" in st["feedback"]
    assert c.post(f"/dogs/{d}/skills/{SK}/stages/4/complete", headers=H("member")).status_code == 200
    aid = [a for a in c.get("/admin/approvals", headers=H("admin")).json() if a["dog_id"] == d][0]["id"]
    before = pts(c, d)
    assert c.post(f"/admin/approvals/{aid}", json={"approve": True}, headers=H("admin")).status_code == 204
    assert pts(c, d) == before + 20
    assert prog()["passed"] is True

def test_unlock_once(ctx):
    c, d = ctx["c"], ctx["d"]
    assert c.post(f"/admin/dogs/{d}/unlocks", json={"skill_slug": "downstay-masters"}, headers=H("member")).status_code == 403
    b = pts(c, d)
    assert c.post(f"/admin/dogs/{d}/unlocks", json={"skill_slug": "downstay-masters"}, headers=H("admin")).status_code == 201
    assert pts(c, d) == b + 10
    assert c.post(f"/admin/dogs/{d}/unlocks", json={"skill_slug": "downstay-masters"}, headers=H("admin")).status_code == 409
    p = c.get(f"/dogs/{d}/skills/downstay-masters/progress", headers=H("member")).json()
    assert p["unlocked"]

def test_logs_crud_and_isolation(ctx):
    c, d = ctx["c"], ctx["d"]
    body = {"dog_id": d, "skill_slug": SK, "stage": 2, "date": dt.date.today().isoformat(), "duration_min": 15, "outcome": "good", "location": "tscheck park", "notes": "n"}
    r = c.post("/training-logs", json=body, headers=H("member"))
    if r.status_code == 422:
        pytest.fail(r.text)
    assert r.status_code == 201, r.text
    lid = r.json()["id"]
    r = c.put(f"/training-logs/{lid}", json={**body, "notes": "edited"}, headers=H("member"))
    assert r.status_code == 200 and r.json()["notes"] == "edited"
    got = c.get("/training-logs", params={"dog_id": d, "skill_slug": SK}, headers=H("member")).json()
    assert [x["id"] for x in got] == [lid] and got[0]["notes"] == "edited"
    # media
    png = bytes.fromhex("89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4890000000d49444154789c6360000002000001e221bc330000000049454e44ae426082")
    r = c.post(f"/training-logs/{lid}/media", files={"file": ("a.png", png, "image/png")}, headers=H("member"))
    assert r.status_code == 200, r.text
    fid = r.json()["media"][0]["id"]
    g = c.get(f"/training-logs/{lid}/media/{fid}", headers=H("member"))
    assert g.status_code == 200 and g.content == png and g.headers["content-type"] == "image/png"
    # isolation
    assert c.get(f"/training-logs/{lid}/media/{fid}", headers=H("member2")).status_code == 404
    assert c.put(f"/training-logs/{lid}", json=body, headers=H("member2")).status_code == 404
    assert lid not in [x["id"] for x in c.get("/training-logs", headers=H("member2")).json()]
    assert c.get("/training-logs").status_code == 401
    assert c.put(f"/dogs/{d}/skills/{SK}/stages/1/checks", json={"checked": []}, headers=H("member2")).status_code == 404
    # bulk delete
    assert c.post("/training-logs/bulk-delete", json={"ids": [lid]}, headers=H("member2")).status_code == 204
    assert c.get("/training-logs", params={"dog_id": d}, headers=H("member")).json() != []
    assert c.post("/training-logs/bulk-delete", json={"ids": [lid]}, headers=H("member")).status_code == 204
    assert c.get("/training-logs", params={"dog_id": d}, headers=H("member")).json() == []

def test_rewards_access(ctx):
    c, d = ctx["c"], ctx["d"]
    assert c.get(f"/dogs/{d}/rewards", headers=H("member2")).status_code == 404
    assert c.post(f"/dogs/{d}/rewards/trail-dog-starter/claim", json={}, headers=H("member2")).status_code == 404
    assert c.post(f"/dogs/{d}/rewards/trail-dog-starter/claim", json={}).status_code == 401
    assert c.get(f"/dogs/{d}/points-history", headers=H("member2")).status_code == 404
    # fresh dog may or may not reach 75; claim not eligible -> 403 else digital 200 then 409
    r = c.post(f"/dogs/{d}/rewards/trail-dog-starter/claim", json={}, headers=H("member"))
    assert r.status_code in (403, 200)
    if r.status_code == 200:
        assert r.json()["claim_status"] == "fulfilled"
        assert c.post(f"/dogs/{d}/rewards/trail-dog-starter/claim", json={}, headers=H("member")).status_code == 409
    assert c.get("/admin/reward-claims", headers=H("member")).status_code == 403
    assert c.patch("/admin/reward-claims/x", json={"status": "dispatched"}, headers=H("member")).status_code == 403
    assert c.put("/admin/milestones/trail-dog-starter", json={"title": "x", "reward": "x", "threshold": 1}, headers=H("member")).status_code == 403
    assert c.put("/admin/skills/loose-lead-legends", json={"name": "x", "description": "", "stages": []}, headers=H("member")).status_code == 403
