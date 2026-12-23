"""Stage 6: Explore (apps/explore). Adventures, favourites and walk reviews in pytest's own database."""
import pytest

from apps.accounts.tests.test_stage2 import new_dog, signin
from apps.core.tests.test_stage1 import H, fakes  # noqa: F401
from apps.data.models import Achievement, AdventureReview, Notification

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("fakes")]
J = "application/json"


def adventure(client, title="Fell", **kw):
    r = client.post("/api/admin/adventures", {"title": title, **kw}, content_type=J, **H("user_admin"))
    assert r.status_code == 201, r.content
    return r.json()["id"]


def test_three_approved_reviews_earn_trail_critic_once_and_hidden_adventures_refuse_reviews(client):
    signin(client, "user_member"), signin(client, "user_admin")
    dog = new_dog(client, "user_member")
    advs = [adventure(client, f"Fell {i}") for i in range(4)]
    for a in advs[:3]:
        assert client.put(f"/api/adventures/{a}/reviews/mine", {"rating": 5}, content_type=J, **H("user_member")).status_code == 200
    ids = list(AdventureReview.objects.values_list("id", flat=True))
    for i, rid in enumerate(ids):
        r = client.post(f"/api/admin/reviews/{rid}/decision", {"status": "approved"}, content_type=J, **H("user_admin"))
        assert r.status_code == 200
        assert Achievement.objects.filter(dog_id=dog["id"], badge="trail-critic").count() == (1 if i == 2 else 0)
    # approving again (or a fourth) never awards it twice
    client.post(f"/api/admin/reviews/{ids[0]}/decision", {"status": "approved"}, content_type=J, **H("user_admin"))
    assert Achievement.objects.filter(dog_id=dog["id"], badge="trail-critic").count() == 1
    assert Notification.objects.filter(user_id="user_member", text__contains="Trail Critic").count() == 1
    # a hidden adventure takes no new reviews or favourites
    client.put(f"/api/admin/adventures/{advs[3]}", {"title": "Fell 3", "active": False}, content_type=J, **H("user_admin"))
    assert client.put(f"/api/adventures/{advs[3]}/reviews/mine", {"rating": 3}, content_type=J, **H("user_member")).status_code == 404
    assert client.put(f"/api/adventures/{advs[3]}/favourite", **H("user_member")).status_code == 404


def test_review_dog_must_be_the_members_own_and_one_review_per_member(client):
    signin(client, "user_member"), signin(client, "user_member2"), signin(client, "user_admin")
    other = new_dog(client, "user_member2")
    a = adventure(client)
    r = client.put(f"/api/adventures/{a}/reviews/mine", {"rating": 4, "dog_id": other["id"]}, content_type=J, **H("user_member"))
    assert (r.status_code, r.json()) == (404, {"detail": "Dog not found"})
    for rating in (4, 2):
        client.put(f"/api/adventures/{a}/reviews/mine", {"rating": rating}, content_type=J, **H("user_member"))
    assert list(AdventureReview.objects.values_list("rating", "status")) == [(2, "pending")]


def test_waitlist_one_live_entry_per_email_and_ten_tries_an_hour(client):
    from apps.data.models import WaitlistEntry
    ip = {"HTTP_CF_CONNECTING_IP": "198.18.0.9"}
    assert client.post("/api/waitlist", {"name": "Ann", "email": "Ann@Example.org"}, content_type=J, **ip).json() == {"ok": True, "already": False}
    assert client.post("/api/waitlist", {"name": "Ann B", "email": "ann@example.org"}, content_type=J, **ip).json() == {"ok": True, "already": True}
    assert list(WaitlistEntry.objects.values_list("email", "name")) == [("ann@example.org", "Ann B")]
    assert WaitlistEntry.objects.get().welcome_sent_at is None
    for _ in range(8):
        client.post("/api/waitlist", {"name": "Ann", "email": "ann@example.org"}, content_type=J, **ip)
    r = client.post("/api/waitlist", {"name": "Ann", "email": "ann@example.org"}, content_type=J, **ip)
    assert (r.status_code, r.json()) == (429, {"detail": "Too many requests — please try again later"})
    # a spoofed X-Forwarded-For does not reset the limit
    r = client.post("/api/waitlist", {"name": "Ann", "email": "ann@example.org"}, content_type=J, HTTP_X_FORWARDED_FOR="1.2.3.4", **ip)
    assert r.status_code == 429


def test_catalogue_photo_key_is_read_only_and_survives_renaming(client):
    from apps.data.models import Adventure

    key = "walk:mam-tor-great-ridge"
    walk = Adventure.objects.create(title="Mam Tor", seed_key=key)
    response = client.put(f"/api/admin/adventures/{walk.pk}", {"title": "Great Ridge", "seed_key": "walk:other"},
                          content_type=J, **H("user_admin"))
    assert response.status_code == 200
    for url, user in [("/api/adventures", "user_member"), ("/api/admin/adventures", "user_admin")]:
        rows = client.get(url, **H(user)).json()
        assert next(a for a in rows if a["title"] == "Great Ridge")["seed_key"] == key
