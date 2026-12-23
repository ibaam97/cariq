"""add diagnosis persistence and quota tables

Revision ID: 62d20e456438
Revises: e0ae988d36a9
Create Date: 2026-07-05 20:56:29.795403

"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "62d20e456438"
down_revision: str | None = "e0ae988d36a9"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "diagnoses",
        sa.Column(
            "id",
            sa.UUID(),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
            comment="Primary key for a diagnosis conversation.",
        ),
        sa.Column("user_id", sa.UUID(), nullable=False, comment="Owning user."),
        sa.Column(
            "status",
            sa.Text(),
            server_default=sa.text("'active'"),
            nullable=False,
            comment="Diagnosis status: active, complete, or closed.",
        ),
        sa.Column(
            "prompt_version",
            sa.Text(),
            nullable=False,
            comment="Prompt version snapshot at diagnosis creation.",
        ),
        sa.Column(
            "prompt_hash",
            sa.Text(),
            nullable=False,
            comment="Prompt hash snapshot at diagnosis creation.",
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
            comment="Row creation timestamp.",
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
            comment="Row update timestamp.",
        ),
        sa.CheckConstraint(
            "status in ('active', 'complete', 'closed')",
            name="diagnoses_status_check",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("diagnoses_user_id_idx", "diagnoses", ["user_id"], unique=False)
    op.execute(
        "create trigger diagnoses_updated_at before update on diagnoses "
        "for each row execute function set_updated_at()"
    )

    op.create_table(
        "usage_counters",
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("month", sa.Text(), nullable=False),
        sa.Column("count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id", "month", name="usage_counters_pkey"),
    )

    op.create_table(
        "diagnosis_results",
        sa.Column(
            "id",
            sa.UUID(),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
            comment="Primary key for persisted diagnosis result.",
        ),
        sa.Column(
            "diagnosis_id",
            sa.UUID(),
            nullable=False,
            comment="Owning diagnosis conversation (1:1).",
        ),
        sa.Column(
            "origin",
            sa.Text(),
            nullable=False,
            comment="Result origin: model, budget_forced, or safety_escalated.",
        ),
        sa.Column("likely_cause", sa.Text(), nullable=False),
        sa.Column("confidence_pct", sa.Integer(), nullable=False),
        sa.Column("explanation_md", sa.Text(), nullable=False),
        sa.Column("safety_critical", sa.Boolean(), nullable=False),
        sa.Column("difficulty", sa.Text(), nullable=False),
        sa.Column("currency", sa.Text(), nullable=False),
        sa.Column("recommended_next_step", sa.Text(), nullable=False),
        sa.Column("also_possible", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("parts", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("diy_cost_low_pence", sa.Integer(), nullable=True),
        sa.Column("diy_cost_high_pence", sa.Integer(), nullable=True),
        sa.Column("garage_cost_low_pence", sa.Integer(), nullable=False),
        sa.Column("garage_cost_high_pence", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["diagnosis_id"], ["diagnoses.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("diagnosis_id"),
    )

    op.create_table(
        "messages",
        sa.Column(
            "id",
            sa.UUID(),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
            comment="Primary key for a diagnosis message.",
        ),
        sa.Column(
            "diagnosis_id",
            sa.UUID(),
            nullable=False,
            comment="Owning diagnosis thread.",
        ),
        sa.Column(
            "role",
            sa.Text(),
            nullable=False,
            comment="Message role: user or assistant.",
        ),
        sa.Column(
            "content",
            sa.Text(),
            nullable=False,
            comment="Raw text body for the message.",
        ),
        sa.Column(
            "intent",
            sa.Text(),
            nullable=True,
            comment="Assistant gathering intent: ask or redirect.",
        ),
        sa.Column(
            "phase",
            sa.Text(),
            nullable=True,
            comment="Assistant phase: gathering or complete.",
        ),
        sa.Column(
            "origin",
            sa.Text(),
            nullable=True,
            comment="Assistant origin provenance from TurnOutcome.",
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
            comment="Row creation timestamp.",
        ),
        sa.CheckConstraint("role in ('user', 'assistant')", name="messages_role_check"),
        sa.ForeignKeyConstraint(["diagnosis_id"], ["diagnoses.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("messages_diagnosis_id_idx", "messages", ["diagnosis_id"], unique=False)


def downgrade() -> None:
    op.drop_index("messages_diagnosis_id_idx", table_name="messages")
    op.drop_table("messages")
    op.drop_table("diagnosis_results")
    op.drop_table("usage_counters")
    op.execute("drop trigger if exists diagnoses_updated_at on diagnoses")
    op.drop_index("diagnoses_user_id_idx", table_name="diagnoses")
    op.drop_table("diagnoses")
