"""initial schema

Revision ID: 0001_initial
Revises:
Create Date: 2026-06-20 00:00:00

"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0001_initial"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("create extension if not exists pgcrypto")

    op.execute(
        """
        create or replace function set_updated_at()
        returns trigger language plpgsql as $$
        begin
          new.updated_at = now();
          return new;
        end;
        $$;
        """
    )

    op.create_table(
        "users",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("email", sa.Text(), nullable=False, unique=True),
        sa.Column("password_hash", sa.Text(), nullable=False),
        sa.Column("tier", sa.Text(), nullable=False, server_default=sa.text("'free'")),
        sa.Column("expo_push_token", sa.Text(), nullable=True),
        sa.Column("quota_month", sa.Text(), nullable=True),
        sa.Column(
            "diagnoses_this_month",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint("tier in ('free', 'pro')", name="users_tier_check"),
    )
    op.execute(
        "create trigger users_updated_at before update on users "
        "for each row execute function set_updated_at()"
    )

    op.create_table(
        "cars",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("make", sa.Text(), nullable=False),
        sa.Column("model", sa.Text(), nullable=False),
        sa.Column("year", sa.Integer(), nullable=False),
        sa.Column("mileage", sa.Integer(), nullable=True),
        sa.Column("fuel_type", sa.Text(), nullable=False),
        sa.Column("last_service_date", sa.Date(), nullable=True),
        sa.Column("tyre_date", sa.Date(), nullable=True),
        sa.Column("nct_mot_due", sa.Date(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "year >= 1980 and year <= extract(year from now())::int + 1",
            name="cars_year_check",
        ),
        sa.CheckConstraint("mileage >= 0", name="cars_mileage_check"),
        sa.CheckConstraint(
            "fuel_type in ('petrol', 'diesel', 'hybrid', 'phev', 'ev')",
            name="cars_fuel_type_check",
        ),
    )
    op.create_index("cars_user_id_idx", "cars", ["user_id"])
    op.execute(
        "create trigger cars_updated_at before update on cars "
        "for each row execute function set_updated_at()"
    )

    op.create_table(
        "vehicle_lookups",
        sa.Column("registration_normalised", sa.Text(), primary_key=True),
        sa.Column("make", sa.Text(), nullable=True),
        sa.Column("model", sa.Text(), nullable=True),
        sa.Column("year", sa.Integer(), nullable=True),
        sa.Column("fuel_type", sa.Text(), nullable=True),
        sa.Column("raw_response", postgresql.JSONB(), nullable=False),
        sa.Column(
            "fetched_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index(
        "vehicle_lookups_fetched_at_idx", "vehicle_lookups", ["fetched_at"]
    )


def downgrade() -> None:
    op.drop_index("vehicle_lookups_fetched_at_idx", table_name="vehicle_lookups")
    op.drop_table("vehicle_lookups")
    op.execute("drop trigger if exists cars_updated_at on cars")
    op.drop_index("cars_user_id_idx", table_name="cars")
    op.drop_table("cars")
    op.execute("drop trigger if exists users_updated_at on users")
    op.drop_table("users")
    op.execute("drop function if exists set_updated_at()")
