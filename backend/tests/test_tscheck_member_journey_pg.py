"""Member journey on Postgres: dashboard/skills load, dog create/edit, session logged on a skill, account export."""
from tests.tscheck_helpers import mk, uniq


def test_member_journey():
    m = mk("member")
    try:
        assert m.get("/me").status_code == 200
        sk = m.get("/skills")
        assert sk.status_code == 200 and len(sk.json()) >= 14
        slug = sk.json()[0]["slug"]
        d = m.post("/dogs", json={"name": uniq("dog")})
        assert d.status_code == 201, d.text
        dog = d.json()
        r = m.put(f"/dogs/{dog['id']}", json={"name": dog["name"], "breed": "Collie"})
        assert r.status_code == 200 and r.json()["breed"] == "Collie"
        assert any(x["id"] == dog["id"] for x in m.get("/dogs").json())
        body = {"dog_id": dog["id"], "skill_slug": slug, "duration_min": 10, "outcome": "good", "notes": "tscheck", "date": "2026-01-02"}
        r = m.post("/training-logs", json=body)
        assert r.status_code in (200, 201), r.text
        lid = r.json()["id"]
        assert any(x["id"] == lid for x in m.get("/training-logs").json())
        m.delete(f"/training-logs/{lid}")
        ex = m.get("/me/export")
        assert ex.status_code == 200
        for k in ("dogs", "shop_orders", "payments", "notifications", "emergency_plan"):
            assert k in ex.json(), k
    finally:
        if "dog" in locals():
            m.delete(f"/dogs/{dog['id']}")
