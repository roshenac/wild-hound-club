"""Stage 0 proof that Django manages the existing Wild Hound schema exactly and safely.

Runs on pytest-django's throwaway test database (built by `manage.py migrate`, dropped afterwards); the result is compared
with schema_snapshot.json (the original Alembic-built schema, frozen at the cut-over). Never touches the development or production database.
"""
import os
import subprocess
import sys
from pathlib import Path

import psycopg
import pytest
from django.core.management import call_command
from django.db import IntegrityError, connection, transaction

from apps.core.schema_diff import diff, snapshot
from apps.data.models import (Dog, Milestone, PointsEntry, RewardClaim, ShopProduct, ShopProductSize, Skill,
                              SkillUnlock, User, WaitlistAttempt, WaitlistEntry)
from apps.data.management.commands.seed import seed_all

BACKEND = Path(__file__).resolve().parents[3]


def _url(name: str) -> str:
    s = connection.settings_dict
    return f"postgresql://{s['USER']}:{s['PASSWORD']}@{s['HOST']}:{s['PORT']}/{name}"


SNAPSHOT = Path(__file__).with_name("schema_snapshot.json")


@pytest.mark.django_db
def test_django_schema_identical_to_the_original():
    """schema_snapshot.json was taken from the Alembic-built preview database at the cut-over (Alembic is retired);
    the database Django builds must still match it exactly."""
    import json
    def canon(x):  # sets and tuples become sorted lists, so the frozen JSON and a live snapshot compare equal
        if isinstance(x, dict):
            return {k: canon(v) for k, v in x.items()}
        if isinstance(x, (list, tuple, set, frozenset)):
            return sorted((canon(v) for v in x), key=repr)
        return x
    want = canon(json.loads(SNAPSHOT.read_text()))
    got = canon(json.loads(json.dumps(snapshot(_url(connection.settings_dict["NAME"])), default=list)))
    problems = [f"table {t}: only in {'original' if t in want else 'django'}" for t in sorted(set(want) ^ set(got))]
    problems += [f"table {t} differs" for t in sorted(set(want) & set(got)) if want[t] != got[t]]
    assert problems == [], "\n".join(problems)


@pytest.mark.django_db
def test_no_missing_migrations():
    call_command("makemigrations", "data", "--check", "--dry-run", verbosity=0)


@pytest.mark.django_db(transaction=True)
def test_migrations_reverse_and_reapply():
    call_command("migrate", "data", "zero", verbosity=0)
    with connection.cursor() as cur:
        cur.execute("SELECT to_regclass('public.users')")
        assert cur.fetchone()[0] is None
    call_command("migrate", "data", verbosity=0)
    assert Skill.objects.count() == 0


@pytest.mark.django_db
def test_seed_is_idempotent():
    first = seed_all()
    assert first == {"skills": 14, "milestones": 10, "app_config": 1, "adventures": 30, "shop_products": 22}
    assert ShopProductSize.objects.filter(product_id="whc-hoodie").count() == 6
    assert seed_all() == {k: 0 for k in first}
    slug = Skill.objects.order_by("order").first().slug
    Skill.objects.filter(slug=slug).update(name="Admin edit")
    seed_all()
    assert Skill.objects.get(slug=slug).name == "Admin edit"  # admin edits are never overwritten


def _member(uid="user_t0"):
    return User.objects.create(user_id=uid, email=f"{uid}@example.com", role="member", env="preview")


@pytest.mark.django_db
def test_ids_are_strings_and_db_defaults_apply():
    u = _member()
    dog = Dog.objects.create(owner=u, name="Fell")
    assert isinstance(dog.id, str) and len(dog.id) == 36
    again = Dog.objects.get(id=dog.id)
    assert isinstance(again.id, str) and again.owner_id == u.user_id and again.breed == "" and again.created_at
    a = WaitlistAttempt.objects.create(ip="1.2.3.4")
    assert isinstance(a.id, int)  # bigserial sequence


@pytest.mark.django_db
def test_database_cascades_on_member_delete():
    seed_all()
    u = _member()
    dog = Dog.objects.create(owner=u, name="Fell")
    PointsEntry.objects.create(source_key="t0:1", dog=dog, owner=u, points=5, reason="test")
    SkillUnlock.objects.create(dog=dog, owner=u, skill_slug_id=Skill.objects.order_by("order").first().slug, source="admin")
    User.objects.filter(user_id=u.user_id).delete()  # one DELETE; PostgreSQL cascades the rest
    assert not Dog.objects.filter(id=dog.id).exists()
    assert not PointsEntry.objects.filter(source_key="t0:1").exists()
    assert not SkillUnlock.objects.filter(dog_id=dog.id).exists()


@pytest.mark.django_db
def test_on_update_cascade_and_on_delete_restrict():
    seed_all()
    u = _member()
    dog = Dog.objects.create(owner=u, name="Fell")
    m = Milestone.objects.order_by("order").first()
    RewardClaim.objects.create(dog=dog, owner=u, milestone_key_id=m.key, title=m.title)
    with transaction.atomic(), pytest.raises(IntegrityError):
        Milestone.objects.filter(key=m.key).delete()  # RESTRICT: a claimed milestone can't be deleted
    Milestone.objects.filter(key=m.key).update(key="renamed-key")  # ON UPDATE CASCADE
    assert RewardClaim.objects.get(dog_id=dog.id).milestone_key_id == "renamed-key"
    slug = Skill.objects.order_by("order").first().slug
    Skill.objects.filter(slug=slug).update(slug=slug + "-renamed")
    assert ShopProduct.objects.get(id=f"whc-patch-{slug}").requires_skill_id == slug + "-renamed"


@pytest.mark.django_db
def test_check_and_partial_unique_constraints():
    seed_all()
    with transaction.atomic(), pytest.raises(IntegrityError):
        ShopProduct.objects.filter(id="whc-mug").update(stock=-1)
    WaitlistEntry.objects.create(name="A", email="a@example.com")
    with transaction.atomic(), pytest.raises(IntegrityError):
        WaitlistEntry.objects.create(name="B", email="a@example.com")  # one live entry per email
    WaitlistEntry.objects.filter(email="a@example.com").update(removed=True)
    WaitlistEntry.objects.create(name="C", email="a@example.com")  # allowed once the old one is removed
    assert WaitlistEntry.objects.filter(email="a@example.com").count() == 2
