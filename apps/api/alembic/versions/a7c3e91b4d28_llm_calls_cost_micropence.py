"""llm_calls.cost_micropence replaces cost_pence

Revision ID: a7c3e91b4d28
Revises: c839c36de890
Create Date: 2026-12-23 11:30:00.000000

Cost was rounded to whole pence per call, so a safety judge call (about 0.04p)
was recorded as 0 and never counted towards the daily spend cap. Micropence
(millionths of a penny) is exact: tokens x pence-per-Mtok is already an integer
in that unit.

Existing rows are re-priced from their token counts and the llm_prices row in
force at created_at (the call started a moment earlier, which only matters when
a price changes within that gap). A row whose model has no price keeps its old
whole-pence cost. The two metrics views read the column, so they are dropped and
recreated around the change.
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = 'a7c3e91b4d28'
down_revision: str | None = 'c839c36de890'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

COST_COMMENT = (
    "Cost in millionths of a penny: input_tokens x input pence per Mtok plus "
    "output_tokens x output pence per Mtok. Exact; round only for display."
)

# cost_pence in these views is the micropence total in pence, to four places, for reading.
NEW_VIEWS = {
    "metrics_daily_cost_by_feature": """
        select
            (created_at at time zone 'UTC')::date as day,
            feature,
            count(*) as calls,
            sum(input_tokens)::bigint as input_tokens,
            sum(output_tokens)::bigint as output_tokens,
            sum(cost_micropence)::bigint as cost_micropence,
            round(sum(cost_micropence) / 1000000.0, 4) as cost_pence
        from llm_calls
        group by 1, 2
    """,
    "metrics_cost_latency_by_feature_model": """
        select
            feature,
            model,
            count(*) as calls,
            sum(cost_micropence)::bigint as cost_micropence,
            round(sum(cost_micropence) / 1000000.0, 4) as cost_pence,
            round(percentile_cont(0.5) within group (order by latency_ms))::integer
                as p50_latency_ms,
            round(percentile_cont(0.95) within group (order by latency_ms))::integer
                as p95_latency_ms
        from llm_calls
        group by feature, model
    """,
}

OLD_VIEWS = {
    "metrics_daily_cost_by_feature": """
        select
            (created_at at time zone 'UTC')::date as day,
            feature,
            count(*) as calls,
            sum(input_tokens)::bigint as input_tokens,
            sum(output_tokens)::bigint as output_tokens,
            sum(cost_pence)::bigint as cost_pence
        from llm_calls
        group by 1, 2
    """,
    "metrics_cost_latency_by_feature_model": """
        select
            feature,
            model,
            count(*) as calls,
            sum(cost_pence)::bigint as cost_pence,
            round(percentile_cont(0.5) within group (order by latency_ms))::integer
                as p50_latency_ms,
            round(percentile_cont(0.95) within group (order by latency_ms))::integer
                as p95_latency_ms
        from llm_calls
        group by feature, model
    """,
}


def _drop_views() -> None:
    for name in NEW_VIEWS:
        op.execute(f"drop view if exists {name}")


def upgrade() -> None:
    _drop_views()
    op.add_column(
        'llm_calls',
        sa.Column('cost_micropence', sa.BigInteger(), nullable=True, comment=COST_COMMENT),
    )
    op.execute(
        """
        update llm_calls c set cost_micropence = coalesce(
            (
                select c.input_tokens::bigint * p.input_pence_per_mtok
                     + c.output_tokens::bigint * p.output_pence_per_mtok
                from llm_prices p
                where p.model = c.model and p.effective_from <= c.created_at
                order by p.effective_from desc
                limit 1
            ),
            c.cost_pence::bigint * 1000000
        )
        """
    )
    op.alter_column(
        'llm_calls', 'cost_micropence', nullable=False, server_default=sa.text('0')
    )
    op.drop_column('llm_calls', 'cost_pence')
    for name, body in NEW_VIEWS.items():
        op.execute(f"create view {name} as {body}")


def downgrade() -> None:
    _drop_views()
    op.add_column(
        'llm_calls',
        sa.Column('cost_pence', sa.Integer(), server_default=sa.text('0'), nullable=False),
    )
    op.execute("update llm_calls set cost_pence = round(cost_micropence / 1000000.0)::integer")
    op.drop_column('llm_calls', 'cost_micropence')
    for name, body in OLD_VIEWS.items():
        op.execute(f"create view {name} as {body}")
