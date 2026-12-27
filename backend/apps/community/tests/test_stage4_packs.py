"""Stage 4: Find Your Pack matching, admin pack review, pack walks and weather (apps/community/pack_admin.py,
pack_walks.py, weather.py).

The matching and weather-outage checks also run FastAPI's own code (routers/community.py, routers/weather.py) on the
same throwaway test database and require identical results, so the port is proven rule-for-rule, not just "works".
Everything here lives in pytest's test database: no preview data is read or changed."""
import datetime as dt
import json
import os
import subprocess

import httpx
import pytest
from django.db import connection

from apps.accounts.tests.test_stage2 import new_dog, signin
from apps.community import pack_admin, packs, weather
from apps.community.pack_admin import month_key, run_matching
from apps.core.tests.test_stage1 import H, fakes  # noqa: F401
from apps.data.models import (Achievement, Adventure, AppConfig, Dog, GeoCache, Notification, Pack, PackMember,
                              PackProfile, User, WeatherCache)

pytestmark = [pytest.mark.usefixtures("fakes")]
J = "application/json"
M = month_key()
PREV = (dt.date.today().replace(day=1) - dt.timedelta(days=1)).strftime("%Y-%m")


def run_fastapi(code: str) -> str:
    """Runs FastAPI's code (backend venv) against this test's database and returns what it prints."""
    s = connection.settings_dict
    url = f"postgresql://{s['USER']}:{s['PASSWORD']}@{s['HOST'] or '127.0.0.1'}:{s['PORT'] or 5432}/{s['NAME']}"
    env = {**os.environ, "DATABASE_URL": url}
    r = subprocess.run(["/root/.venv/bin/python", "-c", code], cwd="/app/backend", env=env, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr[-2000:]
    return r.stdout.strip().splitlines()[-1]


def active_member_signin(client, *user_ids):
    """Sign in test users and give them the membership required by pack features."""
    for user_id in user_ids:
        signin(client, user_id)
    User.objects.filter(user_id__in=user_ids, role="member").update(membership_status="active")


# ---------- a realistic month of members ----------
def member(uid, postcode, pt, avail=("weekends",), ints=("woodland",), temperament="calm", good=True, opted=True,
           status="active", dog=True, env="selfhosted", **user):
    User.objects.create(user_id=uid, email=f"{uid}@example.com", first_name=uid.split("_")[1].title(), role="member",
                        env=env, membership_status=status, **user)
    if dog:
        Dog.objects.create(owner_id=uid, name=f"Dog of {uid}", breed="Collie")
    PackProfile.objects.create(user_id=uid, opted_in=opted, postcode=postcode, availability=list(avail), interests=list(ints),
                               temperament=temperament, good_with_dogs=good)
    key = "pc:" + postcode.replace(" ", "").upper()
    if not GeoCache.objects.filter(q=key).exists():
        GeoCache.objects.create(q=key, lat=pt and pt[0], lng=pt and pt[1], name="")


def month_of_members():
    # Ribble Valley (BB): six calm members within ~15 km, a reactive dog that needs a calm, dog-friendly match, a
    # second reactive dog that may never meet the first, and someone 58 km away.
    member("u_wren", "BB7 6AA", (53.875, -2.392), pack_waiting_since=PREV, pack_waiting_notified=PREV)  # missed out last month
    member("u_alba", "BB7 1AA", (53.870, -2.390), ints=("woodland", "hill_walks"))
    member("u_bea", "BB7 2AA", (53.880, -2.390))
    member("u_cal", "BB7 3AA", (53.890, -2.395), avail=("weekends", "weekday_mornings"))
    member("u_dee", "BB7 4AA", (53.900, -2.400), ints=("hill_walks",))
    member("u_eli", "BB6 5AA", (53.800, -2.400))
    member("u_fen", "BB5 6AA", (53.750, -2.380))
    member("u_gus", "BB5 7AA", (53.760, -2.370), temperament="reactive")
    member("u_hal", "BB5 8AA", (53.755, -2.375), temperament="reactive")
    member("u_ivo", "BB5 9AA", (53.758, -2.372), good=False)  # calm but not dog-friendly: no match for a reactive dog
    member("u_far", "BB9 9AA", (54.400, -2.390))
    member("u_eve", "BB7 5AB", (53.872, -2.391), avail=("weekday_evenings",))  # nobody else walks evenings
    # no coordinates (lookup found nothing): same postcode district only
    member("u_kit", "LA2 1ZZ", None)
    member("u_lou", "LA2 2ZZ", None)
    member("u_max", "LA3 1ZZ", None)
    # Preston (PR): Ned and Ola were in a pack together 30 days ago, so they aren't paired again yet
    member("u_ned", "PR1 1AA", (53.760, -2.700))
    member("u_ola", "PR1 2AA", (53.762, -2.702))
    member("u_pip", "PR1 3AA", (53.765, -2.705))
    # not eligible: lapsed, leaving, no dog, opted out, no postcode area, another deployment environment
    member("u_lap", "BB7 1AB", (53.871, -2.391), status="none")
    member("u_del", "BB7 1AC", (53.871, -2.391), deletion_scheduled_for=dt.datetime.now(dt.timezone.utc))
    member("u_nod", "BB7 1AD", (53.871, -2.391), dog=False)
    member("u_out", "BB7 1AE", (53.871, -2.391), opted=False)
    member("u_bad", "12345", (53.871, -2.391))
    member("u_liv", "BB7 1AF", (53.871, -2.391), env="live")
    # already in an approved pack this month
    member("u_qui", "BB7 1AG", (53.871, -2.391))
    member("u_rue", "BB7 1AH", (53.871, -2.391))
    old = Pack.objects.create(name="PR Pack 1", month=PREV, status="approved", reasons=[],
                              created_at=dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=30))
    now = Pack.objects.create(name="BB Pack 9", month=M, status="approved", reasons=[])
    stale = Pack.objects.create(name="BB Pack 1", month=M, status="draft", reasons=["old run"])
    for p, ids in ((old, ["u_ned", "u_ola"]), (now, ["u_qui", "u_rue"]), (stale, ["u_alba", "u_bea"])):
        PackMember.objects.bulk_create([PackMember(pack_id=p.id, user_id=u, position=i) for i, u in enumerate(ids)])
    return {"stale": stale.id, "start": set(Pack.objects.values_list("id", flat=True))}


