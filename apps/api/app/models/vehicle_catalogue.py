from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Index,
    Integer,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class VehicleCatalogueEntry(Base):
    __tablename__ = "vehicle_catalogue"
    __table_args__ = (
        UniqueConstraint("make", "model", name="vehicle_catalogue_make_model_key"),
        Index("vehicle_catalogue_make_idx", "make"),
        CheckConstraint(
            "body_type is null or body_type in "
            "('hatchback','saloon','estate','suv','coupe','convertible','mpv','pickup','van','roadster')",
            name="vehicle_catalogue_body_type_check",
        ),
        CheckConstraint(
            "vehicle_category is null or vehicle_category in "
            "('passenger_car','light_commercial_vehicle','pickup')",
            name="vehicle_catalogue_vehicle_category_check",
        ),
        CheckConstraint(
            "fuel_types <@ ARRAY['petrol','diesel','hybrid','phev','ev','hydrogen']::text[]",
            name="vehicle_catalogue_fuel_types_check",
        ),
        CheckConstraint(
            "transmission_options <@ "
            "ARRAY['manual','automatic','dct','cvt','single_speed']::text[]",
            name="vehicle_catalogue_transmissions_check",
        ),
        CheckConstraint(
            "drivetrain_options <@ ARRAY['fwd','rwd','awd']::text[]",
            name="vehicle_catalogue_drivetrains_check",
        ),
        CheckConstraint(
            "production_start_year is null "
            "or (production_start_year >= 1900 and production_start_year <= 2100)",
            name="vehicle_catalogue_production_start_year_check",
        ),
        CheckConstraint(
            "production_end_year is null "
            "or (production_end_year >= 1900 and production_end_year <= 2100)",
            name="vehicle_catalogue_production_end_year_check",
        ),
        CheckConstraint(
            "production_end_year is null or production_start_year is null "
            "or production_end_year >= production_start_year",
            name="vehicle_catalogue_production_year_order_check",
        ),
    )

    id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
        comment="Primary key.",
    )
    make: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        comment="Vehicle manufacturer (official name).",
    )
    model: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        comment="Vehicle model name.",
    )
    body_type: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
        comment=(
            "Body style (hatchback, saloon, estate, suv, coupe, convertible, mpv, pickup, van, "
            "roadster)."
        ),
    )
    vehicle_category: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
        comment="Broad regulatory category: passenger_car, light_commercial_vehicle, pickup.",
    )
    fuel_types: Mapped[list[str]] = mapped_column(
        ARRAY(Text),
        nullable=False,
        server_default=text("'{}'::text[]"),
        comment="Fuel options offered across this model's variants.",
    )
    transmission_options: Mapped[list[str]] = mapped_column(
        ARRAY(Text),
        nullable=False,
        server_default=text("'{}'::text[]"),
        comment="Transmission options offered across this model's variants.",
    )
    drivetrain_options: Mapped[list[str]] = mapped_column(
        ARRAY(Text),
        nullable=False,
        server_default=text("'{}'::text[]"),
        comment="Drivetrain options offered across this model's variants.",
    )
    production_start_year: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
        comment="First model year the nameplate was sold (any generation).",
    )
    production_end_year: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
        comment="Last model year sold; null means currently in production.",
    )
    country_of_origin: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
        comment="Country where the manufacturer is headquartered.",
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
