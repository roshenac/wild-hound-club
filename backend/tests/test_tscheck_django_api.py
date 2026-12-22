"""Django-served API via the Vite proxy (localhost:3000/api)."""
import subprocess, uuid, httpx, pytest

import os
BASE = os.environ.get("TS_BASE", "http://localhost:3000/api")

def _session(name, email, role):
    result = subprocess.run(["python", "tests/local_session_helper.py", name, email, role], cwd="/app/backend",
                            check=True, capture_output=True, text=True)
    session, csrf = result.stdout.split()
    return {"Cookie": f"sessionid={session}; csrftoken={csrf}", "X-CSRFToken": csrf}

@pytest.fixture(scope="module")
def member():
    return _session("member", "member+local_test@example.com", "member")

@pytest.fixture(scope="module")
def admin():
    return _session("admin", "admin+local_test@example.com", "admin")

def test_unauthenticated_rejected():
    assert httpx.get(f"{BASE}/dogs", timeout=30).status_code == 401

def test_member_cannot_use_admin_api(member):
    r = httpx.get(f"{BASE}/admin/adventures", headers=member, timeout=30)
    assert r.status_code == 403

def test_dog_crud(member):
    name = f"TEST_tscheck-api-{uuid.uuid4().hex[:6]}"
    with httpx.Client(base_url=BASE, headers=member, timeout=30) as c:
        r = c.post("/dogs", json={"name": name}); assert r.status_code == 201, r.text
        did = r.json()["id"]
        try:
            r = c.put(f"/dogs/{did}", json={"name": name, "breed": "Beagle"}); assert r.status_code == 200, r.text
            assert r.json()["breed"] == "Beagle"
            assert c.post("/dogs", json={"name": "   "}).status_code in (400, 422)
        finally:
            assert c.delete(f"/dogs/{did}").status_code in (200, 204)
        assert did not in [d["id"] for d in c.get("/dogs").json()]

def test_training_log_lifecycle(member):
    with httpx.Client(base_url=BASE, headers=member, timeout=30) as c:
        did = c.post("/dogs", json={"name": f"TEST_tscheck-log-{uuid.uuid4().hex[:5]}"}).json()["id"]
        try:
            r = c.post("/training-logs", json={"dog_id": did, "date": "2026-01-02", "duration_min": 5, "outcome": "good", "location": "", "notes": "TEST_ api"})
            assert r.status_code == 201, r.text
            lid = r.json()["id"]
            assert lid in [l["id"] for l in c.get(f"/training-logs?dog_id={did}").json()]
            assert c.delete(f"/training-logs/{lid}").status_code in (200, 204)
            assert c.delete(f"/training-logs/{lid}").status_code == 404
        finally:
            c.delete(f"/dogs/{did}")

def test_public_lists_ok(member):
    for p in ["/adventures", "/pods", "/products", "/skills"]:
        r = httpx.get(BASE + p, headers=member, timeout=30)
        assert r.status_code < 500, (p, r.status_code)

def test_admin_event_create_cancel(admin):
    with httpx.Client(base_url=BASE, headers=admin, timeout=30) as c:
        r = c.post("/admin/events", json={"kind": "walk", "title": "TEST_tscheck api walk", "start_at": "2031-01-01T10:00", "location": "x", "capacity": 3})
        assert r.status_code in (200, 201), r.text
        eid = r.json()["id"]
        r = c.post(f"/admin/events/{eid}/cancel"); assert r.status_code == 200, r.text
