"""Training pods, packs (Find Your Pack), adventures/walks, reviews, reports, notifications and caches."""
from datetime import date, datetime
from typing import Any, Optional

from sqlalchemy import CheckConstraint, Date, Float, ForeignKey, Index, Integer, SmallInteger, Text, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from orm.base import Base, UUIDStr, created_at, flag, ts, txt, uuid_pk


# ---------- pods ----------
class Pod(Base):
    __tablename__ = "pods"
    __table_args__ = (Index("ix_pods_skill_start", "skill_slug", "start_date"),)

    id: Mapped[str] = uuid_pk()
    name: Mapped[str] = mapped_column(Text, nullable=False)
    objective: Mapped[str] = txt()
    category: Mapped[str] = mapped_column(Text, nullable=False)
    skill_slug: Mapped[Optional[str]] = mapped_column(ForeignKey("skills.slug", ondelete="SET NULL", onupdate="CASCADE"))
    start_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    duration_weeks: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    capacity: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    weekly_target_sessions: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    cancelled: Mapped[bool] = flag()
    cancel_reason: Mapped[str] = txt()
    auto_created: Mapped[bool] = flag()
    min_checked: Mapped[bool] = flag()  # housekeeping: minimum-members check done
    created_by: Mapped[str] = txt("system")  # admin user_id or "system"
    is_deleted: Mapped[bool] = flag()
    deleted_at: Mapped[Optional[datetime]] = ts()
    created_at: Mapped[datetime] = created_at()


class PodMember(Base):
    __tablename__ = "pod_members"
    __table_args__ = (
        UniqueConstraint("pod_id", "user_id"),
        Index("ix_pod_members_user_status", "user_id", "status"),
        Index("ix_pod_members_dog_status", "dog_id", "status"),
    )

    id: Mapped[str] = uuid_pk()
    pod_id: Mapped[str] = mapped_column(ForeignKey("pods.id", ondelete="CASCADE"), nullable=False)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False)
    dog_id: Mapped[str] = mapped_column(ForeignKey("dogs.id", ondelete="CASCADE"), nullable=False)
    status: Mapped[str] = txt("active")  # active | left | removed
    share_progress: Mapped[bool] = flag(True)
    completed_at: Mapped[Optional[datetime]] = ts()
    joined_at: Mapped[datetime] = created_at()
    left_at: Mapped[Optional[datetime]] = ts()
    left_reason: Mapped[str] = txt()


class PodCheckin(Base):
    __tablename__ = "pod_checkins"
    __table_args__ = (
        UniqueConstraint("pod_id", "user_id", "week"),
        CheckConstraint("confidence BETWEEN 1 AND 5", name="confidence"),
    )

    id: Mapped[str] = uuid_pk()
    pod_id: Mapped[str] = mapped_column(ForeignKey("pods.id", ondelete="CASCADE"), nullable=False)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False)
    dog_id: Mapped[str] = mapped_column(ForeignKey("dogs.id", ondelete="CASCADE"), nullable=False)
    week: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    sessions_done: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    confidence: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    note: Mapped[str] = txt()
    created_at: Mapped[datetime] = created_at()


class PodMessage(Base):
    __tablename__ = "pod_messages"
    __table_args__ = (Index("ix_pod_messages_pod_created", "pod_id", "is_deleted", text("created_at DESC")),)

    id: Mapped[str] = uuid_pk()
    pod_id: Mapped[str] = mapped_column(ForeignKey("pods.id", ondelete="CASCADE"), nullable=False)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False)
    text: Mapped[str] = txt()
    media_id: Mapped[Optional[str]] = mapped_column(ForeignKey("files.id", ondelete="SET NULL"))
    media_type: Mapped[Optional[str]] = mapped_column(Text)
    is_deleted: Mapped[bool] = flag()
    created_at: Mapped[datetime] = created_at()


