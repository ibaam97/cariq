"""price judge model

Revision ID: 9aa2bc4efb0e
Revises: 1d691d34c8bd
Create Date: 2026-12-23 04:19:52.359383

Adds the llm_prices row for the safety judge model (JUDGE_MODEL). List price is
USD 0.10 input / 0.50 output per Mtok (prompts up to 100K tokens), converted at
the 0.79 GBP/USD rate behind the claude-sonnet-4-6 seed and rounded up to whole
pence: 7.9 -> 8, 39.5 -> 40.
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = '9aa2bc4efb0e'
down_revision: str | None = '1d691d34c8bd'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

MODEL = "claude-haiku-5-5"
EFFECTIVE_FROM = "2026-11-03T00:00:00+00:00"


def upgrade() -> None:
    op.execute(
        sa.text(
            "insert into llm_prices "
            "(model, input_pence_per_mtok, output_pence_per_mtok, effective_from, source) "
            "values (:model, 8, 40, cast(:effective_from as timestamptz), :source)"
        ).bindparams(
            model=MODEL,
            effective_from=EFFECTIVE_FROM,
            source=(
                "Anthropic list price USD 0.10/0.50 per Mtok (claude-api reference, "
                "cached 2026-11-03) at 0.79 GBP/USD, rounded up to whole pence"
            ),
        )
    )


def downgrade() -> None:
    op.execute(
        sa.text(
            "delete from llm_prices "
            "where model = :model and effective_from = cast(:effective_from as timestamptz)"
        ).bindparams(model=MODEL, effective_from=EFFECTIVE_FROM)
    )
