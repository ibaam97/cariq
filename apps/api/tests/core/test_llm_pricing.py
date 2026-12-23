from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from sqlalchemy import delete

from app.core import llm_pricing
from app.core.constants import LLM_PRICE_CACHE_TTL_S
from app.core.llm_pricing import (
    PriceRate,
    PriceTable,
    UnknownModelError,
    call_cost_pence,
    case_cost_pence,
    clear_price_cache,
)
from app.db.session import AsyncSessionLocal
from app.models import LLMPrice

NOW = datetime(2026, 12, 1, tzinfo=UTC)
SONNET = "claude-sonnet-4-6"


def _sonnet_table() -> PriceTable:
    return PriceTable(
        [(SONNET, PriceRate(datetime(2026, 6, 26, tzinfo=UTC), 237, 1185))]
    )


# ── Arithmetic (no database) ─────────────────────────────────────────────────


def test_cost_known_tokens_matches_expected() -> None:
    # 1M input + 1M output at 237 + 1185 pence per Mtok.
    assert _sonnet_table().cost_pence(SONNET, 1_000_000, 1_000_000, at=NOW) == 1422


def test_input_and_output_rates_applied_separately() -> None:
    table = _sonnet_table()
    assert table.cost_pence(SONNET, 1_000_000, 0, at=NOW) == 237
    assert table.cost_pence(SONNET, 0, 1_000_000, at=NOW) == 1185


def test_rounding_happens_once_at_end_for_single_call() -> None:
    # Input ~0.510024p + output ~0.50955p = ~1.019574p, rounded once => 1p.
    # Rounding each component first would give 2p.
    assert _sonnet_table().cost_pence(SONNET, 2152, 430, at=NOW) == 1


def test_unknown_model_raises_unknown_model_error() -> None:
    with pytest.raises(UnknownModelError):
        _sonnet_table().cost_pence("unknown-model", 1000, 2000, at=NOW)


# ── llm_prices table ─────────────────────────────────────────────────────────


@pytest.fixture
async def priced_model() -> AsyncIterator[str]:
    """A unique model with two prices: 100/500 from 2026-01-01, 200/900 from 2026-07-01."""
    model = f"test-model-{uuid4().hex[:12]}"
    clear_price_cache()
    async with AsyncSessionLocal() as session:
        session.add_all(
            [
                LLMPrice(
                    model=model,
                    input_pence_per_mtok=100,
                    output_pence_per_mtok=500,
                    effective_from=datetime(2026, 1, 1, tzinfo=UTC),
                    source="test",
                ),
                LLMPrice(
                    model=model,
                    input_pence_per_mtok=200,
                    output_pence_per_mtok=900,
                    effective_from=datetime(2026, 7, 1, tzinfo=UTC),
                    source="test",
                ),
            ]
        )
        await session.commit()
    yield model
    clear_price_cache()
    async with AsyncSessionLocal() as session:
        await session.execute(delete(LLMPrice).where(LLMPrice.model == model))
        await session.commit()


@pytest.mark.parametrize(
    ("at", "expected_pence"),
    [
        (datetime(2026, 3, 1, tzinfo=UTC), 600),
        (datetime(2026, 6, 30, 23, 59, 59, tzinfo=UTC), 600),
        (datetime(2026, 7, 1, tzinfo=UTC), 1100),
        (datetime(2027, 1, 1, tzinfo=UTC), 1100),
    ],
)
async def test_price_lookup_honours_effective_from(
    priced_model: str, at: datetime, expected_pence: int
) -> None:
    async with AsyncSessionLocal() as session:
        cost = await call_cost_pence(session, priced_model, 1_000_000, 1_000_000, at=at)
    assert cost == expected_pence


async def test_call_before_first_effective_from_is_unknown(priced_model: str) -> None:
    async with AsyncSessionLocal() as session:
        with pytest.raises(UnknownModelError):
            await call_cost_pence(
                session, priced_model, 1000, 1000, at=datetime(2025, 12, 31, tzinfo=UTC)
            )


async def test_model_missing_from_table_raises_unknown_model_error() -> None:
    clear_price_cache()
    async with AsyncSessionLocal() as session:
        with pytest.raises(UnknownModelError):
            await call_cost_pence(session, f"absent-{uuid4().hex}", 1000, 1000, at=NOW)


async def test_seeded_sonnet_price_is_in_table() -> None:
    clear_price_cache()
    async with AsyncSessionLocal() as session:
        assert await call_cost_pence(session, SONNET, 1_000_000, 1_000_000, at=NOW) == 1422


async def test_case_cost_sums_calls_from_table(priced_model: str) -> None:
    # 1M in @200 = 200; 500k in + 1M out @200/900 = 100 + 900 = 1000.
    async with AsyncSessionLocal() as session:
        total = await case_cost_pence(
            session,
            priced_model,
            input_tokens=[1_000_000, 500_000],
            output_tokens=[0, 1_000_000],
            at=datetime(2026, 8, 1, tzinfo=UTC),
        )
    assert total == 1200


async def test_case_cost_mismatched_lengths_raise_value_error(priced_model: str) -> None:
    async with AsyncSessionLocal() as session:
        with pytest.raises(ValueError):
            await case_cost_pence(
                session, priced_model, input_tokens=[100, 200], output_tokens=[300], at=NOW
            )


async def test_cache_serves_snapshot_until_ttl_then_reloads(
    priced_model: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    clock = {"now": 1_000.0}
    monkeypatch.setattr(llm_pricing.time, "monotonic", lambda: clock["now"])
    later = datetime(2027, 6, 1, tzinfo=UTC)

    async with AsyncSessionLocal() as session:
        assert await call_cost_pence(session, priced_model, 1_000_000, 0, at=later) == 200

        session.add(
            LLMPrice(
                model=priced_model,
                input_pence_per_mtok=300,
                output_pence_per_mtok=1000,
                effective_from=datetime(2027, 1, 1, tzinfo=UTC),
                source="test",
            )
        )
        await session.commit()

        # Within the TTL the cached snapshot is used.
        clock["now"] += LLM_PRICE_CACHE_TTL_S - 1
        assert await call_cost_pence(session, priced_model, 1_000_000, 0, at=later) == 200

        # After the TTL the table is re-read.
        clock["now"] += 1
        assert await call_cost_pence(session, priced_model, 1_000_000, 0, at=later) == 300
