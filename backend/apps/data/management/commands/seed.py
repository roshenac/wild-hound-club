"""python manage.py seed — the catalogue: skills (with level content), milestones, app settings, the starter UK
walks and the shop range (patches + merch with per-size stock).

Idempotent: a row is only inserted when its key is missing, so admin edits are never overwritten and deleted
products or walks are never brought back. Safe to run on every start. Catalogue only: no members, dogs or orders.
"""
import json
from datetime import timedelta
from pathlib import Path

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from apps.data.models import Adventure, AppConfig, Milestone, ShopProduct, ShopProductSize, Skill
from apps.data.catalogue.seed_data import CONFIG, LEVEL_FOCUS, MILESTONES, PLACEHOLDER, SKILLS, STAGES, WALKS_FILE, _sentences
from apps.data.catalogue.shop_catalogue import MERCH_V2, PATCH_PENCE, PATCH_STOCK

BACKEND = Path(__file__).resolve().parents[4]
SKILL_CONTENT = BACKEND / "assets" / "skill_content.json"
SIZE_ORDER = ("XS", "S", "M", "L", "XL", "XXL")


def skill_stages(slug: str, content: dict) -> list[dict]:
    """Level structure for a new skill, filled from the Wild Hound skill guide where available."""
    c = content.get(slug)
    stages = []
    for n, title, points, optional in STAGES:
        st = {"number": n, "title": title, "points": points, "optional": optional, "objectives": PLACEHOLDER,
              "instructions": PLACEHOLDER, "exercises": [], "guidance": PLACEHOLDER}
        text = (c["stretch"] if n == 5 else c["levels"].get(str(n), "")) if c else ""
        if text:
            st.update(objectives=LEVEL_FOCUS.get(n, ""), instructions="", guidance="", exercises=_sentences(text))
        stages.append(st)
    return stages


def insert_missing(model, objs: list, key: str) -> set:
    """INSERT ... ON CONFLICT DO NOTHING; returns the keys that were actually inserted."""
    keys = [getattr(o, key) for o in objs]
    existing = set(model.objects.filter(**{f"{key}__in": keys}).values_list(key, flat=True))
    model.objects.bulk_create([o for o in objs if getattr(o, key) not in existing], ignore_conflicts=True)
    return set(keys) - existing


def seed_all() -> dict[str, int]:
    now = timezone.now()
    content = json.loads(SKILL_CONTENT.read_text()) if SKILL_CONTENT.exists() else {}
    counts = {"skills": len(insert_missing(Skill, [
        Skill(slug=slug, order=order, name=name, description=desc, default_unlocked=slug == "loose-lead-legends",
              requires_all_previous=slug == "trail-etiquette-pro", active=True, stages=skill_stages(slug, content),
              created_at=now)
        for order, (slug, name, desc) in enumerate(SKILLS, start=1)], "slug"))}
    counts["milestones"] = len(insert_missing(Milestone, [
        Milestone(key=key, order=order, title=title, threshold=threshold, reward=reward, kind=kind, active=True,
                  created_at=now)
        for key, order, title, threshold, reward, kind in MILESTONES], "key"))
    # log_points_backfilled: a fresh database has no legacy logs to backfill
    counts["app_config"] = len(insert_missing(AppConfig, [AppConfig(
        key="main", value={k: v for k, v in CONFIG.items() if k != "key"} | {"log_points_backfilled": True},
        updated_at=now)], "key"))
    walks = json.loads(WALKS_FILE.read_text()) if WALKS_FILE.exists() else []
    counts["adventures"] = len(insert_missing(Adventure, [
        Adventure(**w, image_file_id=None, active=True, created_at=now) for w in walks], "seed_key"))
    products = [ShopProduct(
        id=f"whc-patch-{s.slug}", name=f"{s.name} Patch",
        description=f"Embroidered sew-on patch of the {s.name} skill badge. Unlocks when one of your dogs passes {s.name}.",
        price_pence=PATCH_PENCE, stock=PATCH_STOCK, members_only=False, requires_skill_id=s.slug, active=True,
        sort_order=100 + s.order, created_at=now + timedelta(microseconds=100 + s.order))
        for s in Skill.objects.order_by("order")]
    products += [ShopProduct(id=pid, name=name, description=desc, price_pence=pence, stock=stock,
                             members_only=members_only, requires_skill_id=None, active=True, sort_order=i,
                             created_at=now + timedelta(microseconds=i))
                 for i, (pid, name, desc, pence, stock, _sizes, members_only) in enumerate(MERCH_V2)]
    inserted = insert_missing(ShopProduct, products, "id")
    ShopProductSize.objects.bulk_create([
        ShopProductSize(product_id=pid, size=size, stock=n, position=SIZE_ORDER.index(size))
        for pid, *_rest, sizes, _mo in MERCH_V2 if pid in inserted for size, n in sizes.items()], ignore_conflicts=True)
    counts["shop_products"] = len(inserted)
    return counts


class Command(BaseCommand):
    help = "Insert the Wild Hound catalogue (skills, levels, rewards, settings, walks, shop) where missing."

    def handle(self, *args, **options):
        with transaction.atomic():
            counts = seed_all()
        totals = {m._meta.db_table: m.objects.count() for m in (Skill, Milestone, AppConfig, Adventure, ShopProduct, ShopProductSize)}
        self.stdout.write(f"inserted {counts}; totals {totals}")
