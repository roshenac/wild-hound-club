import uuid, datetime as dt, httpx
B = "http://localhost:8001/api"
def H(n): return {"Authorization": "Bearer " + open(f"/tmp/tok_{n}").read().strip()}

def test_delete_log_and_favourites():
    c = httpx.Client(base_url=B, timeout=60); s = uuid.uuid4().hex[:6]
    dog = c.post("/dogs", json={"name": f"TEST_tscheck-dl-{s}"}, headers=H("member")).json()
    try:
        r = c.post("/training-logs", json={"dog_id": dog["id"], "date": dt.date.today().isoformat(), "duration_min": 5, "outcome": "good", "notes": f"tscheck-{s}"}, headers=H("member"))
        assert r.status_code == 201, r.text
        lid = r.json()["id"]
        assert c.delete(f"/training-logs/{lid}").status_code == 401
        assert c.delete(f"/training-logs/{lid}", headers=H("member2")).status_code == 404
        assert c.delete(f"/training-logs/{lid}", headers=H("member")).status_code == 204
        assert lid not in [l["id"] for l in c.get("/training-logs", headers=H("member")).json()]
        assert c.delete(f"/training-logs/{lid}", headers=H("member")).status_code == 404
        # favourites
        sk = c.get(f"/dogs/{dog['id']}/skills", headers=H("member")).json()
        slug = sk[-1]["slug"]
        assert c.put(f"/skills/{slug}/favourite", json={"favourite": True}, headers=H("member")).status_code == 204
        sk = c.get(f"/dogs/{dog['id']}/skills", headers=H("member")).json()
        assert next(x for x in sk if x["slug"] == slug)["is_favourite"] is True
        assert c.put(f"/skills/{slug}/favourite", json={"favourite": False}, headers=H("member")).status_code == 204
        sk = c.get(f"/dogs/{dog['id']}/skills", headers=H("member")).json()
        assert next(x for x in sk if x["slug"] == slug)["is_favourite"] is False
        assert c.put("/skills/nope-nope/favourite", json={"favourite": True}, headers=H("member")).status_code == 404
    finally:
        c.delete(f"/dogs/{dog['id']}", headers=H("member"))
