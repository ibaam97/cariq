"""Add hourly per-user garage search abuse protection.

Revision ID: f31ab89c20de
Revises: e7ff19fd7d73
Create Date: 2026-10-20 00:00:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "f31ab89c20de"
down_revision: str | None = "e7ff19fd7d73"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "garage_search_user_counters",
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("hour_key", sa.String(length=13), nullable=False),
        sa.Column("count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint(
            "user_id", "hour_key", name="garage_search_user_counters_pkey"
        ),
    )


def downgrade() -> None:
    op.drop_table("garage_search_user_counters")
