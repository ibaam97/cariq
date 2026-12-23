"""cars transmission drivetrain

Revision ID: 0004_cars_transmission
Revises: 0003_vehicle_catalogue_enrich
Create Date: 2026-06-21 01:36:22.668605

"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0004_cars_transmission"
down_revision: str | None = "0003_vehicle_catalogue_enrich"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "cars",
        sa.Column(
            "transmission",
            sa.Text(),
            nullable=True,
            comment="Transmission: manual, automatic, dct, cvt, single_speed (optional).",
        ),
    )
    op.add_column(
        "cars",
        sa.Column(
            "drivetrain",
            sa.Text(),
            nullable=True,
            comment="Drivetrain: fwd, rwd, awd (optional).",
        ),
    )
    op.create_check_constraint(
        "cars_transmission_check",
        "cars",
        "transmission is null or transmission in "
        "('manual', 'automatic', 'dct', 'cvt', 'single_speed')",
    )
    op.create_check_constraint(
        "cars_drivetrain_check",
        "cars",
        "drivetrain is null or drivetrain in ('fwd', 'rwd', 'awd')",
    )


def downgrade() -> None:
    op.drop_constraint("cars_drivetrain_check", "cars")
    op.drop_constraint("cars_transmission_check", "cars")
    op.drop_column("cars", "drivetrain")
    op.drop_column("cars", "transmission")
