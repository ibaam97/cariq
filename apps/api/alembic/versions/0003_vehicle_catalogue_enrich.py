"""vehicle catalogue enrichment

Revision ID: 0003_vehicle_catalogue_enrich
Revises: 0002_vehicle_catalogue
Create Date: 2026-06-20 00:00:02

"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0003_vehicle_catalogue_enrich"
down_revision: str | None = "0002_vehicle_catalogue"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "vehicle_catalogue",
        sa.Column(
            "body_type",
            sa.Text(),
            nullable=True,
            comment="Body style (hatchback, saloon, estate, suv, coupe, convertible, mpv, pickup, van, roadster).",
        ),
    )
    op.add_column(
        "vehicle_catalogue",
        sa.Column(
            "vehicle_category",
            sa.Text(),
            nullable=True,
            comment="Broad regulatory category: passenger_car, light_commercial_vehicle, pickup.",
        ),
    )
    op.add_column(
        "vehicle_catalogue",
        sa.Column(
            "fuel_types",
            postgresql.ARRAY(sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::text[]"),
            comment="Fuel options offered across this model's variants.",
        ),
    )
    op.add_column(
        "vehicle_catalogue",
        sa.Column(
            "transmission_options",
            postgresql.ARRAY(sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::text[]"),
            comment="Transmission options offered across this model's variants.",
        ),
    )
    op.add_column(
        "vehicle_catalogue",
        sa.Column(
            "drivetrain_options",
            postgresql.ARRAY(sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::text[]"),
            comment="Drivetrain options offered across this model's variants.",
        ),
    )
    op.add_column(
        "vehicle_catalogue",
        sa.Column(
            "production_start_year",
            sa.Integer(),
            nullable=True,
            comment="First model year the nameplate was sold (any generation).",
        ),
    )
    op.add_column(
        "vehicle_catalogue",
        sa.Column(
            "production_end_year",
            sa.Integer(),
            nullable=True,
            comment="Last model year sold; null means currently in production.",
        ),
    )
    op.add_column(
        "vehicle_catalogue",
        sa.Column(
            "country_of_origin",
            sa.Text(),
            nullable=True,
            comment="Country where the manufacturer is headquartered.",
        ),
    )
    op.add_column(
        "vehicle_catalogue",
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
            comment="Row update timestamp.",
        ),
    )
    op.execute(
        "create trigger vehicle_catalogue_updated_at before update on vehicle_catalogue "
        "for each row execute function set_updated_at()"
    )

    op.create_check_constraint(
        "vehicle_catalogue_body_type_check",
        "vehicle_catalogue",
        "body_type is null or body_type in "
        "('hatchback','saloon','estate','suv','coupe','convertible','mpv','pickup','van','roadster')",
    )
    op.create_check_constraint(
        "vehicle_catalogue_vehicle_category_check",
        "vehicle_catalogue",
        "vehicle_category is null or vehicle_category in "
        "('passenger_car','light_commercial_vehicle','pickup')",
    )
    op.create_check_constraint(
        "vehicle_catalogue_fuel_types_check",
        "vehicle_catalogue",
        "fuel_types <@ ARRAY['petrol','diesel','hybrid','phev','ev','hydrogen']::text[]",
    )
    op.create_check_constraint(
        "vehicle_catalogue_transmissions_check",
        "vehicle_catalogue",
        "transmission_options <@ ARRAY['manual','automatic','dct','cvt','single_speed']::text[]",
    )
    op.create_check_constraint(
        "vehicle_catalogue_drivetrains_check",
        "vehicle_catalogue",
        "drivetrain_options <@ ARRAY['fwd','rwd','awd']::text[]",
    )
    op.create_check_constraint(
        "vehicle_catalogue_production_start_year_check",
        "vehicle_catalogue",
        "production_start_year is null "
        "or (production_start_year >= 1900 and production_start_year <= 2100)",
    )
    op.create_check_constraint(
        "vehicle_catalogue_production_end_year_check",
        "vehicle_catalogue",
        "production_end_year is null "
        "or (production_end_year >= 1900 and production_end_year <= 2100)",
    )
    op.create_check_constraint(
        "vehicle_catalogue_production_year_order_check",
        "vehicle_catalogue",
        "production_end_year is null or production_start_year is null "
        "or production_end_year >= production_start_year",
    )


def downgrade() -> None:
    op.drop_constraint("vehicle_catalogue_production_year_order_check", "vehicle_catalogue")
    op.drop_constraint("vehicle_catalogue_production_end_year_check", "vehicle_catalogue")
    op.drop_constraint("vehicle_catalogue_production_start_year_check", "vehicle_catalogue")
    op.drop_constraint("vehicle_catalogue_drivetrains_check", "vehicle_catalogue")
    op.drop_constraint("vehicle_catalogue_transmissions_check", "vehicle_catalogue")
    op.drop_constraint("vehicle_catalogue_fuel_types_check", "vehicle_catalogue")
    op.drop_constraint("vehicle_catalogue_vehicle_category_check", "vehicle_catalogue")
    op.drop_constraint("vehicle_catalogue_body_type_check", "vehicle_catalogue")

    op.execute("drop trigger if exists vehicle_catalogue_updated_at on vehicle_catalogue")

    op.drop_column("vehicle_catalogue", "updated_at")
    op.drop_column("vehicle_catalogue", "country_of_origin")
    op.drop_column("vehicle_catalogue", "production_end_year")
    op.drop_column("vehicle_catalogue", "production_start_year")
    op.drop_column("vehicle_catalogue", "drivetrain_options")
    op.drop_column("vehicle_catalogue", "transmission_options")
    op.drop_column("vehicle_catalogue", "fuel_types")
    op.drop_column("vehicle_catalogue", "vehicle_category")
    op.drop_column("vehicle_catalogue", "body_type")
