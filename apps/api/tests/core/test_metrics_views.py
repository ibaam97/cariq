from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import delete, text

from app.db.session import AsyncSessionLocal
from app.models import LLMCall


@dataclass(frozen=True)
class SeededCalls:
    feature: str
    other_feature: str
    prompt_version: str


def _call(
    *,
    feature: str,
    prompt_version: str,
    created_at: datetime,
    cost_micropence: int,
    latency_ms: int,
    status: str = "ok",
    model: str = "test-model",
) -> LLMCall:
    return LLMCall(
        created_at=created_at,
        feature=feature,
        provider="anthropic",
        model=model,
        prompt_version=prompt_version,
        prompt_hash="0" * 64,
        input_tokens=100,
        output_tokens=50,
        cost_micropence=cost_micropence,
        latency_ms=latency_ms,
        status=status,
    )


@pytest.fixture
async def seeded_calls() -> AsyncIterator[SeededCalls]:
    suffix = uuid4().hex[:12]
    seeded = SeededCalls(
        feature=f"mv_test_{suffix}",
        other_feature=f"mv_other_{suffix}",
        prompt_version=f"mv_pv_{suffix}",
    )
    day_one = datetime(2026, 11, 1, 9, tzinfo=UTC)
    # 23:30 UTC still belongs to 2026-11-01 even though it is 2026-11-02 in UTC+1.
    day_one_late = datetime(2026, 11, 1, 23, 30, tzinfo=UTC)
    day_two = datetime(2026, 11, 2, 9, tzinfo=UTC)

    rows = [
        # Ten calls for one feature/model: latencies 100..1000, costs 1..10.
        *[
            _call(
                feature=seeded.feature,
                prompt_version=seeded.prompt_version,
                created_at=day_one if i < 5 else day_two,
                cost_micropence=(i + 1) * 1_000_000,
                latency_ms=(i + 1) * 100,
                status="parse_error" if i == 0 else ("timeout" if i == 1 else "ok"),
            )
            for i in range(10)
        ],
        _call(
            feature=seeded.feature,
            prompt_version=seeded.prompt_version,
            created_at=day_one_late,
            cost_micropence=40_000_000,
            latency_ms=50,
            model="test-model-b",
        ),
        _call(
            feature=seeded.other_feature,
            prompt_version=seeded.prompt_version,
            created_at=day_one,
            cost_micropence=12_345,
            latency_ms=300,
            status="error",
        ),
    ]
    async with AsyncSessionLocal() as session:
        session.add_all(rows)
        await session.commit()

    yield seeded

    async with AsyncSessionLocal() as session:
        await session.execute(
            delete(LLMCall).where(LLMCall.prompt_version == seeded.prompt_version)
        )
        await session.commit()


async def test_daily_cost_by_feature(seeded_calls: SeededCalls) -> None:
    async with AsyncSessionLocal() as session:
        rows = (
            await session.execute(
                text(
                    "select day, feature, calls, input_tokens, output_tokens, "
                    "cost_micropence, cost_pence "
                    "from metrics_daily_cost_by_feature "
                    "where feature in (:feature, :other) order by feature, day"
                ),
                {"feature": seeded_calls.feature, "other": seeded_calls.other_feature},
            )
        ).all()

    assert [tuple(row) for row in rows] == [
        # A sub-penny cost stays visible: 0.012345p, shown to four places.
        (
            datetime(2026, 11, 1).date(),
            seeded_calls.other_feature,
            1,
            100,
            50,
            12_345,
            Decimal("0.0123"),
        ),
        # Day one: costs 1..5p plus the 23:30 UTC call (40p).
        (
            datetime(2026, 11, 1).date(),
            seeded_calls.feature,
            6,
            600,
            300,
            55_000_000,
            Decimal("55.0000"),
        ),
        # Day two: costs 6..10p.
        (
            datetime(2026, 11, 2).date(),
            seeded_calls.feature,
            5,
            500,
            250,
            40_000_000,
            Decimal("40.0000"),
        ),
    ]


async def test_cost_and_latency_percentiles_by_feature_model(seeded_calls: SeededCalls) -> None:
    async with AsyncSessionLocal() as session:
        rows = (
            await session.execute(
                text(
                    "select model, calls, cost_micropence, p50_latency_ms, p95_latency_ms "
                    "from metrics_cost_latency_by_feature_model "
                    "where feature = :feature order by model"
                ),
                {"feature": seeded_calls.feature},
            )
        ).all()

    assert [tuple(row) for row in rows] == [
        # Latencies 100..1000: continuous p50 = 550, p95 = 955.
        ("test-model", 10, 55_000_000, 550, 955),
        ("test-model-b", 1, 40_000_000, 50, 50),
    ]


async def test_error_and_parse_failure_rate_by_prompt_version(
    seeded_calls: SeededCalls,
) -> None:
    async with AsyncSessionLocal() as session:
        row = (
            await session.execute(
                text(
                    "select calls, error_calls, parse_failures, error_rate_pct, "
                    "parse_failure_rate_pct from metrics_error_rate_by_prompt_version "
                    "where prompt_version = :prompt_version"
                ),
                {"prompt_version": seeded_calls.prompt_version},
            )
        ).one()

    # 12 calls: one parse_error, one timeout, one error.
    assert row.calls == 12
    assert row.error_calls == 3
    assert row.parse_failures == 1
    assert float(row.error_rate_pct) == 25.0
    assert float(row.parse_failure_rate_pct) == 8.3