def outcome(start: set) -> dict:
    packs_ = {p["id"]: p for p in pack_admin.find_packs()}
    users = {u["user_id"]: (u["pack_waiting_since"], u["pack_waiting_notified"])
             for u in User.objects.values("user_id", "pack_waiting_since", "pack_waiting_notified")}
    return {"new": sorted(((p["name"], p["status"], p["month"], p["member_ids"], p["reasons"])
                           for i, p in packs_.items() if i not in start)),
            "old": sorted((p["name"], p["status"]) for i, p in packs_.items() if i in start),
            "users": users,
            "notes": sorted(Notification.objects.values_list("user_id", "text", "link")),
            "last_run": (AppConfig.objects.filter(key="main").values_list("value", flat=True).first() or {}).get("last_pack_run")}


def undo_run(start: set, users: dict, stale: str) -> None:
    Pack.objects.exclude(id__in=start).delete()
    Pack.objects.filter(id=stale).update(status="draft")
    for uid, (since, notified) in users.items():
        User.objects.filter(user_id=uid).update(pack_waiting_since=since, pack_waiting_notified=notified)
    Notification.objects.all().delete()
    AppConfig.objects.filter(key="main").delete()


@pytest.mark.django_db
def test_admin_review_add_remove_approve_reject(client):
    active_member_signin(client, "user_admin", "user_member")
    month_of_members()
    run_matching(M)
    A = H("user_admin")
    assert client.post("/api/admin/packs/run", **H("user_member")).status_code == 403
    listed = {p["name"]: p for p in client.get("/api/admin/packs", **A).json()}
    assert {"BB Pack 1", "BB Pack 2", "LA Pack 3", "PR Pack 4", "BB Pack 9"} <= set(listed)
    full, two = listed["BB Pack 1"], listed["PR Pack 4"]
    assert all(x["temperament"] for x in full["members"])  # admins always see behaviour
    available = client.get("/api/admin/packs/available", **A).json()
    assert [x["user_id"] for x in available][:1] and all(x["waiting_since"] == M for x in available)
    assert {x["user_id"] for x in available} == {"u_far", "u_eve", "u_max", "u_gus", "u_ivo", "u_ola"}
    url = "/api/admin/packs/"
    assert client.post(url + full["id"] + "/add/u_far", **A).json() == {"detail": "Packs have at most 5 members"}
    assert client.post(url + two["id"] + "/add/" + two["members"][0]["user_id"], **A).json() == {"detail": "Already in this pack"}
    assert client.post(url + two["id"] + "/add/u_lap", **A).json() == {"detail": "This member isn't opted in to pack matching"}
    assert client.post(url + two["id"] + "/add/u_qui", **A).json() == {"detail": "This member is already in an approved pack this month"}
    assert client.post(url + listed["BB Pack 2"]["id"] + "/add/u_gus", **A).json() == {
        "detail": "Not a safe dog match with Hal's dog (reactivity)"}
    # adding someone already in another draft moves them; the pack is marked as edited
    r = client.post(url + two["id"] + "/add/u_eli", **A)
    assert r.status_code == 200 and "Edited by the Wild Hound team" in r.json()["reasons"]
    assert PackMember.objects.filter(user_id="u_eli", pack__month=M, pack__status="draft").count() == 1
    r = client.post(url + two["id"] + "/remove/u_eli", **A)
    assert [x["user_id"] for x in r.json()["members"]] == [x["user_id"] for x in two["members"]]
    assert client.post(url + two["id"] + "/remove/u_eli", **A).json() == {"detail": "Draft pack or member not found"}
    # approve needs 2 members; approval tells everyone, clears the waiting queue and awards Pack Starter per dog
    la = listed["LA Pack 3"]
    client.post(url + la["id"] + "/remove/" + la["members"][0]["user_id"], **A)
    assert client.post(url + la["id"] + "/approve", **A).json() == {"detail": "A pack needs at least 2 members"}
    assert client.post(url + la["id"] + "/maybe", **A).json() == {"detail": "Unknown action"}
    assert client.post(url + la["id"] + "/reject", **A).json()["status"] == "rejected"
    assert client.post(url + la["id"] + "/reject", **A).json() == {"detail": "Draft pack not found"}
    User.objects.filter(user_id=full["members"][0]["user_id"]).update(pack_waiting_since=PREV)
    r = client.post(url + full["id"] + "/approve", **A)
    assert r.status_code == 200 and r.json()["status"] == "approved"
    ids = [x["user_id"] for x in full["members"]]
    assert not User.objects.filter(user_id__in=ids, pack_waiting_since__isnull=False).exists()
    assert Notification.objects.filter(user_id__in=ids, text="You've been matched with BB Pack 1! Say hello in your pack chat.").count() == 5
    assert Achievement.objects.filter(user_id__in=ids, badge="pack-starter").count() == 5
    assert Pack.objects.get(id=full["id"]).decided_by_id == "user_admin"
    # an approved pack is no longer editable
    assert client.post(url + full["id"] + "/remove/" + ids[0], **A).status_code == 404


