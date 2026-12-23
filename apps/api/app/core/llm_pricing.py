"""LLM cost calculation. Prices live only in the llm_prices table.

Costs are integer micropence (millionths of a penny). A price is pence per million
tokens, so tokens x price is exactly micropence and needs no rounding; format_pence
converts for display.
"""

from __future__ import annotations

import time
from bisect import bisect_right
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.constants import LLM_PRICE_CACHE_TTL_S, MICROPENCE_PER_PENNY
from app.models.llm_price import LLMPrice


class UnknownModelError(ValueError):
    """Raised when a model has no llm_prices row effective at the requested time."""


@dataclass(frozen=True)
class PriceRate:
    effective_from: datetime
    input_pence_per_mtok: int
    output_pence_per_mtok: int


class PriceTable:
    """Immutable snapshot of llm_prices, indexed by model and effective_from."""

    def __init__(self, rates: list[tuple[str, PriceRate]]) -> None:
        by_model: dict[str, list[PriceRate]] = defaultdict(list)
        for model, rate in rates:
            by_model[model].append(rate)
        self._rates = {
            model: sorted(model_rates, key=lambda rate: rate.effective_from)
            for model, model_rates in by_model.items()
        }

    @property
    def models(self) -> frozenset[str]:
        return frozenset(self._rates)

    def rate_at(self, model: str, at: datetime) -> PriceRate:
        model_rates = self._rates.get(model)
        if model_rates is None:
            raise UnknownModelError(f"Unknown pricing model: {model}")
        index = bisect_right([rate.effective_from for rate in model_rates], at)
        if index == 0:
            raise UnknownModelError(f"No price for {model} effective at {at.isoformat()}")
        return model_rates[index - 1]

    def is_priced(self, model: str, at: datetime) -> bool:
        model_rates = self._rates.get(model)
        return model_rates is not None and model_rates[0].effective_from <= at

    def cost_micropence(
        self, model: str, input_tokens: int, output_tokens: int, *, at: datetime
    ) -> int:
        rate = self.rate_at(model, at)
        return (
            input_tokens * rate.input_pence_per_mtok + output_tokens * rate.output_pence_per_mtok
        )


def format_pence(micropence: int) -> str:
    """Pence to four decimal places, for reports; the only place cost is rounded."""
    return f"{Decimal(micropence) / Decimal(MICROPENCE_PER_PENNY):.4f}"


@dataclass
class _CacheState:
    table: PriceTable | None = None
    loaded_at_monotonic: float = 0.0


_cache = _CacheState()


async def load_price_table(db: AsyncSession) -> PriceTable:
    rows = (await db.execute(select(LLMPrice))).scalars().all()
    return PriceTable(
        [
            (
                row.model,
                PriceRate(
                    effective_from=row.effective_from,
                    input_pence_per_mtok=row.input_pence_per_mtok,
                    output_pence_per_mtok=row.output_pence_per_mtok,
                ),
            )
            for row in rows
        ]
    )


async def get_price_table(db: AsyncSession) -> PriceTable:
    """Return the cached price table, reloading it after LLM_PRICE_CACHE_TTL_S."""
    now = time.monotonic()
    if _cache.table is None or now - _cache.loaded_at_monotonic >= LLM_PRICE_CACHE_TTL_S:
        _cache.table = await load_price_table(db)
        _cache.loaded_at_monotonic = now
    return _cache.table


def clear_price_cache() -> None:
    _cache.table = None
    _cache.loaded_at_monotonic = 0.0


async def call_cost_micropence(
    db: AsyncSession,
    model: str,
    input_tokens: int,
    output_tokens: int,
    *,
    at: datetime,
) -> int:
    table = await get_price_table(db)
    return table.cost_micropence(model, input_tokens, output_tokens, at=at)


async def case_cost_micropence(
    db: AsyncSession,
    model: str,
    input_tokens: list[int],
    output_tokens: list[int],
    *,
    at: datetime,
) -> int:
    if len(input_tokens) != len(output_tokens):
        raise ValueError("input_tokens and output_tokens must have the same length")

    table = await get_price_table(db)
    return sum(
        table.cost_micropence(model, call_input, call_output, at=at)
        for call_input, call_output in zip(input_tokens, output_tokens, strict=True)
    )


async def validate_models_priced(db: AsyncSession, models: Iterable[str], *, at: datetime) -> None:
    """Fail fast if any configured model has no llm_prices row effective at ``at``."""
    table = await load_price_table(db)
    missing = sorted({model for model in models if not table.is_priced(model, at)})
    if missing:
        raise UnknownModelError(
            "No llm_prices row effective now for configured model(s): " + ", ".join(missing)
        )
