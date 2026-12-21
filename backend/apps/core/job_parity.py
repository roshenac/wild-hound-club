"""Background-job parity: run FastAPI's job function and the Django/Celery job function on the same TEST_ set-up and
compare what each one did (emails captured, never sent; database effects). Only TEST_ records are created, and
everything a run creates is deleted again before the next run.

Run: cd /app/backend && /app/.venv-django/bin/python apps/core/job_parity.py
Precondition (checked): no real booking is in the 20-30h reminder window and no real pod is due its size check,
so neither job can touch anyone else's data.
"""
import json
import re
import subprocess
import sys

FASTAPI = ["/etc/supervisor/emergent-env-exec", "/root/.venv/bin/python", "-c"]
DJANGO = ["env", "DJANGO_SETTINGS_MODULE=config.settings.dev", "EMAIL_BACKEND=memory", "/app/.venv-django/bin/python", "-c"]
DJ_SETUP = "import django, json; django.setup()\nfrom apps.core import mailer\n"
DJ_OUT = "print('@@' + json.dumps([{k: e[k] for k in ('to', 'subject', 'html', 'key')} for e in mailer.outbox]))"
FA_SETUP = """import asyncio, json, types
out = []
async def fake(**kw):
    out.append({"to": kw["to"], "subject": kw["subject"], "html": kw["html"], "key": kw.get("idempotency_key")})
    return "captured"
"""


def sql(q: str) -> str:
    return subprocess.run(["sudo", "-u", "postgres", "psql", "-d", "wildhound", "-Atqc", q], capture_output=True, text=True,
                          check=True).stdout.strip()


def run(cmd: list, code: str) -> list:
    p = subprocess.run(cmd + [code], capture_output=True, text=True, cwd="/app/backend", timeout=300)
    line = next((ln for ln in p.stdout.splitlines() if ln.startswith("@@")), None)
    if line is None:
        raise SystemExit(f"job run failed:\n{p.stdout[-1500:]}\n{p.stderr[-3000:]}")
    return json.loads(line[2:])


def member() -> str:
    return sql("select user_id from users where email like 'member+clerk_test%' limit 1")


# ---------- reminders ----------
def reminders_setup() -> tuple:
    uid = member()
    dog = sql(f"insert into dogs (owner_id, name, breed) values ('{uid}', 'TEST_ Job Pup', 'Collie') returning id")
    ev = sql("insert into events (kind, title, start_at, duration_min, capacity, location) values "
             "('walk', 'TEST_ job walk', now() + interval '25 hours', 90, 4, 'TEST_ car park') returning id")
    ev2 = sql("insert into events (kind, title, start_at, duration_min, capacity) values "
              "('assessment', 'TEST_ job assessment', now() + interval '26 hours', 60, 1) returning id")
    far = sql("insert into events (kind, title, start_at, duration_min, capacity) values "
              "('walk', 'TEST_ job far walk', now() + interval '50 hours', 60, 4) returning id")
    for e, status, sent in ((ev, "confirmed", "false"), (ev2, "confirmed", "false"), (far, "confirmed", "false"),
                            (ev, "cancelled", "false"), (ev2, "confirmed", "true")):
        sql(f"insert into event_bookings (kind, event_id, dog_id, owner_id, status, reminder_sent) values "
            f"((select kind from events where id = '{e}'), '{e}', '{dog}', '{uid}', '{status}', {sent})")
    return dog, (ev, ev2, far)


def reminders_effects(evs) -> str:
    ids = "','".join(evs)
    return sql(f"select string_agg(e.title || ':' || b.status || ':' || b.reminder_sent, ' | ' order by e.title, b.status, b.reminder_sent) "
               f"from event_bookings b join events e on e.id = b.event_id where e.id in ('{ids}')")


def reminders_cleanup(dog, evs):
    ids = "','".join(evs)
    sql(f"delete from event_bookings where event_id in ('{ids}'); delete from events where id in ('{ids}'); delete from dogs where id = '{dog}'")


def reminders() -> list:
    assert sql("select count(*) from events e join event_bookings b on b.event_id = e.id where e.start_at between now() + interval '19 hours' "
               "and now() + interval '31 hours' and not e.cancelled and b.status = 'confirmed' and not b.reminder_sent") == "0", "real bookings in the window"
    out = []
    for name, cmd, code in (
        ("fastapi", FASTAPI, FA_SETUP + "import lib.reminders as r\nr.send_email = fake\n_s = asyncio.sleep\nr.asyncio = types.SimpleNamespace(sleep=lambda s: _s(0))\n"
                             "n = asyncio.run(r.send_due_reminders())\nprint('@@' + json.dumps(out))"),
        ("django", DJANGO, DJ_SETUP + "from apps.commerce.reminders import send_due_reminders\nsend_due_reminders(pause=0)\n" + DJ_OUT),
    ):
        dog, evs = reminders_setup()
        try:
            mails = run(cmd, code)
            second = run(cmd, code)  # a second tick sends nothing new
            out.append((name, [{**mm, "html": re.sub(r'<img src="[^"]*"', '<img src="<logo>"', mm["html"]), "key": "whc-reminder-<b>" if mm["key"] else None}
                               for mm in mails], len(second), reminders_effects(evs)))
        finally:
            reminders_cleanup(dog, evs)
    return out