# ---------- moderation + notifications ----------
class Report(Base):
    """A member's report on a pod or pack chat message. target_id/pod_id point at either table (kind says which)."""
    __tablename__ = "reports"
    __table_args__ = (
        Index("ix_reports_created", text("created_at DESC")),
        CheckConstraint("kind IN ('pod_message','pack_message')", name="kind"),
        CheckConstraint("status IN ('open','dismissed','removed')", name="status"),
    )

    id: Mapped[str] = uuid_pk()
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    target_id: Mapped[str] = mapped_column(UUIDStr, nullable=False)
    pod_id: Mapped[str] = mapped_column(UUIDStr, nullable=False)  # pod id or pack id
    reporter_id: Mapped[str] = mapped_column(ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = txt("open")
    created_at: Mapped[datetime] = created_at()


class Notification(Base):
    __tablename__ = "notifications"
    __table_args__ = (Index("ix_notifications_user_created", "user_id", text("created_at DESC")),)

    id: Mapped[str] = uuid_pk()
    user_id: Mapped[str] = mapped_column(ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    link: Mapped[str] = txt()
    read: Mapped[bool] = flag()
    created_at: Mapped[datetime] = created_at()


# ---------- adventures (Explore walks) ----------
class Adventure(Base):
    __tablename__ = "adventures"
    __table_args__ = (CheckConstraint("difficulty IN ('easy','moderate','challenging')", name="difficulty"),)

    id: Mapped[str] = uuid_pk()
    seed_key: Mapped[Optional[str]] = mapped_column(Text, unique=True)  # starter walks: inserted once by this key
    title: Mapped[str] = mapped_column(Text, nullable=False)
    area: Mapped[str] = txt()
    terrain: Mapped[str] = txt()
    difficulty: Mapped[str] = txt("moderate")
    distance_km: Mapped[float] = mapped_column(Float, nullable=False, server_default=text("0"))
    duration_hours: Mapped[float] = mapped_column(Float, nullable=False, server_default=text("0"))
    dog_suitability: Mapped[str] = txt()
    description: Mapped[str] = txt()
    map_url: Mapped[str] = txt()
    image_file_id: Mapped[Optional[str]] = mapped_column(ForeignKey("admin_files.id", ondelete="SET NULL"))
    active: Mapped[bool] = flag(True)
    lat: Mapped[Optional[float]] = mapped_column(Float)
    lng: Mapped[Optional[float]] = mapped_column(Float)
    route: Mapped[list[list[float]]] = mapped_column(JSONB, nullable=False, server_default=text("'[]'::jsonb"))  # [[lat, lng], ...]
    is_deleted: Mapped[bool] = flag()
    created_at: Mapped[datetime] = created_at()


class AdventureFavourite(Base):
    __tablename__ = "adventure_favourites"

    user_id: Mapped[str] = mapped_column(ForeignKey("users.user_id", ondelete="CASCADE"), primary_key=True)
    adventure_id: Mapped[str] = mapped_column(ForeignKey("adventures.id", ondelete="CASCADE"), primary_key=True)
    created_at: Mapped[datetime] = created_at()


class AdventureReview(Base):
    __tablename__ = "adventure_reviews"
    __table_args__ = (
        UniqueConstraint("adventure_id", "user_id"),
        Index("ix_adventure_reviews_status_updated", "status", text("updated_at DESC")),
        CheckConstraint("rating BETWEEN 1 AND 5", name="rating"),
        CheckConstraint("status IN ('pending','approved','rejected')", name="status"),
    )

    id: Mapped[str] = uuid_pk()
    adventure_id: Mapped[str] = mapped_column(ForeignKey("adventures.id", ondelete="CASCADE"), nullable=False)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False, index=True)
    dog_id: Mapped[Optional[str]] = mapped_column(ForeignKey("dogs.id", ondelete="SET NULL"))
    rating: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    text: Mapped[str] = txt()
    tip: Mapped[str] = txt()
    status: Mapped[str] = txt("pending")
    admin_note: Mapped[str] = txt()
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[Optional[datetime]] = ts()


# ---------- packs (Find Your Pack) ----------
class PackProfile(Base):
    __tablename__ = "pack_profiles"
    __table_args__ = (CheckConstraint("temperament IN ('calm','some_reactivity','reactive')", name="temperament"),)

    user_id: Mapped[str] = mapped_column(ForeignKey("users.user_id", ondelete="CASCADE"), primary_key=True)
    opted_in: Mapped[bool] = flag()
    postcode: Mapped[str] = txt()
    availability: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False, server_default=text("'{}'"))
    interests: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False, server_default=text("'{}'"))
    temperament: Mapped[str] = txt("calm")
    good_with_dogs: Mapped[bool] = flag(True)
    behaviour_notes: Mapped[str] = txt()
    share_behaviour: Mapped[bool] = flag()
    bio: Mapped[str] = txt()
    updated_at: Mapped[Optional[datetime]] = ts()


