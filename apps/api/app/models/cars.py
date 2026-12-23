from __future__ import annotations

from datetime import date, datetime
from uuid import UUID

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, Index, Text, func, text
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Car(Base):
    __tablename__ = "cars"
    __table_args__ = (
        CheckConstraint(
            "year >= 1980 and year <= extract(year from now())::int + 1",
            name="cars_year_check",
        ),
        CheckConstraint("mileage >= 0", name="cars_mileage_check"),
        CheckConstraint(
            "fuel_type in ('petrol', 'diesel', 'hybrid', 'phev', 'ev')",
            name="cars_fuel_type_check",
        ),
        CheckConstraint(
            "transmission is null or transmission in "
            "('manual', 'automatic', 'dct', 'cvt', 'single_speed')",
            name="cars_transmission_check",
        ),
        CheckConstraint(
            "drivetrain is null or drivetrain in ('fwd', 'rwd', 'awd')",
            name="cars_drivetrain_check",
        ),
        Index("cars_user_id_idx", "user_id"),
    )

    id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
        comment="Primary key for the car record.",
    )
    user_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        comment="Owning user.",
    )
    make: Mapped[str] = mapped_column(Text, nullable=False, comment="Vehicle manufacturer.")
    model: Mapped[str] = mapped_column(Text, nullable=False, comment="Vehicle model.")
    year: Mapped[int] = mapped_column(comment="Vehicle model year.")
    mileage: Mapped[int | None] = mapped_column(
        nullable=True,
        comment="Current odometer reading in miles.",
    )
    annual_mileage_rate: Mapped[int | None] = mapped_column(
        nullable=True,
        comment=(
            "Estimated miles per year; populated by measured rate from odometer deltas "
            "(2a reproject fan-out)."
        ),
    )
    fuel_type: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        comment="Fuel type: petrol, diesel, hybrid, phev, or ev.",
    )
    transmission: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
        comment="Transmission: manual, automatic, dct, cvt, single_speed (optional).",
    )
    drivetrain: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
        comment="Drivetrain: fwd, rwd, awd (optional).",
    )
    last_service_date: Mapped[date | None] = mapped_column(
        Date,
        nullable=True,
        comment="Date of the last service.",
    )
    tyre_date: Mapped[date | None] = mapped_column(
        Date,
        nullable=True,
        comment="Date associated with tyre replacement or inspection.",
    )
    nct_mot_due: Mapped[date | None] = mapped_column(
        Date,
        nullable=True,
        comment="Next NCT or MOT due date.",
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