"""Explore on Postgres: ~30 adventures, favourites persist, review pending -> admin approves -> visible."""
from tests.tscheck_helpers import mk, uniq


def test_explore_favourites_reviews():
    a, m = mk("admin"), mk("member")
    adv_id = None
    try:
        advs = m.get("/adventures").json()
        assert len(advs) >= 28
        # use own TEST_ adventure so we never touch seeded rows
        r = a.post("/admin/adventures", json={"title": uniq("adv").replace("tscheck", "TEST_tscheck"), "area": "Nowhere",
                                              "difficulty": "easy", "lat": 54.5, "lng": -3.0})
        assert r.status_code in (200, 201), r.text
        adv_id = r.json()["id"]
        assert m.put(f"/adventures/{adv_id}/favourite").status_code in (200, 204)
        mine = next(x for x in m.get("/adventures").json() if x["id"] == adv_id)
        assert mine.get("favourite") is True or mine.get("is_favourite") is True or "fav" in str(mine).lower()
        rv = m.put(f"/adventures/{adv_id}/reviews/mine", json={"rating": 4, "text": "TEST_ review", "tip": "bring water"})
        assert rv.status_code in (200, 201), rv.text
        pend = [x for x in a.get("/admin/reviews").json() if x.get("adventure_id") == adv_id or adv_id in str(x)]
        assert pend, "review not in admin queue"
        rid = pend[0]["id"]
        assert m.post(f"/admin/reviews/{rid}/decision", json={"status": "approved"}).status_code == 403
        d = a.post(f"/admin/reviews/{rid}/decision", json={"status": "approved"})
        assert d.status_code in (200, 204), d.text
        pub = m.get(f"/adventures/{adv_id}/reviews").json()
        assert "TEST_ review" in str(pub)
        assert m.delete(f"/adventures/{adv_id}/favourite").status_code in (200, 204)
        bad = m.put(f"/adventures/{adv_id}/reviews/mine", json={"rating": 9})
        assert bad.status_code == 422
    finally:
        if adv_id:
            m.delete(f"/adventures/{adv_id}/reviews/mine")
            a.delete(f"/admin/adventures/{adv_id}")
