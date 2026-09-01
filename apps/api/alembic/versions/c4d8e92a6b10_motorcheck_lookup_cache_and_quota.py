"""add MotorCheck lookup cache and lifetime counters

Revision ID: c4d8e92a6b10
Revises: 7c1b9a2d5e30
Create Date: 2026-09-01 12:00:00.000000

"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "c4d8e92a6b10"
down_revision: str | None = "7c1b9a2d5e30"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_index("vehicle_lookups_fetched_at_idx", table_name="vehicle_lookups")
    op.drop_table("vehicle_lookups")
    op.create_table(
        "vehicle_lookups",
        sa.Column("id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("reg_normalised", sa.String(length=16), nullable=False),
        sa.Column("raw_response", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("fetched_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("requested_by_user_id", sa.UUID(), nullable=True),
        sa.ForeignKeyConstraint(["requested_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("reg_normalised"),
    )
    op.create_index("vehicle_lookups_reg_normalised_idx", "vehicle_lookups", ["reg_normalised"])
    op.create_index("vehicle_lookups_fetched_at_idx", "vehicle_lookups", ["fetched_at"])
    op.create_table(
        "vehicle_lookup_user_counters",
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id"),
    )
    op.create_table(
        "vehicle_lookup_global_counters",
        sa.Column("service", sa.String(length=40), nullable=False),
        sa.Column("count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.PrimaryKeyConstraint("service"),
    )


def downgrade() -> None:
    op.drop_table("vehicle_lookup_global_counters")
    op.drop_table("vehicle_lookup_user_counters")
    op.drop_index("vehicle_lookups_fetched_at_idx", table_name="vehicle_lookups")
    op.drop_index("vehicle_lookups_reg_normalised_idx", table_name="vehicle_lookups")
    op.drop_table("vehicle_lookups")
    op.create_table(
        "vehicle_lookups",
        sa.Column("registration_normalised", sa.Text(), nullable=False),
        sa.Column("make", sa.Text(), nullable=True),
        sa.Column("model", sa.Text(), nullable=True),
        sa.Column("year", sa.Integer(), nullable=True),
        sa.Column("fuel_type", sa.Text(), nullable=True),
        sa.Column("raw_response", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("fetched_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("registration_normalised"),
    )
    op.create_index("vehicle_lookups_fetched_at_idx", "vehicle_lookups", ["fetched_at"])