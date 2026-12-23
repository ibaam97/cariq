"""add reminder notifications

Revision ID: 0f2f4a3c7a61
Revises: d1f8a4f9c2ab
Create Date: 2026-08-06 23:35:00.000000

"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0f2f4a3c7a61"
down_revision: str | None = "d1f8a4f9c2ab"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "reminder_notifications",
        sa.Column("id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("schedule_id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("due_date", sa.Date(), nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["schedule_id"], ["maintenance_schedules.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "reminder_notifications_user_id_created_at_idx",
        "reminder_notifications",
        ["user_id", "created_at"],
        unique=False,
    )
    op.create_index(
        "reminder_notifications_schedule_id_due_date_idx",
        "reminder_notifications",
        ["schedule_id", "due_date"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "reminder_notifications_schedule_id_due_date_idx",
        table_name="reminder_notifications",
    )
    op.drop_index(
        "reminder_notifications_user_id_created_at_idx",
        table_name="reminder_notifications",
    )
    op.drop_table("reminder_notifications")