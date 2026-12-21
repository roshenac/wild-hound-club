import httpx, pytest, os
API_URL = "http://localhost:8001/api"

def hdr():
    return {"Authorization": "Bearer " + open("/tmp/tok_member").read().strip()}

@pytest.fixture
def dog():
    with httpx.Client(base_url=API_URL, timeout=30, headers=hdr()) as c:
        r = c.post("/dogs", json={"name": "TEST_tscheck-health", "breed": "Collie"})
        assert r.status_code == 201, r.text
        d = r.json()
        yield c, d
        c.delete(f"/dogs/{d['id']}")

def test_card_vet_sync_and_validation(dog):
    c, d = dog
    assert c.get("/guide/emergency-plan").status_code == 200
    orig = c.get("/guide/emergency-plan").json()
    r = c.put(f"/guide/medical-card/{d['id']}", json={"microchip": "TEST123", "allergies": "TEST_pollen", "vet_name": "TEST_Vet", "vet_phone": "01234 567890"})
    assert r.status_code == 200, r.text
    assert r.json()["microchip"] == "TEST123"
    plan = c.get("/guide/emergency-plan").json()
    assert plan["vet_name"] == "TEST_Vet" and plan["vet_phone"] == "01234 567890"
    plan2 = {k: v for k, v in plan.items() if k != "updated_at"}; plan2["vet_phone"] = "09999 111222"
    assert c.put("/guide/emergency-plan", json=plan2).status_code == 200
    assert c.get(f"/guide/medical-card/{d['id']}").json()["vet_phone"] == "09999 111222"
    bad = c.put(f"/guide/medical-card/{d['id']}", json={"vet_phone": "abc"})
    assert bad.status_code == 422
    assert c.get(f"/guide/medical-card/{d['id']}").json()["microchip"] == "TEST123"
    orig = {k: v for k, v in orig.items() if k != "updated_at"}
    assert c.put("/guide/emergency-plan", json=orig).status_code == 200
