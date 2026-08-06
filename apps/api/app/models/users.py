from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, Integer, Text, func, text
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("tier in ('free', 'pro')", name="users_tier_check"),
        CheckConstraint("country in ('GB', 'IE')", name="users_country_check"),
    )

    id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
        comment="Primary key.",
    )
    email: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        unique=True,
        comment="User email address. Lowercased on write.",
    )
    country: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        comment="Two-letter country code: GB or IE.",
    )
    password_hash: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        comment="bcrypt password hash.",
    )
    tier: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        server_default=text("'free'"),
        comment="Subscription tier: free or pro.",
    )
    expo_push_token: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
        comment="Expo push notification token, refreshed on app open.",
    )
    quota_month: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
        comment="YYYY-MM string; resets quota counter when month changes.",
    )
    diagnoses_this_month: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        server_default=text("0"),
        comment="Diagnoses used in the current quota_month.",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        comment="Row creation timestamp.",
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        comment="Row update timestamp.",
    )