# ---------- pod housekeeping ----------
def pods_setup() -> tuple:
    uid = member()
    dog = sql(f"insert into dogs (owner_id, name, breed) values ('{uid}', 'TEST_ Pod Pup', 'Collie') returning id")
    # a skill the test member is not already in a pod for, so the move to the next pod can succeed
    skill = sql("select slug from skills s where active and not exists (select 1 from pod_members m join pods p on "
                f"p.id = m.pod_id where m.user_id = '{uid}' and m.status = 'active' and p.skill_slug = s.slug) order by \"order\" limit 1")
    pod = sql(f"insert into pods (name, category, skill_slug, start_date, duration_weeks, capacity, weekly_target_sessions, created_by) values "
              f"('TEST_ job pod', 'Recall', '{skill}', current_date, 4, 5, 3, 'system') returning id")
    full = sql(f"insert into pods (name, category, skill_slug, start_date, duration_weeks, capacity, weekly_target_sessions, created_by) values "
               f"('TEST_ job full pod', 'Recall', '{skill}', current_date, 4, 5, 3, 'system') returning id")
    sql(f"insert into pod_members (pod_id, user_id, dog_id, status) values ('{pod}', '{uid}', '{dog}', 'active')")
    t0 = sql("select now()")
    return uid, dog, skill, pod, full, t0


def pods_effects(uid, dog, pod, full, t0) -> dict:
    return {
        "pods": sql(f"select string_agg(name || ':' || cancelled || ':' || min_checked || ':' || cancel_reason, ' | ' order by name) from pods where id in ('{pod}', '{full}')"),
        "memberships": sql(f"select string_agg(case when p.id = '{pod}' then 'old' when p.created_at >= '{t0}' then 'new auto pod' else 'existing pod' end "
                           f"|| ':' || m.status, ' | ' order by m.status) from pod_members m join pods p on p.id = m.pod_id where m.dog_id = '{dog}'"),
        "notices": sql(f"select string_agg(regexp_replace(text, '“[^”]*Pod — [^”]*”, starting [0-9]+ [A-Za-z]+', '“<target>”, starting <date>'), ' | ') "
                       f"from notifications where user_id = '{uid}' and created_at >= '{t0}'"),
        "new auto pods": sql(f"select string_agg(skill_slug || ':' || capacity || ':' || duration_weeks || ':' || weekly_target_sessions || ':' || extract(isodow from start_date), ' | ' order by skill_slug) "
                             f"from pods where created_at >= '{t0}' and auto_created"),
    }


def pods_cleanup(uid, dog, pod, full, t0):
    sql(f"delete from notifications where user_id = '{uid}' and created_at >= '{t0}'")
    sql(f"delete from pod_members where dog_id = '{dog}'")
    sql(f"delete from pods where id in ('{pod}', '{full}') or (created_at >= '{t0}' and auto_created)")
    sql(f"delete from dogs where id = '{dog}'")


def pods() -> list:
    assert sql("select count(*) from pods where not is_deleted and not cancelled and not min_checked and start_date between current_date - 1 "
               "and current_date and name not like 'TEST\\_%'") == "0", "real pods due their size check"
    out = []
    for name, cmd, code in (
        ("fastapi", FASTAPI, FA_SETUP + "from routers.pods import pod_housekeeping\nasyncio.run(pod_housekeeping())\nprint('@@[]')"),
        ("django", DJANGO, DJ_SETUP + "from apps.community.housekeeping import pod_housekeeping\nprint('@@' + json.dumps(pod_housekeeping()))"),
    ):
        uid, dog, skill, pod, full, t0 = pods_setup()
        # the "full" pod has two members (one per member), so give it TEST_ dogs of two test members
        d2 = sql(f"insert into dogs (owner_id, name, breed) values ('{uid}', 'TEST_ Pod Pup 2', 'Collie') returning id")
        uid2 = sql("select user_id from users where email like 'member2+clerk_test%' limit 1")
        d3 = sql(f"insert into dogs (owner_id, name, breed) values ('{uid2}', 'TEST_ Pod Pup 3', 'Collie') returning id")
        sql(f"insert into pod_members (pod_id, user_id, dog_id, status) values ('{full}', '{uid}', '{d2}', 'active'), ('{full}', '{uid2}', '{d3}', 'active')")
        try:
            run(cmd, code)
            out.append((name, pods_effects(uid, dog, pod, full, t0)))
        finally:
            sql(f"delete from pod_members where dog_id in ('{d2}', '{d3}')")
            pods_cleanup(uid, dog, pod, full, t0)
            sql(f"delete from dogs where id in ('{d2}', '{d3}')")
    return out


if __name__ == "__main__":
    ok = True
    for job in (reminders, pods):
        (fa_name, *fa), (dj_name, *dj) = job()
        same = fa == dj
        ok &= same
        print(f"{'SAME' if same else 'DIFF'}  {job.__name__}")
        if not same or "-v" in sys.argv:
            print("  fastapi:", json.dumps(fa, default=str)[:3000])
            print("  django: ", json.dumps(dj, default=str)[:3000])
    print("left behind:", sql("select (select count(*) from dogs where name like 'TEST\\_ Job%' or name like 'TEST\\_ Pod Pup%'), "
                              "(select count(*) from events where title like 'TEST\\_ job%'), (select count(*) from pods where name like 'TEST\\_ job%')"))
    sys.exit(0 if ok else 1)