@pytest.mark.django_db
def test_meeting_point(monkeypatch):
    month_of_members()
    calls = []

    def fake_get(self, url, params=None, **kw):
        calls.append(url)
        return httpx.Response(200, json={"result": [{"parish": "Read", "admin_district": "Ribble Valley", "postcode": "BB12 7PN"}]},
                              request=httpx.Request("GET", url))
    monkeypatch.setattr(httpx.Client, "get", fake_get)
    pack = {"id": None, "member_ids": ["u_alba", "u_bea", "u_dee"]}
    mid = ((53.870 + 53.880 + 53.900) / 3, -2.3933)
    # no listed adventure nearby: the named area at the middle, max_km = furthest member from it
    mp = packs.meeting_point(pack)
    assert mp["kind"] == "area" and mp["name"] == "Read, Ribble Valley" and mp["adventure_id"] is None
    assert (mp["lat"], mp["lng"]) == (round(mid[0], 4), round(mid[1], 4))
    assert mp["max_km"] == round(max(packs.km((mp["lat"], mp["lng"]), p) for p in ((53.870, -2.390), (53.880, -2.390), (53.900, -2.400))), 1)
    # a listed adventure within 12 km of the middle wins; one further away or inactive is ignored
    Adventure.objects.create(title="Far Fell", lat=54.2, lng=-2.39, distance_km=5, duration_hours=2)
    Adventure.objects.create(title="Closed Wood", lat=53.884, lng=-2.393, active=False, distance_km=5, duration_hours=2)
    near = Adventure.objects.create(title="Spring Wood", lat=53.86, lng=-2.36, distance_km=5, duration_hours=2)
    mp = packs.meeting_point(pack)
    assert (mp["kind"], mp["name"], mp["adventure_id"], mp["lat"]) == ("adventure", "Spring Wood", near.id, 53.86)
    # cached on the pack until its members change
    p = Pack.objects.create(name="BB Pack 5", month=M, status="approved", reasons=[])
    stored = packs.meeting_point({"id": p.id, "member_ids": ["u_alba", "u_bea"]})
    Adventure.objects.filter(id=near.id).update(active=False)
    again = packs.meeting_point({**packs.get_pack(p.id), "member_ids": ["u_alba", "u_bea"]})
    assert again == stored and Pack.objects.get(id=p.id).meeting_point_sig == "u_alba,u_bea"
    # postcodes.io down: a friendly fallback name; fewer than two known points: no meeting point
    monkeypatch.setattr(httpx.Client, "get", lambda *a, **k: (_ for _ in ()).throw(httpx.ConnectError("down")))
    assert packs.meeting_point({"id": None, "member_ids": ["u_alba", "u_bea"]})["name"] == "the middle of your pack's area"
    assert packs.meeting_point({"id": None, "member_ids": ["u_kit", "u_lou"]}) is None
    # an unknown postcode lookup that fails is not cached (tried again next time)
    assert packs.postcode_point("ZZ9 9ZZ") is None and not GeoCache.objects.filter(q="pc:ZZ99ZZ").exists()


