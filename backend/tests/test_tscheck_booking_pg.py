"""Hill-walk booking on Postgres: admin creates walk, active member books free, listed in bookings, cancel works."""
from tests.tscheck_helpers import mk, uniq, future


def test_walk_booking_cycle():
    a, m = mk("admin"), mk("member")
    ev = dog = None
    try:
        r = a.post("/admin/events", json={"kind": "walk", "title": uniq("walk").replace("tscheck", "TEST_tscheck"),
                                          "start_at": future(20), "capacity": 5, "location": "Test fell"})
        assert r.status_code in (200, 201), r.text
        ev = r.json()
        dog = m.post("/dogs", json={"name": uniq("bk")}).json()
        assert any(e["id"] == ev["id"] for e in m.get("/events").json())
        b = m.post(f"/events/{ev['id']}/book", json={"dog_id": dog["id"], "origin_url": "http://localhost:3000", "terms_version": "2026-12-21"})
        assert b.status_code == 200 and b.json()["status"] == "confirmed", b.text
        bid = b.json()["booking_id"]
        dup = m.post(f"/events/{ev['id']}/book", json={"dog_id": dog["id"], "origin_url": "http://localhost:3000", "terms_version": "2026-12-21"})
        assert dup.status_code == 409
        lst = m.get("/bookings")
        assert lst.status_code == 200 and bid in str(lst.json())
        c = m.post(f"/bookings/walk/{bid}/cancel")
        assert c.status_code in (200, 204), c.text
        # unauthenticated / non-admin cannot create events
        assert m.post("/admin/events", json={"kind": "walk", "title": "x", "start_at": future(5)}).status_code == 403
    finally:
        if ev:
            a.post(f"/admin/events/{ev['id']}/cancel")
        if dog:
            m.delete(f"/dogs/{dog['id']}")
