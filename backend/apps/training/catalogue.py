"""Skills catalogue, milestones and app settings (Django ORM). Rows come back as plain dicts keyed by column."""
import json
from datetime import date, datetime
from typing import Any, Optional

from django.db import connection
from django.utils import timezone

from apps.core.api import row
from apps.data.models import AppConfig, Milestone, Skill
from apps.data.catalogue.seed_data import CONFIG as DEFAULT_CONFIG


def get_config() -> dict:
    value = AppConfig.objects.filter(key="main").values_list("value", flat=True).first()
    # Older installations and endpoints that create a partial row must still
    # produce a complete config response. Stored values override seed defaults.
    return {**{k: v for k, v in DEFAULT_CONFIG.items() if k != "key"}, **(value or {}), "key": "main"}


def set_config(**changes: Any) -> None:
    """Merge keys into the settings document atomically (value = value || patch)."""
    patch = {k: (v.isoformat() if isinstance(v, (datetime, date)) else v) for k, v in changes.items()}
    AppConfig.objects.bulk_create([AppConfig(key="main", value={}, updated_at=timezone.now())], ignore_conflicts=True)
    with connection.cursor() as cur:
        cur.execute("UPDATE app_config SET value = value || %s::jsonb, updated_at = now() WHERE key = 'main'",
                    [json.dumps(patch)])


def list_skills(active_only: bool = True) -> list[dict]:
    qs = Skill.objects.order_by("order")
    if active_only:
        qs = qs.filter(active=True)
    return [row(x) for x in qs]


def get_skill(slug: Optional[str], active_only: bool = False) -> Optional[dict]:
    if not slug:
        return None
    qs = Skill.objects.filter(slug=slug)
    if active_only:
        qs = qs.filter(active=True)
    x = qs.first()
    return row(x) if x else None


def list_milestones(active_only: bool = True, kind: Optional[str] = None, by_threshold: bool = False) -> list[dict]:
    qs = Milestone.objects.order_by("threshold" if by_threshold else "order")
    if active_only:
        qs = qs.filter(active=True)
    if kind:
        qs = qs.filter(kind=kind)
    return [row(x) for x in qs]