# ---------- pack walks ----------
def approved_pack(client):
    for who in ("user_member", "user_other", "user_third"):
        active_member_signin(client, who)
        new_dog(client, who)
    p = Pack.objects.create(name="BB Pack 7", month=M, status="approved", reasons=[])
    PackMember.objects.bulk_create([PackMember(pack_id=p.id, user_id=u, position=i) for i, u in enumerate(("user_member", "user_other"))])
    return str(p.id)


@pytest.mark.django_db
def test_walk_invitations_responses_cancel_and_permissions(client):
    pid = approved_pack(client)
    url = f"/api/packs/{pid}/walks"
    soon = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=3)).replace(hour=9, minute=30, second=0, microsecond=0)
    body = {"title": "  Spring Wood loop ", "start_at": soon.isoformat(), "meeting_point": " Car park, Spring Lane ", "note": " Bring towels "}
    assert client.post(url, {**body, "start_at": "2020-01-01T09:00:00Z"}, content_type=J, **H("user_member")).json() == {"detail": "Pick a time in the future"}
    closed = Adventure.objects.create(title="Closed", active=False, distance_km=1, duration_hours=1)
    assert client.post(url, {**body, "adventure_id": closed.id}, content_type=J, **H("user_member")).json() == {"detail": "That adventure isn't available"}
    assert client.post(url, body, content_type=J, **H("user_third")).json() == {"detail": "Pack not found"}  # not in this pack
    assert client.post(url, {**body, "title": ""}, content_type=J, **H("user_member")).status_code == 422
    r = client.post(url, body, content_type=J, **H("user_member"))
    w = r.json()
    assert r.status_code == 201 and (w["title"], w["meeting_point"], w["note"], w["my_response"], w["is_mine"]) == (
        "Spring Wood loop", "Car park, Spring Lane", "Bring towels", "in", True)
    when = soon.strftime("%a %d %b, %H:%M")
    # the invitation reaches the other pack members, not the proposer
    assert list(Notification.objects.values_list("user_id", "text", "link")) == [
        ("user_other", f"Ann suggested a walk: Spring Wood loop ({when}). Are you in?", "/connect/pack")]
    r = client.post(f"{url}/{w['id']}/respond", {"response": "maybe"}, content_type=J, **H("user_other"))
    assert r.status_code == 200 and r.json()["my_response"] == "maybe" and not r.json()["is_mine"]
    assert client.post(f"{url}/{w['id']}/respond", {"response": "never"}, content_type=J, **H("user_other")).status_code == 422
    r = client.post(f"{url}/{w['id']}/respond", {"response": "out"}, content_type=J, **H("user_other"))
    assert [(x["user_id"], x["response"]) for x in r.json()["replies"]] == [("user_member", "in"), ("user_other", "out")]
    assert client.get(url, **H("user_third")).status_code == 404 and client.get(url, **H("user_admin")).status_code in (403, 404)
    assert [x["id"] for x in client.get(url, **H("user_other")).json()] == [w["id"]]
    # only the proposer can cancel; a cancelled walk is gone everywhere
    assert client.post(f"{url}/{w['id']}/cancel", **H("user_other")).json() == {"detail": "Walk not found"}
    r = client.post(f"{url}/{w['id']}/cancel", **H("user_member"))
    assert (r.status_code, r["Content-Type"]) == (204, "application/json")
    assert client.get(url, **H("user_other")).json() == []
    assert client.post(f"{url}/{w['id']}/respond", {"response": "in"}, content_type=J, **H("user_other")).json() == {"detail": "Walk not found"}
    assert client.get(f"{url}/{w['id']}/calendar.ics", **H("user_other")).json() == {"detail": "Walk not found"}
    assert Notification.objects.count() == 1  # cancelling sends no notifications (same as FastAPI)
    # walks that started more than 6 hours ago drop off the planner
    r = client.post(url, body, content_type=J, **H("user_other"))
    from apps.data.models import PackWalk
    PackWalk.objects.filter(id=r.json()["id"]).update(start_at=dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=7))
    assert client.get(url, **H("user_member")).json() == []


