import uuid, datetime as dt, httpx, pytest
B = "http://localhost:8001/api"
def H(n): return {"Authorization": "Bearer " + open(f"/tmp/tok_{n}").read().strip()}
def uid(n):
    return httpx.get(B + "/me", headers=H(n), timeout=60).json()["user_id"]

@pytest.fixture(scope="module")
def ctx():
    c = httpx.Client(base_url=B, timeout=60)
    s = uuid.uuid4().hex[:6]
    d1 = c.post("/dogs", json={"name": f"tscheck-a-{s}"}, headers=H("member")).json()
    d2 = c.post("/dogs", json={"name": f"tscheck-b-{s}"}, headers=H("member2")).json()
    body = {"name": f"tscheck-pod-{s}", "objective": "tscheck objective here", "category": c.get("/pods/categories", headers=H("member")).json()[0],
            "start_date": dt.date.today().isoformat(), "duration_weeks": 1, "capacity": 3, "weekly_target_sessions": 2}
    r = c.post("/admin/pods", json=body, headers=H("admin"))
    assert r.status_code == 201, r.text
    pid = r.json()["id"]
    yield dict(c=c, pid=pid, d1=d1["id"], d2=d2["id"], body=body, s=s)
    c.post(f"/admin/pods/{pid}/cancel", headers=H("admin"))
    for n, d in (("member", d1), ("member2", d2)):
        c.delete(f"/dogs/{d['id']}", headers=H(n))

def test_access_control(ctx):
    c, pid = ctx["c"], ctx["pid"]
    assert c.get("/admin/pods").status_code == 401
    assert c.get("/admin/pods", headers=H("member")).status_code == 403
    for p in ("", "/messages", "/sessions"):
        assert c.get(f"/pods/{pid}{p}", headers=H("member")).status_code == 404
    assert c.get(f"/pods/{pid}", headers=H("admin")).status_code == 200

def test_admin_edit_join_flow(ctx):
    c, pid = ctx["c"], ctx["pid"]
    r = c.put(f"/admin/pods/{pid}", json={**ctx["body"], "name": ctx["body"]["name"] + "-ed", "capacity": 4}, headers=H("admin"))
    assert r.status_code == 200 and r.json()["capacity"] == 4
    assert c.post("/admin/pods", json={**ctx["body"], "capacity": 9}, headers=H("admin")).status_code == 422
    r = c.post(f"/pods/{pid}/join", json={"dog_id": ctx["d1"]}, headers=H("member"))
    assert r.status_code == 200 and r.json()["is_member"]
    assert c.post(f"/pods/{pid}/join", json={"dog_id": ctx["d1"]}, headers=H("member")).status_code == 409
    # dog in two unfinished pods rejected
    b2 = {**ctx["body"], "name": ctx["body"]["name"] + "-2"}
    p2 = c.post("/admin/pods", json=b2, headers=H("admin")).json()["id"]
    assert c.post(f"/pods/{p2}/join", json={"dog_id": ctx["d1"]}, headers=H("member")).status_code == 409
    c.post(f"/admin/pods/{p2}/cancel", headers=H("admin"))
    # admin adds member2, then removes, then re-adds
    m2 = uid("member2")
    assert c.post(f"/admin/pods/{pid}/members", json={"user_id": m2, "dog_id": ctx["d2"]}, headers=H("admin")).status_code == 201
    assert c.delete(f"/admin/pods/{pid}/members/{m2}", headers=H("admin")).status_code == 204
    assert c.get(f"/pods/{pid}", headers=H("member2")).status_code == 404
    assert c.post(f"/pods/{pid}/join", json={"dog_id": ctx["d2"]}, headers=H("member2")).status_code == 200

def test_checkin_sessions_messages_privacy_completion(ctx):
    c, pid = ctx["c"], ctx["pid"]
    ci = {"sessions_done": 2, "confidence": 4, "note": "ok"}
    assert c.post(f"/pods/{pid}/checkins", json=ci, headers=H("member")).status_code == 201
    assert c.post(f"/pods/{pid}/checkins", json=ci, headers=H("member")).status_code == 409
    r = c.post(f"/pods/{pid}/sessions", json={"date": dt.date.today().isoformat(), "duration_min": 10, "outcome": "good"}, headers=H("member"))
    assert r.status_code == 201, r.text
    assert any(l["pod_id"] == pid for l in c.get("/training-logs", headers=H("member")).json())
    assert len(c.get(f"/pods/{pid}/sessions", headers=H("member2")).json()) == 1
    # privacy
    assert c.patch(f"/pods/{pid}/me", json={"share_progress": False}, headers=H("member")).status_code == 204
    mv = [m for m in c.get(f"/pods/{pid}", headers=H("member2")).json()["members"] if not m["is_me"]][0]
    assert mv["progress_visible"] is False and mv["checkins_done"] is None
    assert c.get(f"/pods/{pid}/sessions", headers=H("member2")).json() == []
    # messages + media
    m = c.post(f"/pods/{pid}/messages", json={"text": "hello tscheck"}, headers=H("member")).json()
    png = bytes.fromhex("89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4890000000d49444154789c6360000002000001e221bc330000000049454e44ae426082")
    r = c.post(f"/pods/{pid}/messages/media", files={"file": ("a.png", png, "image/png")}, data={"text": "pic"}, headers=H("member2"))
    assert r.status_code == 201, r.text
    assert c.post(f"/pods/{pid}/messages/media", files={"file": ("a.exe", b"x", "application/x")}, headers=H("member2")).status_code == 415
    mid = r.json()["media_id"]
    g = c.get(f"/pods/{pid}/media/{mid}", headers=H("member"))
    assert g.status_code == 200 and g.content == png
    # report + moderation
    assert c.post(f"/pods/{pid}/messages/{m['id']}/report", json={"reason": "spammy"}, headers=H("member2")).status_code == 201
    reps = c.get("/admin/reports", headers=H("admin")).json()
    rep = [x for x in reps if x["target_id"] == m["id"]][0]
    assert c.post(f"/admin/reports/{rep['id']}/resolve", json={"action": "remove_message"}, headers=H("admin")).status_code == 204
    assert m["id"] not in [x["id"] for x in c.get(f"/pods/{pid}/messages", headers=H("member2")).json()]
    # completion (1 week pod)
    assert c.post(f"/pods/{pid}/checkins", json=ci, headers=H("member2")).status_code == 201
    d = c.get(f"/pods/{pid}", headers=H("member2")).json()
    assert d["my_completed"] is True
    ach = c.get(f"/dogs/{ctx['d2']}/achievements", headers=H("member2")).json()
    assert any(a["badge"] == "wild-hound-graduate" for a in ach)
    assert any("Challenge complete" in n["text"] for n in c.get("/notifications", headers=H("member2")).json())
