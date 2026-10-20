from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class VehicleLookup(Base):
    __tablename__ = "vehicle_lookups"
    __table_args__ = (
        Index("vehicle_lookups_reg_normalised_idx", "reg_normalised"),
        Index("vehicle_lookups_fetched_at_idx", "fetched_at"),
    )

    id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    reg_normalised: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        unique=True,
        comment="Registration number normalized to uppercase without spaces or hyphens.",
    )
    raw_response: Mapped[dict[str, object]] = mapped_column(
        JSONB,
        nullable=False,
        comment="Raw MotorCheck payload cached by registration.",
    )
    fetched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        comment="Timestamp when the lookup was fetched.",
    )
    requested_by_user_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        comment="User that caused the outbound lookup, if retained.",
    )


class VehicleLookupUserCounter(Base):
    __tablename__ = "vehicle_lookup_user_counters"

    user_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
    )
    count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        server_default=text("0"),
    )

class VehicleLookupGlobalCounter(Base):
    __tablename__ = "vehicle_lookup_global_counters"

    service: Mapped[str] = mapped_column(String(40), primary_key=True)
    count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        server_default=text("0"),
    )