@pytest.mark.django_db
def test_calendar_file_and_walk_photos(client):
    pid = approved_pack(client)
    url = f"/api/packs/{pid}/walks"
    start = dt.datetime(2030, 6, 1, 8, 0, tzinfo=dt.timezone.utc)
    w = client.post(url, {"title": "Hills, dales; and\\more", "start_at": start.isoformat(), "meeting_point": "Car park, Lane 2",
                          "note": "Line one\nline two"}, content_type=J, **H("user_member")).json()
    r = client.get(f"{url}/{w['id']}/calendar.ics", **H("user_other"))
    assert r.status_code == 200 and r["Content-Type"] == "text/calendar; charset=utf-8"
    assert r["Content-Disposition"] == 'attachment; filename="pack-walk.ics"'
    lines = r.content.decode().split("\r\n")
    assert lines[:6] == ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Wild Hound Club//Pack walks//EN", "CALSCALE:GREGORIAN",
                         "METHOD:PUBLISH", "BEGIN:VEVENT"]
    assert f"UID:{w['id']}@wildhoundclub" in lines and "DTSTART:20300601T080000Z" in lines and "DTEND:20300601T100000Z" in lines
    assert "SUMMARY:Hills\\, dales\\; and\\\\more" in lines and "LOCATION:Car park\\, Lane 2" in lines
    assert "DESCRIPTION:BB Pack 7 pack walk via Wild Hound Club. Line one\\nline two" in lines
    assert lines[-8:] == ["BEGIN:VALARM", "TRIGGER:-PT2H", "ACTION:DISPLAY", "DESCRIPTION:Pack walk in 2 hours", "END:VALARM",
                          "END:VEVENT", "END:VCALENDAR", ""]
    assert client.get(f"{url}/{w['id']}/calendar.ics", **H("user_third")).status_code == 404
    # photos: 1 to 4 JPG/PNG/WebP/HEIC images, optionally tagged with a walk of this pack
    from django.core.files.uploadedfile import SimpleUploadedFile

    def img(n=1, kind="image/png"):
        from apps.core.tests.photos import PNG
        return [SimpleUploadedFile(f"p{i}.png", PNG, content_type=kind) for i in range(n)]
    purl = f"/api/packs/{pid}/photos"
    assert client.post(purl, {"files": img(5)}, **H("user_member")).json() == {"detail": "Share between 1 and 4 photos at a time"}
    assert client.post(purl, {"files": img(1, "image/gif")}, **H("user_member")).json() == {"detail": "Photos must be JPG, PNG, WebP or HEIC"}
    assert client.post(purl, {"files": img(), "walk_id": "nope"}, **H("user_member")).json() == {"detail": "That walk isn't in this pack"}
    r = client.post(purl, {"text": "x" * 1001}, **H("user_member"))
    assert r.status_code == 422 and [e["loc"] for e in r.json()["detail"]] == [["body", "files"], ["body", "text"]]
    r = client.post(purl, {"files": img(2), "text": " Great walk ", "walk_id": w["id"]}, **H("user_member"))
    msg = r.json()
    assert r.status_code == 201 and (msg["text"], msg["walk_title"], len(msg["photo_ids"])) == ("Great walk", "Hills, dales; and\\more", 2)
    assert [x["id"] for x in client.get(f"/api/packs/{pid}/messages", **H("user_other")).json()] == [msg["id"]]
    got = client.get(f"{purl}/{msg['photo_ids'][0]}", **H("user_other"))
    assert got.status_code == 200 and got["Content-Type"] == "image/png" and got.content.startswith(b"\x89PNG")
    assert client.get(f"{purl}/{msg['photo_ids'][0]}", **H("user_third")).json() == {"detail": "Pack not found"}
    assert client.get(f"{purl}/{msg['id']}", **H("user_other")).json() == {"detail": "Photo not found"}
    signin(client, "user_admin")
    report_url = f"/api/packs/{pid}/messages/{msg['id']}/report"
    for who in ["user_other", "user_member"]:
        assert client.post(report_url, {"reason": "photo privacy"}, content_type=J, **H(who)).status_code == 201
    reports = client.get("/api/admin/reports", **H("user_admin")).json()
    assert reports[0]["media_types"] == ["image/png", "image/png"]
    review = "/api/admin/reports/" + reports[0]["id"]
    assert client.get(review + "/media/1", **H("user_admin")).content.startswith(b"\x89PNG")
    assert client.get(review + "/media/2", **H("user_admin")).status_code == 404
    assert client.post(review + "/resolve", {"action": "remove_message"}, content_type=J, **H("user_admin")).status_code == 204
    assert client.post(report_url, {"reason": "photo privacy"}, content_type=J, **H("user_other")).status_code == 404
    assert client.get(f"{purl}/{msg['photo_ids'][0]}", **H("user_other")).status_code == 404
    assert [r["status"] for r in client.get("/api/admin/reports", **H("user_admin")).json()] == ["removed", "removed"]



