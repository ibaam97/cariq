"""add cars annual mileage rate

Revision ID: d1f8a4f9c2ab
Revises: 8b4ae4f4a7cf
Create Date: 2026-08-06 22:45:00.000000

"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "d1f8a4f9c2ab"
down_revision: str | None = "8b4ae4f4a7cf"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("cars", sa.Column("annual_mileage_rate", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("cars", "annual_mileage_rate")