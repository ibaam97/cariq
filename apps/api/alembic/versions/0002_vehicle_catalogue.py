"""vehicle catalogue

Revision ID: 0002_vehicle_catalogue
Revises: 0001_initial
Create Date: 2026-06-20 00:00:01

"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0002_vehicle_catalogue"
down_revision: str | None = "0001_initial"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "vehicle_catalogue",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
            comment="Primary key.",
        ),
        sa.Column(
            "make",
            sa.Text(),
            nullable=False,
            comment="Vehicle manufacturer (official name).",
        ),
        sa.Column(
            "model",
            sa.Text(),
            nullable=False,
            comment="Vehicle model name.",
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
            comment="Row creation timestamp.",
        ),
        sa.UniqueConstraint("make", "model", name="vehicle_catalogue_make_model_key"),
    )
    op.create_index("vehicle_catalogue_make_idx", "vehicle_catalogue", ["make"])


def downgrade() -> None:
    op.drop_index("vehicle_catalogue_make_idx", table_name="vehicle_catalogue")
    op.drop_table("vehicle_catalogue")