# ---------- weather ----------
FORECAST = {"hourly": {"time": [], "temperature_2m": [], "apparent_temperature": [], "precipitation_probability": [],
                       "weather_code": [], "wind_speed_10m": []}}


def forecast_for(at: dt.datetime, temp=3.4, feels=0.6, rain=55, code=61, wind=38.0) -> dict:
    h = {k: list(v) for k, v in FORECAST["hourly"].items()}
    for k, v in (("time", at.strftime("%Y-%m-%dT%H:00")), ("temperature_2m", temp), ("apparent_temperature", feels),
                 ("precipitation_probability", rain), ("weather_code", code), ("wind_speed_10m", wind)):
        h[k].append(v)
    return {"hourly": h}


@pytest.mark.django_db
def test_weather_answers_and_fallbacks(client, monkeypatch):
    signin(client, "user_member"), signin(client, "user_admin")
    at = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=2)).replace(minute=0, second=0, microsecond=0)
    calls = []

    def fake(url, params):
        calls.append(url)
        if url == weather.GEO:
            return {"results": [{"name": "Clitheroe", "admin1": "England", "latitude": 53.87, "longitude": -2.39}]}
        return forecast_for(at)
    monkeypatch.setattr(weather, "_get", fake)
    q = lambda **kw: client.get("/api/weather", {"at": at.isoformat(), **kw}, **H("user_member")).json()  # noqa: E731
    w = q(place="Clitheroe Castle car park")
    assert w == {"available": True, "reason": "", "place": "Clitheroe, England", "summary": "Light rain", "temp_c": 3.0,
                 "feels_c": 1.0, "rain_chance": 55, "wind_kmh": 38.0,
                 "tips": ["Water and a collapsible bowl", "Waterproofs and a towel for the car",
                          "Warm layers, and a dog coat for short-coated breeds", "Windproof layer — exposed ridges will feel colder"]}
    n = len(calls)
    assert q(place="Clitheroe Castle car park") == w and len(calls) == n  # place and forecast both cached
    assert q(lat=53.5, lng=-2.1, place="Somewhere")["place"] == "Somewhere"  # pinned adventure: no place lookup
    assert q() == {**Weather(available=False, reason="No location set")}
    far = client.get("/api/weather", {"at": (at + dt.timedelta(days=20)).isoformat(), "place": "x"}, **H("user_member")).json()
    assert far["reason"] == "Forecast appears about 2 weeks before the walk"
    past = client.get("/api/weather", {"at": (at - dt.timedelta(days=3)).isoformat(), "place": "x"}, **H("user_member")).json()
    assert past["reason"] == "This walk has passed"
    assert client.get("/api/weather", {"place": "x"}, **H("user_member")).status_code == 422
    assert client.get("/api/weather", {"at": at.isoformat()}).status_code in (401, 403)
    # Open-Meteo down: place lookups say "couldn't find" (and are not cached), forecasts answer 502 (the chip hides)
    def down(url, params):
        raise httpx.ConnectError("Open-Meteo unreachable")
    monkeypatch.setattr(weather, "_get", down)
    assert q(place="Pendle Hill")["reason"] == "Couldn't find this place for a forecast"
    assert not GeoCache.objects.filter(q__contains="pendle").exists()
    WeatherCache.objects.all().delete()
    r = client.get("/api/weather", {"at": at.isoformat(), "lat": 53.87, "lng": -2.39}, **H("user_member"))
    assert (r.status_code, r.json()) == (502, {"detail": "Weather is unavailable right now"})
    # a hard error from the service (HTTP 500) is the same; a forecast without this hour says so
    monkeypatch.setattr(weather, "_get", lambda url, params: (_ for _ in ()).throw(
        httpx.HTTPStatusError("500", request=httpx.Request("GET", url), response=httpx.Response(500))))
    assert client.get("/api/weather", {"at": at.isoformat(), "lat": 53.8, "lng": -2.3}, **H("user_member")).status_code == 502
    monkeypatch.setattr(weather, "_get", lambda url, params: FORECAST)
    assert client.get("/api/weather", {"at": at.isoformat(), "lat": 53.7, "lng": -2.2}, **H("user_member")).json()["reason"] == "No forecast for this time yet"
    # the admin place lookup: a place, or null when nothing (or the service is down)
    monkeypatch.setattr(weather, "_get", down)
    r = client.get("/api/admin/geocode", {"q": "Nowhere Fell"}, **H("user_admin"))
    assert (r.status_code, r.content) == (200, b"null")
    assert client.get("/api/admin/geocode", {"q": "Clitheroe Castle car park"}, **H("user_admin")).json() == {"name": "Clitheroe, England", "lat": 53.87, "lng": -2.39}
    assert client.get("/api/admin/geocode", {"q": "x"}, **H("user_admin")).status_code == 422
    assert client.get("/api/admin/geocode", {"q": "Clitheroe"}, **H("user_member")).status_code == 403


def Weather(**kw):
    return weather.Weather(**kw).model_dump()
