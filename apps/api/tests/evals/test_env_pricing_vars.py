from __future__ import annotations

from pathlib import Path


def test_env_example_uses_per_model_pence_pricing_vars() -> None:
    env_example = Path(".env.example").read_text(encoding="utf-8")

    assert "EVAL_PRICE_CLAUDE_SONNET_4_6_INPUT_PER_MTOK_PENCE=" in env_example
    assert "EVAL_PRICE_CLAUDE_SONNET_4_6_OUTPUT_PER_MTOK_PENCE=" in env_example

    assert "ANTHROPIC_DIAGNOSIS_INPUT_USD_PER_MTOK=" not in env_example
    assert "ANTHROPIC_DIAGNOSIS_OUTPUT_USD_PER_MTOK=" not in env_example
