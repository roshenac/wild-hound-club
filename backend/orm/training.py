"""Skills catalogue, levels/progress, training logs, points, achievements and rewards."""
from datetime import date, datetime
from typing import Any, Optional

from sqlalchemy import CheckConstraint, Date, ForeignKey, Index, Integer, SmallInteger, Text, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from orm.base import Base, UUIDStr, created_at, flag, ts, txt, uuid_pk


class Skill(Base):
    __tablename__ = "skills"
    __table_args__ = (Index("ix_skills_active_order", "active", "order"),)

    slug: Mapped[str] = mapped_column(Text, primary_key=True)
    order: Mapped[int] = mapped_column(Integer, nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str] = txt()
    default_unlocked: Mapped[bool] = flag()
    requires_all_previous: Mapped[bool] = flag()
    active: Mapped[bool] = flag(True)
    # Level content (number, title, points, optional, objectives, instructions, exercises[], guidance) — admin-edited rich content.
    stages: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False, server_default=text("'[]'::jsonb"))
    created_at: Mapped[datetime] = created_at()


class Milestone(Base):
    __tablename__ = "milestones"
    __table_args__ = (CheckConstraint("kind IN ('rank','special')", name="kind"),)

    key: Mapped[str] = mapped_column(Text, primary_key=True)
    order: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    threshold: Mapped[Optional[int]] = mapped_column(Integer)
    reward: Mapped[str] = txt()
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    active: Mapped[bool] = flag(True)
    created_at: Mapped[datetime] = created_at()


class AppConfig(Base):
    """Key/value settings ("main" holds prices, points rules, signup switch, last pack run...)."""
    __tablename__ = "app_config"

    key: Mapped[str] = mapped_column(Text, primary_key=True)
    value: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    updated_at: Mapped[Optional[datetime]] = ts()


