from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP


class UnknownModelError(ValueError):
    """Raised when a model has no configured pricing entry."""


# PRICES VERIFIED 2026-06-26 — source: https://www.anthropic.com/pricing
# TODO: prices are manually maintained; verify before trusting cost trends.
MODEL_PRICING_PENCE_PER_MTOK: dict[str, dict[str, int]] = {
    "claude-sonnet-4-6": {
        "input_per_mtok_pence": 237,
        "output_per_mtok_pence": 1185,
    },
}

PRICING_VERIFIED_DATE = "2026-06-26"
PRICING_SOURCE_URL = "https://www.anthropic.com/pricing"


def _model_rates_pence(model: str) -> tuple[int, int]:
    rates = MODEL_PRICING_PENCE_PER_MTOK.get(model)
    if rates is None:
        raise UnknownModelError(f"Unknown pricing model: {model}")
    return rates["input_per_mtok_pence"], rates["output_per_mtok_pence"]


def call_cost_pence(model: str, input_tokens: int, output_tokens: int) -> int:
    input_rate_pence, output_rate_pence = _model_rates_pence(model)

    # Compute unrounded total first; round once at the end to avoid bias.
    unrounded_total_pence = (
        (Decimal(input_tokens) * Decimal(input_rate_pence))
        + (Decimal(output_tokens) * Decimal(output_rate_pence))
    ) / Decimal(1_000_000)

    return int(unrounded_total_pence.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def case_cost_pence(model: str, input_tokens: list[int], output_tokens: list[int]) -> int:
    if len(input_tokens) != len(output_tokens):
        raise ValueError("input_tokens and output_tokens must have the same length")

    total = 0
    for call_input_tokens, call_output_tokens in zip(input_tokens, output_tokens):
        total += call_cost_pence(
            model=model,
            input_tokens=call_input_tokens,
            output_tokens=call_output_tokens,
        )
    return total