class Pack(Base):
    __tablename__ = "packs"
    __table_args__ = (
        Index("ix_packs_month_status", "month", "status"),
        CheckConstraint("status IN ('draft','approved','rejected','superseded')", name="status"),
    )

    id: Mapped[str] = uuid_pk()
    name: Mapped[str] = mapped_column(Text, nullable=False)
    month: Mapped[str] = mapped_column(Text, nullable=False)  # "YYYY-MM"
    status: Mapped[str] = txt("draft")
    reasons: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False, server_default=text("'{}'"))
    # computed meeting point cache {kind, name, lat, lng, adventure_id, max_km}; sig = member set it was computed for
    meeting_point: Mapped[Optional[dict[str, Any]]] = mapped_column(JSONB)
    meeting_point_sig: Mapped[Optional[str]] = mapped_column(Text)
    decided_at: Mapped[Optional[datetime]] = ts()
    decided_by: Mapped[Optional[str]] = mapped_column(ForeignKey("users.user_id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = created_at()


class PackMember(Base):
    """Replaces packs.member_ids. position keeps the original member order."""
    __tablename__ = "pack_members"

    pack_id: Mapped[str] = mapped_column(ForeignKey("packs.id", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.user_id", ondelete="CASCADE"), primary_key=True, index=True)
    position: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default=text("0"))
    added_at: Mapped[datetime] = created_at()


class PackMessage(Base):
    __tablename__ = "pack_messages"
    __table_args__ = (Index("ix_pack_messages_pack_created", "pack_id", "is_deleted", text("created_at DESC")),)

    id: Mapped[str] = uuid_pk()
    pack_id: Mapped[str] = mapped_column(ForeignKey("packs.id", ondelete="CASCADE"), nullable=False)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False)
    text: Mapped[str] = txt()
    walk_title: Mapped[str] = txt()
    is_deleted: Mapped[bool] = flag()
    created_at: Mapped[datetime] = created_at()


class PackMessagePhoto(Base):
    __tablename__ = "pack_message_photos"

    id: Mapped[str] = uuid_pk()
    message_id: Mapped[str] = mapped_column(ForeignKey("pack_messages.id", ondelete="CASCADE"), nullable=False, index=True)
    path: Mapped[str] = mapped_column(Text, nullable=False)
    content_type: Mapped[str] = mapped_column(Text, nullable=False)
    position: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default=text("0"))


class PackWalk(Base):
    __tablename__ = "pack_walks"
    __table_args__ = (Index("ix_pack_walks_pack_start", "pack_id", "start_at"),)

    id: Mapped[str] = uuid_pk()
    pack_id: Mapped[str] = mapped_column(ForeignKey("packs.id", ondelete="CASCADE"), nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    start_at: Mapped[datetime] = ts(nullable=False)
    meeting_point: Mapped[str] = txt()
    # FK to adventures.id returns in stage 6 (Explore adventures are still in MongoDB) — see alembic 0004
    adventure_id: Mapped[Optional[str]] = mapped_column(UUIDStr)
    note: Mapped[str] = txt()
    created_by: Mapped[str] = mapped_column(ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False)
    cancelled: Mapped[bool] = flag()
    created_at: Mapped[datetime] = created_at()


class PackWalkResponse(Base):
    """Replaces pack_walks.responses {user_id: in|maybe|out}."""
    __tablename__ = "pack_walk_responses"
    __table_args__ = (CheckConstraint("response IN ('in','maybe','out')", name="response"),)

    walk_id: Mapped[str] = mapped_column(ForeignKey("pack_walks.id", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.user_id", ondelete="CASCADE"), primary_key=True)
    response: Mapped[str] = mapped_column(Text, nullable=False)
    updated_at: Mapped[datetime] = created_at()


# ---------- caches ----------
class GeoCache(Base):
    """Postcode / place-name lookups. lat/lng NULL = looked up, not found (negative cache)."""
    __tablename__ = "geo_cache"

    q: Mapped[str] = mapped_column(Text, primary_key=True)
    name: Mapped[str] = txt()
    lat: Mapped[Optional[float]] = mapped_column(Float)
    lng: Mapped[Optional[float]] = mapped_column(Float)
    updated_at: Mapped[datetime] = created_at()


class WeatherCache(Base):
    __tablename__ = "weather_cache"

    key: Mapped[str] = mapped_column(Text, primary_key=True)
    data: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)  # forecast payload from the weather API
    fetched_at: Mapped[datetime] = created_at()


__all__ = ["Pod", "PodMember", "PodCheckin", "PodMessage", "Report", "Notification", "Adventure", "AdventureFavourite",
           "AdventureReview", "PackProfile", "Pack", "PackMember", "PackMessage", "PackMessagePhoto", "PackWalk",
           "PackWalkResponse", "GeoCache", "WeatherCache"]
