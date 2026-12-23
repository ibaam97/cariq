from __future__ import annotations

from datetime import date

import pytest
from dateutil.relativedelta import relativedelta

from app.services.maintenance import presets
from app.services.maintenance.presets import Preset, get_presets, validate_renewal_strategies
from app.services.maintenance.projection import (
    RENEWAL_STRATEGIES,
    RollPolicy,
    UnknownRenewalStrategy,
    project_next_due,
    reproject_for_mileage_update,
)


def test_roll_policy_from_completion_restarts_from_completion_date() -> None:
    next_due_date, _ = project_next_due(
        completed_at=date(2026, 6, 20),
        completed_mileage=50_000,
        previous_due_date=date(2026, 6, 1),
        interval_months=12,
        interval_miles=None,
        annual_mileage_rate=8_000,
        roll_policy=RollPolicy.from_completion,
    )

    assert next_due_date == date(2027, 6, 20)


def test_roll_policy_from_due_date_on_time_preserves_anniversary() -> None:
    next_due_date, _ = project_next_due(
        completed_at=date(2026, 5, 20),
        completed_mileage=50_000,
        previous_due_date=date(2026, 6, 1),
        interval_months=12,
        interval_miles=None,
        annual_mileage_rate=8_000,
        roll_policy=RollPolicy.from_due_date,
    )

    assert next_due_date == date(2027, 6, 1)


def test_roll_policy_from_due_date_late_restarts_from_test_date() -> None:
    next_due_date, _ = project_next_due(
        completed_at=date(2026, 7, 20),
        completed_mileage=50_000,
        previous_due_date=date(2026, 6, 1),
        interval_months=12,
        interval_miles=None,
        annual_mileage_rate=8_000,
        roll_policy=RollPolicy.from_due_date,
    )

    assert next_due_date == date(2027, 7, 20)


def test_roll_policy_from_due_date_very_early_restarts_from_test_date() -> None:
    next_due_date, _ = project_next_due(
        completed_at=date(2026, 3, 1),
        completed_mileage=50_000,
        previous_due_date=date(2026, 6, 1),
        interval_months=12,
        interval_miles=None,
        annual_mileage_rate=8_000,
        roll_policy=RollPolicy.from_due_date,
    )

    assert next_due_date == date(2027, 3, 1)


def test_roll_policy_from_due_date_without_previous_due_date_uses_completion() -> None:
    next_due_date, _ = project_next_due(
        completed_at=date(2026, 6, 20),
        completed_mileage=50_000,
        previous_due_date=None,
        interval_months=12,
        interval_miles=None,
        annual_mileage_rate=8_000,
        roll_policy=RollPolicy.from_due_date,
    )

    assert next_due_date == date(2027, 6, 20)


def test_whichever_comes_first_time_wins_at_8k_per_year() -> None:
    next_due_date, next_due_mileage = project_next_due(
        completed_at=date(2026, 1, 1),
        completed_mileage=50_000,
        previous_due_date=None,
        interval_months=12,
        interval_miles=10_000,
        annual_mileage_rate=8_000,
        roll_policy=RollPolicy.from_completion,
    )

    assert next_due_date == date(2027, 1, 1)
    assert next_due_mileage == 60_000


def test_whichever_comes_first_mileage_wins_at_20k_per_year() -> None:
    next_due_date, next_due_mileage = project_next_due(
        completed_at=date(2026, 1, 1),
        completed_mileage=50_000,
        previous_due_date=None,
        interval_months=12,
        interval_miles=10_000,
        annual_mileage_rate=20_000,
        roll_policy=RollPolicy.from_completion,
    )

    assert next_due_date == date(2026, 7, 2)
    assert next_due_mileage == 60_000


def test_interval_miles_only_returns_mileage_due_date() -> None:
    next_due_date, next_due_mileage = project_next_due(
        completed_at=date(2026, 1, 1),
        completed_mileage=30_000,
        previous_due_date=None,
        interval_months=None,
        interval_miles=6_000,
        annual_mileage_rate=12_000,
        roll_policy=RollPolicy.from_completion,
    )

    assert next_due_date == date(2026, 7, 2)
    assert next_due_mileage == 36_000


def test_interval_months_only_returns_time_due_date() -> None:
    next_due_date, next_due_mileage = project_next_due(
        completed_at=date(2026, 2, 14),
        completed_mileage=30_000,
        previous_due_date=None,
        interval_months=12,
        interval_miles=None,
        annual_mileage_rate=12_000,
        roll_policy=RollPolicy.from_completion,
    )

    assert next_due_date == date(2027, 2, 14)
    assert next_due_mileage is None


def test_both_intervals_none_raises_value_error() -> None:
    with pytest.raises(ValueError):
        project_next_due(
            completed_at=date(2026, 2, 14),
            completed_mileage=30_000,
            previous_due_date=None,
            interval_months=None,
            interval_miles=None,
            annual_mileage_rate=12_000,
            roll_policy=RollPolicy.from_completion,
        )


