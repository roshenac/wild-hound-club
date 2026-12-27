"""Skill unlocks and points (the parts Stage 2 needs: a paid member's new dog gets the membership unlocks).
Same rules as lib/progress.py and routers/payments.py grant_membership; the rest of training moves in Stage 3."""
from django.db import IntegrityError, transaction

from apps.data.models import PointsEntry, SkillUnlock, User
from apps.training.catalogue import get_config, list_skills


def unlocked_slugs(dog_id: str, skills: list[dict]) -> set:
    rows = set(SkillUnlock.objects.filter(dog_id=dog_id).values_list("skill_slug_id", flat=True))
    return rows | {s["slug"] for s in skills if s.get("default_unlocked")}


def unlock(dog: dict, slug: str, source: str, granted_by=None) -> bool:
    try:
        with transaction.atomic():
            SkillUnlock.objects.create(dog_id=dog["id"], owner_id=dog["owner_id"], skill_slug_id=slug, source=source,
                                       granted_by_id=granted_by)
        return True
    except IntegrityError:  # already unlocked
        return False


def award(dog: dict, key: str, points: int, reason: str) -> bool:
    """Idempotent: a second award with the same key is ignored."""
    if points == 0:
        return False
    try:
        with transaction.atomic():
            PointsEntry.objects.create(source_key=key, dog_id=dog["id"], owner_id=dog["owner_id"], points=points,
                                       reason=reason)
        return True
    except IntegrityError:
        return False


def grant_membership(dog: dict) -> int:
    """Membership opens every skill for this dog (the final skill still needs the others passed). Unlocks are
    permanent: they stay if the membership later ends."""
    skills = list_skills()
    have = unlocked_slugs(dog["id"], skills)
    n = sum(unlock(dog, s["slug"], "membership") for s in skills
            if s["slug"] not in have and not s.get("requires_all_previous"))
    award_membership_points(dog)
    return n


def award_membership_points(dog: dict) -> None:
    """Award the membership bonus once per person, while preserving the original dog-based ledger key."""
    with transaction.atomic():
        User.objects.select_for_update().filter(user_id=dog["owner_id"]).first()
        already_awarded = PointsEntry.objects.filter(owner_id=dog["owner_id"], source_key__startswith="membership:").exists()
        if not already_awarded:
            award(dog, f"membership:{dog['id']}", int(get_config().get("membership_points", 20)), "Joined as a member")
