"""saved garages and drop Places response cache

Revision ID: e7ff19fd7d73
Revises: c4d8e92a6b10
Create Date: 2026-10-18 11:38:01.742440

"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "e7ff19fd7d73"
down_revision: str | None = "c4d8e92a6b10"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Remove legacy response cache tables if present on any upgraded environment.
    op.execute("drop table if exists garage_searches")
    op.create_table(
        "saved_garages",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "place_id",
            sa.String(length=255),
            nullable=False,
            comment="The only provider content persisted; fetch all display details live.",
        ),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("diagnosis_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["diagnosis_id"], ["diagnoses.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "place_id", name="saved_garages_user_place_key"),
        comment=(
            "Only provider place IDs are stored. Google Maps Platform terms prohibit "
            "caching or storing other Places content."
        ),
    )
    op.create_index("saved_garages_user_id_idx", "saved_garages", ["user_id"])


def downgrade() -> None:
    op.drop_index("saved_garages_user_id_idx", table_name="saved_garages")
    op.drop_table("saved_garages")