def test_next_due_mileage_is_completed_plus_interval_miles() -> None:
    _, next_due_mileage = project_next_due(
        completed_at=date(2026, 1, 1),
        completed_mileage=42_000,
        previous_due_date=None,
        interval_months=12,
        interval_miles=10_000,
        annual_mileage_rate=15_000,
        roll_policy=RollPolicy.from_completion,
    )

    assert next_due_mileage == 52_000


def test_completed_mileage_none_skips_mileage_leg_and_falls_back_to_time() -> None:
    next_due_date, next_due_mileage = project_next_due(
        completed_at=date(2026, 1, 1),
        completed_mileage=None,
        previous_due_date=None,
        interval_months=12,
        interval_miles=10_000,
        annual_mileage_rate=15_000,
        roll_policy=RollPolicy.from_completion,
    )

    assert next_due_date == date(2027, 1, 1)
    assert next_due_mileage is None


def test_relativedelta_end_of_month_behaviour_31_jan_plus_1_month() -> None:
    next_due_date, _ = project_next_due(
        completed_at=date(2025, 1, 31),
        completed_mileage=42_000,
        previous_due_date=None,
        interval_months=1,
        interval_miles=None,
        annual_mileage_rate=15_000,
        roll_policy=RollPolicy.from_completion,
    )

    assert next_due_date == date(2025, 2, 28)


def test_leap_year_crossing_is_handled_by_relativedelta() -> None:
    next_due_date, _ = project_next_due(
        completed_at=date(2024, 2, 29),
        completed_mileage=42_000,
        previous_due_date=None,
        interval_months=12,
        interval_miles=None,
        annual_mileage_rate=15_000,
        roll_policy=RollPolicy.from_completion,
    )

    assert next_due_date == date(2025, 2, 28)


def test_from_due_date_window_includes_bounds() -> None:
    previous_due_date = date(2026, 6, 1)
    lower_bound = previous_due_date - relativedelta(months=1)

    next_due_date_at_lower_bound, _ = project_next_due(
        completed_at=lower_bound,
        completed_mileage=50_000,
        previous_due_date=previous_due_date,
        interval_months=12,
        interval_miles=None,
        annual_mileage_rate=8_000,
        roll_policy=RollPolicy.from_due_date,
    )
    next_due_date_at_upper_bound, _ = project_next_due(
        completed_at=previous_due_date,
        completed_mileage=50_000,
        previous_due_date=previous_due_date,
        interval_months=12,
        interval_miles=None,
        annual_mileage_rate=8_000,
        roll_policy=RollPolicy.from_due_date,
    )

    assert next_due_date_at_lower_bound == date(2027, 6, 1)
    assert next_due_date_at_upper_bound == date(2027, 6, 1)


def test_reproject_higher_than_expected_mileage_pulls_due_date_earlier() -> None:
    pulled_earlier = reproject_for_mileage_update(
        current_mileage=59_000,
        mileage_recorded_at=date(2026, 4, 1),
        next_due_mileage=60_000,
        annual_mileage_rate=20_000,
        time_due_date=date(2027, 1, 1),
    )

    assert pulled_earlier == date(2026, 4, 19)


def test_reproject_lower_than_expected_mileage_pushes_due_date_later() -> None:
    pushed_later = reproject_for_mileage_update(
        current_mileage=52_000,
        mileage_recorded_at=date(2026, 4, 1),
        next_due_mileage=60_000,
        annual_mileage_rate=20_000,
        time_due_date=date(2027, 1, 1),
    )

    assert pushed_later == date(2026, 8, 25)


def test_reproject_never_returns_later_than_time_based_due_date() -> None:
    constrained = reproject_for_mileage_update(
        current_mileage=50_500,
        mileage_recorded_at=date(2026, 4, 1),
        next_due_mileage=60_000,
        annual_mileage_rate=8_000,
        time_due_date=date(2026, 9, 1),
    )

    assert constrained == date(2026, 9, 1)


def test_reproject_with_no_mileage_schedule_returns_time_due_date() -> None:
    projected = reproject_for_mileage_update(
        current_mileage=52_000,
        mileage_recorded_at=date(2026, 4, 1),
        next_due_mileage=None,
        annual_mileage_rate=20_000,
        time_due_date=date(2026, 10, 1),
    )

    assert projected == date(2026, 10, 1)


def test_reproject_requires_time_due_date_when_mileage_due_not_set() -> None:
    with pytest.raises(ValueError):
        reproject_for_mileage_update(
            current_mileage=52_000,
            mileage_recorded_at=date(2026, 4, 1),
            next_due_mileage=None,
            annual_mileage_rate=20_000,
            time_due_date=None,
        )