class SkillUnlock(Base):
    __tablename__ = "skill_unlocks"
    __table_args__ = (UniqueConstraint("dog_id", "skill_slug"),)

    id: Mapped[str] = uuid_pk()
    dog_id: Mapped[str] = mapped_column(ForeignKey("dogs.id", ondelete="CASCADE"), nullable=False)
    owner_id: Mapped[str] = mapped_column(ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False, index=True)
    skill_slug: Mapped[str] = mapped_column(ForeignKey("skills.slug", ondelete="CASCADE", onupdate="CASCADE"), nullable=False)
    source: Mapped[str] = txt()  # default | membership | purchase | walk | admin
    granted_by: Mapped[Optional[str]] = mapped_column(ForeignKey("users.user_id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = created_at()


class StageProgress(Base):
    __tablename__ = "stage_progress"
    __table_args__ = (
        UniqueConstraint("dog_id", "skill_slug", "stage"),
        Index("ix_stage_progress_stage_status", "stage", "status"),
        CheckConstraint("status IN ('available','in_progress','pending_approval','completed')", name="status"),
    )

    id: Mapped[str] = uuid_pk()
    dog_id: Mapped[str] = mapped_column(ForeignKey("dogs.id", ondelete="CASCADE"), nullable=False)
    owner_id: Mapped[str] = mapped_column(ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False)
    skill_slug: Mapped[str] = mapped_column(ForeignKey("skills.slug", ondelete="CASCADE", onupdate="CASCADE"), nullable=False)
    stage: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    status: Mapped[str] = txt("available")
    checked: Mapped[list[int]] = mapped_column(ARRAY(SmallInteger), nullable=False, server_default=text("'{}'"))
    feedback: Mapped[str] = txt()
    submitted_at: Mapped[Optional[datetime]] = ts()
    completed_at: Mapped[Optional[datetime]] = ts()
    approved_by: Mapped[Optional[str]] = mapped_column(ForeignKey("users.user_id", ondelete="SET NULL"))
    updated_at: Mapped[Optional[datetime]] = ts()


class SkillPass(Base):
    __tablename__ = "skill_passes"
    __table_args__ = (UniqueConstraint("dog_id", "skill_slug"),)

    id: Mapped[str] = uuid_pk()
    dog_id: Mapped[str] = mapped_column(ForeignKey("dogs.id", ondelete="CASCADE"), nullable=False)
    skill_slug: Mapped[str] = mapped_column(ForeignKey("skills.slug", ondelete="CASCADE", onupdate="CASCADE"), nullable=False)
    source: Mapped[str] = txt()  # mastery_approval | assessment | admin
    created_at: Mapped[datetime] = created_at()


class TrainingLog(Base):
    """A practice session. Media are rows in `files` with log_id set."""
    __tablename__ = "training_logs"
    __table_args__ = (
        Index("ix_training_logs_owner_date", "owner_id", text("date DESC")),
        Index("ix_training_logs_pod_owner", "pod_id", "owner_id"),
        Index("ix_training_logs_dog_date", "dog_id", "date"),
        CheckConstraint("outcome IN ('great','good','tough')", name="outcome"),
        CheckConstraint("duration_min BETWEEN 1 AND 600", name="duration"),
    )

    id: Mapped[str] = uuid_pk()
    owner_id: Mapped[str] = mapped_column(ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False)
    dog_id: Mapped[str] = mapped_column(ForeignKey("dogs.id", ondelete="CASCADE"), nullable=False)
    # FK to pods.id is re-added in stage 4 (pod sessions carry MongoDB pod ids until then) — see alembic 0002
    pod_id: Mapped[Optional[str]] = mapped_column(UUIDStr)
    skill_slug: Mapped[Optional[str]] = mapped_column(ForeignKey("skills.slug", ondelete="SET NULL", onupdate="CASCADE"))
    stage: Mapped[Optional[int]] = mapped_column(SmallInteger)
    owner_name: Mapped[str] = txt()  # display snapshot
    dog_name: Mapped[str] = txt()  # display snapshot
    date: Mapped[date] = mapped_column(Date, nullable=False)
    duration_min: Mapped[int] = mapped_column(Integer, nullable=False)
    outcome: Mapped[str] = mapped_column(Text, nullable=False)
    location: Mapped[str] = txt()
    notes: Mapped[str] = txt()
    is_deleted: Mapped[bool] = flag()
    created_at: Mapped[datetime] = created_at()


class PointsEntry(Base):
    """Points ledger. source_key is the idempotency key for every award (e.g. "unlock:<dog>:<skill>")."""
    __tablename__ = "points_ledger"
    __table_args__ = (Index("ix_points_ledger_dog_created", "dog_id", text("created_at DESC")),)

    id: Mapped[str] = uuid_pk()
    source_key: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    dog_id: Mapped[str] = mapped_column(ForeignKey("dogs.id", ondelete="CASCADE"), nullable=False)
    owner_id: Mapped[str] = mapped_column(ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False)
    points: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[str] = txt()
    created_at: Mapped[datetime] = created_at()


class Achievement(Base):
    __tablename__ = "achievements"

    id: Mapped[str] = uuid_pk()
    key: Mapped[str] = mapped_column(Text, nullable=False, unique=True)  # idempotency key, e.g. "skill-master:<dog>:<skill>"
    badge: Mapped[str] = mapped_column(Text, nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    detail: Mapped[str] = txt()
    user_id: Mapped[str] = mapped_column(ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False, index=True)
    dog_id: Mapped[Optional[str]] = mapped_column(ForeignKey("dogs.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = created_at()


class RewardClaim(Base):
    __tablename__ = "reward_claims"
    __table_args__ = (
        UniqueConstraint("dog_id", "milestone_key"),
        Index("ix_reward_claims_created", text("created_at DESC")),
    )

    id: Mapped[str] = uuid_pk()
    dog_id: Mapped[str] = mapped_column(ForeignKey("dogs.id", ondelete="CASCADE"), nullable=False)
    owner_id: Mapped[str] = mapped_column(ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False, index=True)
    milestone_key: Mapped[str] = mapped_column(ForeignKey("milestones.key", ondelete="RESTRICT", onupdate="CASCADE"), nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    reward: Mapped[str] = txt()
    physical: Mapped[bool] = flag()
    # UK postal address snapshot {name, line1, line2, city, postcode} for physical rewards
    address: Mapped[Optional[dict[str, Any]]] = mapped_column(JSONB)
    status: Mapped[str] = txt("requested")
    note: Mapped[str] = txt()
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[Optional[datetime]] = ts()


__all__ = ["Skill", "Milestone", "AppConfig", "SkillUnlock", "StageProgress", "SkillPass", "TrainingLog",
           "PointsEntry", "Achievement", "RewardClaim"]
