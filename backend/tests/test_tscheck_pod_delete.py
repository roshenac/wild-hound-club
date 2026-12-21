import uuid, datetime as dt, httpx, os
from pymongo import MongoClient
B = "http://localhost:8001/api"
def H(n): return {"Authorization": "Bearer " + open(f"/tmp/tok_{n}").read().strip()}
def _env(k):
    if os.environ.get(k): return os.environ[k]
    for l in open("/app/backend/.env"):
        if l.startswith(k + "="): return l.split("=", 1)[1].strip().strip('"')
db = MongoClient(_env("MONGO_URL"))[_env("DB_NAME")]

def mk(c, start, s):
    body = {"name": f"TEST_tscheck-del-{s}", "objective": "tscheck delete objective", "category": c.get("/pods/categories", headers=H("member")).json()[0],
            "start_date": start.isoformat(), "duration_weeks": 1, "capacity": 3, "weekly_target_sessions": 1}
    r = c.post("/admin/pods", json=body, headers=H("admin")); assert r.status_code == 201, r.text
    return r.json()["id"]

def test_pod_delete_rules():
    c = httpx.Client(base_url=B, timeout=60); s = uuid.uuid4().hex[:6]
    today = dt.date.today()
    running = mk(c, today, s)
    upcoming = mk(c, today + dt.timedelta(days=10), s)
    grad = mk(c, today + dt.timedelta(days=3), s)
    dog = c.post("/dogs", json={"name": f"TEST_tscheck-del-{s}"}, headers=H("member")).json()
    uid = c.get("/me", headers=H("member")).json()["user_id"]
    try:
        # auth
        assert c.delete(f"/admin/pods/{running}", headers=H("member")).status_code == 403
        assert c.delete(f"/admin/pods/{running}").status_code == 401
        # running -> 409
        r = c.delete(f"/admin/pods/{running}", headers=H("admin")); assert r.status_code == 409 and "cancel it first" in r.text, r.text
        # cancelled running -> 204, vanishes
        assert c.post(f"/admin/pods/{running}/cancel", headers=H("admin")).status_code == 204
        assert c.delete(f"/admin/pods/{running}", headers=H("admin")).status_code == 204
        assert running not in [p["id"] for p in c.get("/admin/pods", headers=H("admin")).json()]
        assert c.get(f"/pods/{running}", headers=H("admin")).status_code == 404
        # upcoming -> 204
        assert upcoming in [p["id"] for p in c.get("/admin/pods", headers=H("admin")).json()]
        assert c.delete(f"/admin/pods/{upcoming}", headers=H("admin")).status_code == 204
        assert upcoming not in [p["id"] for p in c.get("/admin/pods", headers=H("admin")).json()]
        assert upcoming not in [p["id"] for p in c.get("/pods", headers=H("member")).json()]
        assert c.delete(f"/admin/pods/{upcoming}", headers=H("admin")).status_code == 404
        # completed w/ graduate keeps certificate
        assert c.post(f"/pods/{grad}/join", json={"dog_id": dog["id"]}, headers=H("member")).status_code == 200
        db.pods.update_one({"id": grad}, {"$set": {"start_date": (today - dt.timedelta(days=20)).isoformat()}})
        db.pod_members.update_one({"pod_id": grad, "user_id": uid}, {"$set": {"completed_at": dt.datetime.now(dt.timezone.utc)}})
        assert c.get(f"/pods/{grad}/certificate", headers=H("member")).status_code == 200
        assert c.delete(f"/admin/pods/{grad}", headers=H("admin")).status_code == 204
        assert grad not in [p["id"] for p in c.get("/admin/pods", headers=H("admin")).json()]
        assert grad not in [p["id"] for p in c.get("/pods", headers=H("member")).json()]
        r = c.get(f"/pods/{grad}/certificate", headers=H("member"))
        assert r.status_code == 200 and r.content[:4] == b"%PDF", r.status_code
    finally:
        for p in (running, upcoming, grad):
            db.pods.delete_one({"id": p}); db.pod_members.delete_many({"pod_id": p})
        c.delete(f"/dogs/{dog['id']}", headers=H("member"))
