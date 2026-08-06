from __future__ import annotations

import pytest

import app.main as main
from app.services.maintenance.projection import UnknownRenewalStrategy


def test_run_startup_validations_calls_renewal_strategy_validation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    called = {"value": False}

    def _validate() -> None:
        called["value"] = True

    monkeypatch.setattr(main, "validate_renewal_strategies", _validate)

    main.run_startup_validations()

    assert called["value"] is True


def test_run_startup_validations_raises_for_invalid_strategy_registry(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def _raise_invalid_registry() -> None:
        raise UnknownRenewalStrategy("missing strategy")

    monkeypatch.setattr(main, "validate_renewal_strategies", _raise_invalid_registry)

    with pytest.raises(UnknownRenewalStrategy):
        main.run_startup_validations()