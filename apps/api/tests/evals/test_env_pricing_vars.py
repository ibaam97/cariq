from __future__ import annotations

from pathlib import Path


def test_env_example_defines_no_llm_prices() -> None:
    # Prices live only in the llm_prices table; env vars would be a second source.
    env_example = Path(".env.example").read_text(encoding="utf-8")

    assert "EVAL_PRICE_" not in env_example
    assert "_USD_PER_MTOK" not in env_example
    assert "_PER_MTOK_PENCE" not in env_example
