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
    call_cost_micropence,
    case_cost_micropence,
    clear_price_cache,
    format_pence,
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
# Cost is in micropence (millionths of a penny): tokens x pence-per-Mtok, exact.

HAIKU = "claude-haiku-5-5"


def _haiku_table() -> PriceTable:
    return PriceTable([(HAIKU, PriceRate(datetime(2026, 6, 26, tzinfo=UTC), 8, 40))])


def test_cost_known_tokens_matches_expected() -> None:
    # 1M input + 1M output at 237 + 1185 pence per Mtok = 1422p = 1_422_000_000 micropence.
    assert (
        _sonnet_table().cost_micropence(SONNET, 1_000_000, 1_000_000, at=NOW) == 1_422_000_000
    )


def test_input_and_output_rates_applied_separately() -> None:
    table = _sonnet_table()
    assert table.cost_micropence(SONNET, 1_000_000, 0, at=NOW) == 237_000_000
    assert table.cost_micropence(SONNET, 0, 1_000_000, at=NOW) == 1_185_000_000


def test_cost_is_exact_with_no_rounding() -> None:
    # 2152 x 237 + 430 x 1185 = 510_024 + 509_550 micropence (about 1.02p).
    assert _sonnet_table().cost_micropence(SONNET, 2152, 430, at=NOW) == 1_019_574


def test_small_call_is_not_recorded_as_free() -> None:
    # A safety judge call: 1000 in x 8 + 100 out x 40 = 12_000 micropence (0.012p).
    cost = _haiku_table().cost_micropence(HAIKU, 1000, 100, at=NOW)
    assert cost == 12_000


def test_zero_tokens_cost_nothing() -> None:
    assert _haiku_table().cost_micropence(HAIKU, 0, 0, at=NOW) == 0


@pytest.mark.parametrize(
    ("micropence", "expected"),
    [
        (0, "0.0000"),
        (12_000, "0.0120"),
        (1_019_574, "1.0196"),
        (1_422_000_000, "1422.0000"),
    ],
)
def test_format_pence_rounds_only_for_display(micropence: int, expected: str) -> None:
    assert format_pence(micropence) == expected


def test_unknown_model_raises_unknown_model_error() -> None:
    with pytest.raises(UnknownModelError):
        _sonnet_table().cost_micropence("unknown-model", 1000, 2000, at=NOW)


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
    ("at", "expected_micropence"),
    [
        (datetime(2026, 3, 1, tzinfo=UTC), 600_000_000),
        (datetime(2026, 6, 30, 23, 59, 59, tzinfo=UTC), 600_000_000),
        (datetime(2026, 7, 1, tzinfo=UTC), 1_100_000_000),
        (datetime(2027, 1, 1, tzinfo=UTC), 1_100_000_000),
    ],
)
async def test_price_lookup_honours_effective_from(
    priced_model: str, at: datetime, expected_micropence: int
) -> None:
    async with AsyncSessionLocal() as session:
        cost = await call_cost_micropence(session, priced_model, 1_000_000, 1_000_000, at=at)
    assert cost == expected_micropence


async def test_call_before_first_effective_from_is_unknown(priced_model: str) -> None:
    async with AsyncSessionLocal() as session:
        with pytest.raises(UnknownModelError):
            await call_cost_micropence(
                session, priced_model, 1000, 1000, at=datetime(2025, 12, 31, tzinfo=UTC)
            )


async def test_model_missing_from_table_raises_unknown_model_error() -> None:
    clear_price_cache()
    async with AsyncSessionLocal() as session:
        with pytest.raises(UnknownModelError):
            await call_cost_micropence(session, f"absent-{uuid4().hex}", 1000, 1000, at=NOW)


async def test_seeded_sonnet_price_is_in_table() -> None:
    clear_price_cache()
    async with AsyncSessionLocal() as session:
        cost = await call_cost_micropence(session, SONNET, 1_000_000, 1_000_000, at=NOW)
        assert cost == 1_422_000_000


async def test_case_cost_sums_calls_from_table(priced_model: str) -> None:
    # 1M in @200 = 200; 500k in + 1M out @200/900 = 100 + 900 = 1000.
    async with AsyncSessionLocal() as session:
        total = await case_cost_micropence(
            session,
            priced_model,
            input_tokens=[1_000_000, 500_000],
            output_tokens=[0, 1_000_000],
            at=datetime(2026, 8, 1, tzinfo=UTC),
        )
    assert total == 1_200_000_000


async def test_case_cost_mismatched_lengths_raise_value_error(priced_model: str) -> None:
    async with AsyncSessionLocal() as session:
        with pytest.raises(ValueError):
            await case_cost_micropence(
                session, priced_model, input_tokens=[100, 200], output_tokens=[300], at=NOW
            )


async def test_cache_serves_snapshot_until_ttl_then_reloads(
    priced_model: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    clock = {"now": 1_000.0}
    monkeypatch.setattr(llm_pricing.time, "monotonic", lambda: clock["now"])
    later = datetime(2027, 6, 1, tzinfo=UTC)

    async with AsyncSessionLocal() as session:
        cost = await call_cost_micropence(session, priced_model, 1_000_000, 0, at=later)
        assert cost == 200_000_000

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
        cost = await call_cost_micropence(session, priced_model, 1_000_000, 0, at=later)
        assert cost == 200_000_000

        # After the TTL the table is re-read.
        clock["now"] += 1
        cost = await call_cost_micropence(session, priced_model, 1_000_000, 0, at=later)
        assert cost == 300_000_000
