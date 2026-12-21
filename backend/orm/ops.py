"""Site content, admin file library, contact messages and the Trail-Ready guide tools."""
from datetime import datetime
from typing import Any, Optional

from sqlalchemy import BigInteger, ForeignKey, Index, Text, text
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from orm.base import Base, created_at, flag, ts, txt, uuid_pk


class SiteContent(Base):
    """Admin-editable page content, e.g. key="about" -> {"sections": [...]}."""
    __tablename__ = "site_content"

    key: Mapped[str] = mapped_column(Text, primary_key=True)
    data: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    updated_at: Mapped[Optional[datetime]] = ts()


class AdminFile(Base):
    __tablename__ = "admin_files"
    __table_args__ = (Index("ix_admin_files_deleted_created", "is_deleted", text("created_at DESC")),)

    id: Mapped[str] = uuid_pk()
    name: Mapped[str] = mapped_column(Text, nullable=False)
    content_type: Mapped[str] = mapped_column(Text, nullable=False)
    size: Mapped[int] = mapped_column(BigInteger, nullable=False, server_default=text("0"))
    storage_path: Mapped[str] = mapped_column(Text, nullable=False)
    is_deleted: Mapped[bool] = flag()
    uploaded_by: Mapped[Optional[str]] = mapped_column(ForeignKey("users.user_id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = created_at()


class ContactMessage(Base):
    __tablename__ = "contact_messages"
    __table_args__ = (Index("ix_contact_messages_user_created", "user_id", "created_at"),)

    id: Mapped[str] = uuid_pk()
    user_id: Mapped[Optional[str]] = mapped_column(ForeignKey("users.user_id", ondelete="CASCADE"))
    account_email: Mapped[str] = txt()
    name: Mapped[str] = mapped_column(Text, nullable=False)
    email: Mapped[str] = mapped_column(Text, nullable=False)
    topic: Mapped[str] = txt("general")
    message: Mapped[str] = mapped_column(Text, nullable=False)
    sent: Mapped[bool] = flag()
    created_at: Mapped[datetime] = created_at()


class EmergencyPlan(Base):
    __tablename__ = "emergency_plans"

    user_id: Mapped[str] = mapped_column(ForeignKey("users.user_id", ondelete="CASCADE"), primary_key=True)
    vet_name: Mapped[str] = txt()
    vet_phone: Mapped[str] = txt()
    ice_name: Mapped[str] = txt()
    ice_phone: Mapped[str] = txt()
    route: Mapped[str] = txt()
    parking: Mapped[str] = txt()
    grid_ref: Mapped[str] = txt()
    dog_notes: Mapped[str] = txt()
    finish_time: Mapped[str] = txt()
    updated_at: Mapped[Optional[datetime]] = ts()


class MedicalCard(Base):
    __tablename__ = "medical_cards"

    dog_id: Mapped[str] = mapped_column(ForeignKey("dogs.id", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False, index=True)
    microchip: Mapped[str] = txt()
    owner_phone: Mapped[str] = txt()
    insurer: Mapped[str] = txt()
    policy_no: Mapped[str] = txt()
    allergies: Mapped[str] = txt()
    medication: Mapped[str] = txt()
    conditions: Mapped[str] = txt()
    updated_at: Mapped[Optional[datetime]] = ts()


class PackingChecklist(Base):
    __tablename__ = "packing_checklists"

    user_id: Mapped[str] = mapped_column(ForeignKey("users.user_id", ondelete="CASCADE"), primary_key=True)
    checked: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False, server_default=text("'{}'"))
    updated_at: Mapped[Optional[datetime]] = ts()


__all__ = ["SiteContent", "AdminFile", "ContactMessage", "EmergencyPlan", "MedicalCard", "PackingChecklist"]
