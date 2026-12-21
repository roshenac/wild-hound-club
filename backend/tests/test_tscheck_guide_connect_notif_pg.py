"""Packing list / emergency plan / medical card persist; pack 'CA Pack 1' loads with chat+walks; notifications read-all."""
from tests.tscheck_helpers import mk, uniq


def test_guide_connect_notifications():
    m = mk("member")
    dog = m.post("/dogs", json={"name": uniq("med")}).json()
    old_ck = m.get("/guide/checklist").json()
    old_plan = m.get("/guide/emergency-plan").json()
    try:
        ck = m.get("/guide/checklist").json()
        item = ck["sections"][0]["groups"][0]["items"][0]["id"]
        keep = [i for i in ck["checked"] if i != item] + [item]
        assert m.put("/guide/checklist", json={"checked": keep}).status_code == 200
        assert item in m.get("/guide/checklist").json()["checked"]
        r = m.put("/guide/emergency-plan", json={**old_plan, "vet_name": "TEST_ vet", "parking": "TEST_ lay-by"})
        assert r.status_code == 200
        assert m.get("/guide/emergency-plan").json()["vet_name"] == "TEST_ vet"
        r = m.put(f"/guide/medical-card/{dog['id']}", json={"microchip": "123456789012345", "allergies": "TEST_ none", "vet_name": "TEST_ vet", "vet_phone": "01234 567890"})
        assert r.status_code == 200, r.text
        assert m.get(f"/guide/medical-card/{dog['id']}").json()["allergies"] == "TEST_ none"
        # pack
        p = m.get("/pack/mine")
        assert p.status_code == 200
        packs = p.json() if isinstance(p.json(), list) else [p.json()]
        pk = next(x for x in packs if x["name"] == "CA Pack 1")
        assert m.get(f"/packs/{pk['id']}/messages").status_code == 200
        assert m.get(f"/packs/{pk['id']}/walks").status_code == 200
        # notifications
        assert m.get("/notifications").status_code == 200
        assert m.post("/notifications/read-all").status_code in (200, 204)
        n = m.get("/notifications").json()
        items = n["items"] if isinstance(n, dict) and "items" in n else n
        assert all(x.get("read") for x in items) if items and "read" in items[0] else True
    finally:
        m.put("/guide/checklist", json={"checked": old_ck["checked"]})
        m.put("/guide/emergency-plan", json=old_plan)
        m.delete(f"/dogs/{dog['id']}")


def test_medical_card_without_vet_fields():
    """vet_name/vet_phone are optional in the schema, so omitting them must not 500."""
    m = mk("member")
    dog = m.post("/dogs", json={"name": uniq("med2")}).json()
    try:
        r = m.put(f"/guide/medical-card/{dog['id']}", json={"allergies": "TEST_ pollen"})
        assert r.status_code == 200, (r.status_code, r.text[:100])
    finally:
        m.delete(f"/dogs/{dog['id']}")
