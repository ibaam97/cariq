"""add users.country with one-time backfill for pre-existing dev data

Revision ID: 8b4ae4f4a7cf
Revises: 3e007ff741c0
Create Date: 2026-08-06 21:40:00.000000

This backfills existing rows to 'GB' once for local/dev data already in the
database. It is not an ongoing default for new users.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "8b4ae4f4a7cf"
down_revision: str | None = "3e007ff741c0"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("users", sa.Column("country", sa.Text(), nullable=True))
    op.execute("update users set country = 'GB' where country is null")
    op.alter_column("users", "country", nullable=False)
    op.create_check_constraint(
        "users_country_check",
        "users",
        "country in ('GB', 'IE')",
    )


def downgrade() -> None:
    op.drop_constraint("users_country_check", "users", type_="check")
    op.drop_column("users", "country")