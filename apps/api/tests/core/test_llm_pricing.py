from __future__ import annotations

import pytest

from app.core.llm_pricing import UnknownModelError, call_cost_pence, case_cost_pence


def test_call_cost_pence_known_tokens_matches_expected() -> None:
    # 1M input + 1M output tokens with claude-sonnet-4-6 rates:
    # input=237 pence, output=1185 pence.
    assert call_cost_pence("claude-sonnet-4-6", 1_000_000, 1_000_000) == 1422


def test_input_and_output_rates_applied_separately() -> None:
    input_heavy = call_cost_pence("claude-sonnet-4-6", 1_000_000, 0)
    output_heavy = call_cost_pence("claude-sonnet-4-6", 0, 1_000_000)

    assert output_heavy > input_heavy


def test_case_cost_pence_sums_multi_call_lists() -> None:
    # Call 1: 1M input, 0 output => 237
    # Call 2: 500k input, 1M output => round((118.5 + 1185)) = 1304
    # Total => 1541
    total = case_cost_pence(
        "claude-sonnet-4-6",
        input_tokens=[1_000_000, 500_000],
        output_tokens=[0, 1_000_000],
    )

    assert total == 1541


def test_case_cost_pence_mismatched_lengths_raise_value_error() -> None:
    with pytest.raises(ValueError):
        case_cost_pence(
            "claude-sonnet-4-6",
            input_tokens=[100, 200],
            output_tokens=[300],
        )


def test_unknown_model_raises_unknown_model_error() -> None:
    with pytest.raises(UnknownModelError):
        call_cost_pence("unknown-model", 1000, 2000)


def test_rounding_happens_once_at_end_for_single_call() -> None:
    # Input contributes ~0.510024 pence; output contributes ~0.50955 pence.
    # Total is ~1.019574 pence, rounded once => 1 pence.
    # If rounded per component first, it would produce 2 pence.
    rounded_once = call_cost_pence("claude-sonnet-4-6", 2152, 430)

    assert rounded_once == 1