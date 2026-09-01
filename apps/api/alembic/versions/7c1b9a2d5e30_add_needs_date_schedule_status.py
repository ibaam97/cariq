"""add needs_date schedule status

Revision ID: 7c1b9a2d5e30
Revises: 0f2f4a3c7a61
Create Date: 2026-08-18 09:00:00.000000

"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "7c1b9a2d5e30"
down_revision: str | None = "0f2f4a3c7a61"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.alter_column(
        "maintenance_schedules",
        "next_due_date",
        existing_type=sa.Date(),
        nullable=True,
    )
    op.drop_constraint(
        "maintenance_schedules_status_check",
        "maintenance_schedules",
        type_="check",
    )
    op.create_check_constraint(
        "maintenance_schedules_status_check",
        "maintenance_schedules",
        "status in ('pending', 'completed', 'dismissed', 'needs_date')",
    )
    op.create_check_constraint(
        "maintenance_schedules_due_date_present_check",
        "maintenance_schedules",
        "next_due_date is not null or status = 'needs_date'",
    )


def downgrade() -> None:
    op.execute("delete from maintenance_schedules where next_due_date is null")
    op.drop_constraint(
        "maintenance_schedules_due_date_present_check",
        "maintenance_schedules",
        type_="check",
    )
    op.drop_constraint(
        "maintenance_schedules_status_check",
        "maintenance_schedules",
        type_="check",
    )
    op.create_check_constraint(
        "maintenance_schedules_status_check",
        "maintenance_schedules",
        "status in ('pending', 'completed', 'dismissed')",
    )
    op.alter_column(
        "maintenance_schedules",
        "next_due_date",
        existing_type=sa.Date(),
        nullable=False,
    )
