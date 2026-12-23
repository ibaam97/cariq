from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from sqlalchemy import delete

import app.main as main
from app.core.llm_pricing import UnknownModelError
from app.db.session import AsyncSessionLocal
from app.models import LLMPrice
from app.services.maintenance.projection import UnknownRenewalStrategy


async def _add_price(model: str, effective_from: datetime) -> None:
    async with AsyncSessionLocal() as session:
        session.add(
            LLMPrice(
                model=model,
                input_pence_per_mtok=1,
                output_pence_per_mtok=1,
                effective_from=effective_from,
                source="test",
            )
        )
        await session.commit()


@pytest.fixture
async def priced_models(monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[list[str]]:
    """Point both model settings at freshly priced test models; track rows to delete."""
    diagnosis = f"test-diagnosis-{uuid4().hex[:12]}"
    judge = f"test-judge-{uuid4().hex[:12]}"
    created = [diagnosis, judge]
    for model in (diagnosis, judge):
        await _add_price(model, datetime(2026, 1, 1, tzinfo=UTC))
    monkeypatch.setattr(main.settings, "diagnosis_model", diagnosis)
    monkeypatch.setattr(main.settings, "judge_model", judge)
    yield created
    async with AsyncSessionLocal() as session:
        await session.execute(delete(LLMPrice).where(LLMPrice.model.in_(created)))
        await session.commit()


async def test_run_startup_validations_calls_renewal_strategy_validation(
    monkeypatch: pytest.MonkeyPatch, priced_models: list[str]
) -> None:
    called = {"value": False}

    def _validate() -> None:
        called["value"] = True

    monkeypatch.setattr(main, "validate_renewal_strategies", _validate)

    await main.run_startup_validations()

    assert called["value"] is True


async def test_run_startup_validations_raises_for_invalid_strategy_registry(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def _raise_invalid_registry() -> None:
        raise UnknownRenewalStrategy("missing strategy")

    monkeypatch.setattr(main, "validate_renewal_strategies", _raise_invalid_registry)

    with pytest.raises(UnknownRenewalStrategy):
        await main.run_startup_validations()


async def test_startup_passes_when_both_models_are_priced(priced_models: list[str]) -> None:
    await main.run_startup_validations()


@pytest.mark.parametrize("setting", ["diagnosis_model", "judge_model"])
async def test_startup_fails_when_a_configured_model_is_unpriced(
    monkeypatch: pytest.MonkeyPatch, priced_models: list[str], setting: str
) -> None:
    unpriced = f"unpriced-{uuid4().hex[:12]}"
    monkeypatch.setattr(main.settings, setting, unpriced)

    with pytest.raises(UnknownModelError, match=unpriced):
        await main.run_startup_validations()


async def test_startup_fails_when_price_is_not_yet_effective(
    monkeypatch: pytest.MonkeyPatch, priced_models: list[str]
) -> None:
    future = f"future-{uuid4().hex[:12]}"
    await _add_price(future, datetime(2999, 1, 1, tzinfo=UTC))
    priced_models.append(future)
    monkeypatch.setattr(main.settings, "judge_model", future)

    with pytest.raises(UnknownModelError, match=future):
        await main.run_startup_validations()
