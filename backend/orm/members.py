"""Members, dogs, uploaded files and the public waiting list."""
from datetime import date, datetime
from typing import Optional

from sqlalchemy import BigInteger, CheckConstraint, Date, ForeignKey, Index, Integer, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from orm.base import Base, UUIDStr, created_at, flag, ts, txt, uuid_pk


class User(Base):
    """One row per Clerk account. user_id is the Clerk user ID (natural key)."""
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("membership_status IN ('none','active','past_due','cancelled','expired')", name="membership_status"),
        Index("ix_users_env_created", "env", text("created_at DESC")),
    )

    user_id: Mapped[str] = mapped_column(Text, primary_key=True)
    email: Mapped[str] = txt()
    first_name: Mapped[str] = txt()
    last_name: Mapped[str] = txt()
    phone: Mapped[str] = txt()
    country: Mapped[str] = txt()
    role: Mapped[Optional[str]] = mapped_column(Text)
    env: Mapped[Optional[str]] = mapped_column(Text)  # "preview" | "live": which Clerk instance the account belongs to
    membership_status: Mapped[str] = txt("none")
    membership_renews_at: Mapped[Optional[datetime]] = ts()
    membership_cancels_at_period_end: Mapped[bool] = flag()
    stripe_customer_id: Mapped[Optional[str]] = mapped_column(Text)
    stripe_subscription_id: Mapped[Optional[str]] = mapped_column(Text, index=True)
    subscription_status: Mapped[Optional[str]] = mapped_column(Text)
    terms_version: Mapped[Optional[str]] = mapped_column(Text)
    terms_accepted_at: Mapped[Optional[datetime]] = ts()
    welcome_sent: Mapped[bool] = flag()
    pack_waiting_since: Mapped[Optional[str]] = mapped_column(Text)  # "YYYY-MM"
    pack_waiting_notified: Mapped[Optional[str]] = mapped_column(Text)  # "YYYY-MM"
    photo_path: Mapped[Optional[str]] = mapped_column(Text)
    deletion_requested_at: Mapped[Optional[datetime]] = ts()
    deletion_scheduled_for: Mapped[Optional[datetime]] = mapped_column(index=True)
    created_at: Mapped[datetime] = created_at()


class UserFavouriteSkill(Base):
    __tablename__ = "user_favourite_skills"

    user_id: Mapped[str] = mapped_column(ForeignKey("users.user_id", ondelete="CASCADE"), primary_key=True)
    skill_slug: Mapped[str] = mapped_column(ForeignKey("skills.slug", ondelete="CASCADE", onupdate="CASCADE"), primary_key=True)
    created_at: Mapped[datetime] = created_at()


class Dog(Base):
    __tablename__ = "dogs"
    __table_args__ = (Index("ix_dogs_owner_created", "owner_id", "created_at"),)

    id: Mapped[str] = uuid_pk()
    owner_id: Mapped[str] = mapped_column(ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    breed: Mapped[str] = txt()
    date_of_birth: Mapped[Optional[date]] = mapped_column(Date)
    photo_path: Mapped[Optional[str]] = mapped_column(Text)
    is_deleted: Mapped[bool] = flag()
    created_at: Mapped[datetime] = created_at()


class File(Base):
    """Member uploads (dog photos, training-log media, pod chat media). Rows outlive a purged member
    (owner set to NULL, purged=True) so the stored objects can still be found and removed."""
    __tablename__ = "files"

    id: Mapped[str] = uuid_pk()
    owner_id: Mapped[Optional[str]] = mapped_column(ForeignKey("users.user_id", ondelete="SET NULL"), index=True)
    dog_id: Mapped[Optional[str]] = mapped_column(ForeignKey("dogs.id", ondelete="SET NULL"), index=True)
    log_id: Mapped[Optional[str]] = mapped_column(ForeignKey("training_logs.id", ondelete="SET NULL"), index=True)
    pod_id: Mapped[Optional[str]] = mapped_column(ForeignKey("pods.id", ondelete="SET NULL"), index=True)
    storage_path: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    original_filename: Mapped[str] = txt()
    content_type: Mapped[str] = mapped_column(Text, nullable=False)
    size: Mapped[int] = mapped_column(BigInteger, nullable=False, server_default=text("0"))
    is_deleted: Mapped[bool] = flag()
    purged: Mapped[bool] = flag()
    created_at: Mapped[datetime] = created_at()


class WaitlistEntry(Base):
    __tablename__ = "waitlist"
    __table_args__ = (
        # one live entry per email (removed entries are kept for the record)
        Index("uq_waitlist_email_live", "email", unique=True, postgresql_where=text("NOT removed")),
    )

    id: Mapped[str] = uuid_pk()
    name: Mapped[str] = mapped_column(Text, nullable=False)
    email: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    postcode: Mapped[str] = txt()
    dogs: Mapped[str] = txt()
    interests: Mapped[str] = txt()
    removed: Mapped[bool] = flag()
    removed_at: Mapped[Optional[datetime]] = ts()
    welcome_sent_at: Mapped[Optional[datetime]] = ts()
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[Optional[datetime]] = ts()


class WaitlistAttempt(Base):
    """Rate-limit log for the public waiting-list form. Rows older than 24h are deleted on insert."""
    __tablename__ = "waitlist_attempts"

    __table_args__ = (Index("ix_waitlist_attempts_ip_at", "ip", "at"), Index("ix_waitlist_attempts_at", "at"))

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    ip: Mapped[str] = mapped_column(Text, nullable=False)
    at: Mapped[datetime] = created_at()


class DeletionLog(Base):
    __tablename__ = "deletion_log"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    purged_at: Mapped[datetime] = created_at()
    dogs: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))


__all__ = ["User", "UserFavouriteSkill", "Dog", "File", "WaitlistEntry", "WaitlistAttempt", "DeletionLog"]
