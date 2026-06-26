from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Index, Integer, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class VehicleLookup(Base):
    __tablename__ = "vehicle_lookups"
    __table_args__ = (Index("vehicle_lookups_fetched_at_idx", "fetched_at"),)

    registration_normalised: Mapped[str] = mapped_column(
        Text,
        primary_key=True,
        comment="Registration number normalised to uppercase without spaces.",
    )
    make: Mapped[str | None] = mapped_column(Text, nullable=True, comment="Looked-up vehicle make.")
    model: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
        comment="Looked-up vehicle model.",
    )
    year: Mapped[int | None] = mapped_column(nullable=True, comment="Looked-up vehicle year.")
    fuel_type: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
        comment="Looked-up fuel type.",
    )
    raw_response: Mapped[dict[str, object]] = mapped_column(
        JSONB,
        nullable=False,
        comment="Raw DVLA response cached for reuse.",
    )
    fetched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        comment="Timestamp when the lookup was fetched.",
    )