def test_get_presets_gb_and_ie_policy_and_type_expectations() -> None:
    gb_presets = {preset.type: preset for preset in get_presets("GB")}
    ie_presets = {preset.type: preset for preset in get_presets("IE")}

    assert set(gb_presets) == {
        "mot",
        "road_tax",
        "insurance",
        "full_service",
        "oil_change",
        "brake_fluid",
        "cambelt",
    }
    assert set(ie_presets) == {
        "nct",
        "motor_tax",
        "insurance",
        "full_service",
        "oil_change",
        "brake_fluid",
        "cambelt",
    }

    for schedule_type in ("mot", "road_tax", "insurance"):
        assert gb_presets[schedule_type].roll_policy == RollPolicy.from_due_date

    for schedule_type in ("nct", "motor_tax", "insurance"):
        expected_policy = (
            RollPolicy.custom if schedule_type == "nct" else RollPolicy.from_due_date
        )
        assert ie_presets[schedule_type].roll_policy == expected_policy

    for schedule_type in ("full_service", "oil_change", "brake_fluid", "cambelt"):
        assert gb_presets[schedule_type].roll_policy == RollPolicy.from_completion
        assert ie_presets[schedule_type].roll_policy == RollPolicy.from_completion

    assert ie_presets["nct"].interval_months == 24
    assert ie_presets["nct"].interval_months_after_10y == 12
    assert ie_presets["nct"].renewal_strategy == "ie_nct"


def test_get_presets_normalizes_country_code() -> None:
    presets = get_presets(" gb ")
    assert len(presets) == 7


def test_get_presets_unknown_country_returns_empty() -> None:
    assert get_presets("FR") == []


def test_ie_nct_strategy_for_six_year_old_car_uses_24_month_interval() -> None:
    next_due_date, _ = project_next_due(
        completed_at=date(2026, 6, 20),
        completed_mileage=50_000,
        previous_due_date=date(2026, 7, 1),
        interval_months=24,
        interval_miles=None,
        annual_mileage_rate=8_000,
        roll_policy=RollPolicy.custom,
        renewal_strategy="ie_nct",
        car_first_registered=date(2020, 5, 1),
        early_renewal_grace_days=31,
    )

    assert next_due_date == date(2028, 7, 1)


def test_ie_nct_strategy_for_eleven_year_old_car_uses_12_month_interval() -> None:
    next_due_date, _ = project_next_due(
        completed_at=date(2026, 6, 20),
        completed_mileage=50_000,
        previous_due_date=date(2026, 7, 1),
        interval_months=24,
        interval_miles=None,
        annual_mileage_rate=8_000,
        roll_policy=RollPolicy.custom,
        renewal_strategy="ie_nct",
        car_first_registered=date(2015, 5, 1),
        early_renewal_grace_days=31,
    )

    assert next_due_date == date(2027, 7, 1)


def test_ie_nct_strategy_boundary_exactly_ten_years_uses_12_month_interval() -> None:
    next_due_date, _ = project_next_due(
        completed_at=date(2026, 5, 1),
        completed_mileage=50_000,
        previous_due_date=date(2026, 5, 15),
        interval_months=24,
        interval_miles=None,
        annual_mileage_rate=8_000,
        roll_policy=RollPolicy.custom,
        renewal_strategy="ie_nct",
        car_first_registered=date(2016, 5, 1),
        early_renewal_grace_days=31,
    )

    assert next_due_date == date(2027, 5, 15)


def test_validate_renewal_strategies_raises_for_unregistered_strategy(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        presets,
        "ALL_PRESETS",
        (
            Preset(
                type="dummy",
                label="Dummy",
                interval_months=12,
                interval_miles=None,
                roll_policy=RollPolicy.custom,
                country="GB",
                renewal_strategy="missing_strategy",
            ),
        ),
    )

    with pytest.raises(UnknownRenewalStrategy):
        validate_renewal_strategies()


def test_validate_renewal_strategies_passes_when_registered() -> None:
    validate_renewal_strategies()


def test_runtime_unknown_strategy_falls_back_and_reports_to_sentry(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: list[tuple[str, str | None]] = []

    def _capture_message(message: str, level: str | None = None) -> None:
        captured.append((message, level))

    monkeypatch.setattr(
        "app.services.maintenance.projection.sentry_sdk.capture_message",
        _capture_message,
    )

    next_due_date, _ = project_next_due(
        completed_at=date(2026, 5, 20),
        completed_mileage=20_000,
        previous_due_date=date(2026, 6, 1),
        interval_months=12,
        interval_miles=None,
        annual_mileage_rate=8_000,
        roll_policy=RollPolicy.custom,
        renewal_strategy="deleted_strategy_key",
        early_renewal_grace_days=31,
        schedule_id="schedule-123",
    )

    assert next_due_date == date(2027, 6, 1)
    assert len(captured) == 1
    assert "deleted_strategy_key" in captured[0][0]
    assert "schedule-123" in captured[0][0]
    assert captured[0][1] == "error"


def test_ie_nct_strategy_is_registered() -> None:
    assert "ie_nct" in RENEWAL_STRATEGIES