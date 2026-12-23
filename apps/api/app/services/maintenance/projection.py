from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, timedelta
from enum import StrEnum

import sentry_sdk
from dateutil.relativedelta import relativedelta


class RollPolicy(StrEnum):
    from_completion = "from_completion"
    from_due_date = "from_due_date"
    custom = "custom"


class UnknownRenewalStrategy(ValueError):
    pass


@dataclass(frozen=True)
class RenewalInput:
    completed_at: date
    completed_mileage: int | None
    previous_due_date: date | None
    interval_months: int | None
    interval_miles: int | None
    annual_mileage_rate: int
    early_renewal_grace_days: int
    car_first_registered: date | None
    today: date


def _resolve_due_date_anchor(
    *,
    completed_at: date,
    previous_due_date: date | None,
    early_renewal_grace_days: int,
) -> date:
    if previous_due_date is None:
        return completed_at

    earliest_preserve_date = previous_due_date - timedelta(days=early_renewal_grace_days)
    if earliest_preserve_date <= completed_at <= previous_due_date:
        return previous_due_date

    return completed_at


def _project_from_anchor(
    *,
    anchor: date,
    completed_at: date,
    completed_mileage: int | None,
    interval_months: int | None,
    interval_miles: int | None,
    annual_mileage_rate: int,
) -> tuple[date, int | None]:
    if interval_months is None and interval_miles is None:
        raise ValueError("at least one interval is required")

    time_due = (
        anchor + relativedelta(months=interval_months)
        if interval_months is not None
        else None
    )

    next_due_mileage: int | None = None
    mileage_due: date | None = None
    if interval_miles is not None and completed_mileage is not None:
        if annual_mileage_rate <= 0:
            raise ValueError("annual_mileage_rate must be > 0 when projecting mileage")
        next_due_mileage = completed_mileage + interval_miles
        days = (interval_miles / annual_mileage_rate) * 365
        mileage_due = completed_at + timedelta(days=round(days))

    due_candidates = [d for d in (time_due, mileage_due) if d is not None]
    if not due_candidates:
        raise ValueError("could not compute due date")

    return min(due_candidates), next_due_mileage


def _project_ie_nct(data: RenewalInput) -> tuple[date, int | None]:
    if data.car_first_registered is None:
        raise ValueError("car_first_registered is required for ie_nct renewal strategy")

    ten_year_anniversary = data.car_first_registered + relativedelta(years=10)
    interval_months = 24 if data.completed_at < ten_year_anniversary else 12
    anchor = _resolve_due_date_anchor(
        completed_at=data.completed_at,
        previous_due_date=data.previous_due_date,
        early_renewal_grace_days=data.early_renewal_grace_days,
    )
    return _project_from_anchor(
        anchor=anchor,
        completed_at=data.completed_at,
        completed_mileage=data.completed_mileage,
        interval_months=interval_months,
        interval_miles=data.interval_miles,
        annual_mileage_rate=data.annual_mileage_rate,
    )


# Data first. A strategy is only justified when the rule needs inputs beyond
# (completed_at, previous_due_date, intervals).
RENEWAL_STRATEGIES: dict[str, Callable[[RenewalInput], tuple[date, int | None]]] = {
    "ie_nct": _project_ie_nct,
}


def project_next_due(
    *,
    completed_at: date,
    completed_mileage: int | None,
    previous_due_date: date | None,
    interval_months: int | None,
    interval_miles: int | None,
    annual_mileage_rate: int,
    roll_policy: RollPolicy,
    renewal_strategy: str | None = None,
    car_first_registered: date | None = None,
    today: date | None = None,
    early_renewal_grace_days: int = 31,
    schedule_id: str | None = None,
) -> tuple[date, int | None]:
    effective_today = today or completed_at

    if roll_policy is RollPolicy.custom:
        strategy = RENEWAL_STRATEGIES.get(renewal_strategy or "")
        renewal_input = RenewalInput(
            completed_at=completed_at,
            completed_mileage=completed_mileage,
            previous_due_date=previous_due_date,
            interval_months=interval_months,
            interval_miles=interval_miles,
            annual_mileage_rate=annual_mileage_rate,
            early_renewal_grace_days=early_renewal_grace_days,
            car_first_registered=car_first_registered,
            today=effective_today,
        )
        if strategy is not None:
            return strategy(renewal_input)

        schedule_ref = schedule_id or "<unknown>"
        sentry_sdk.capture_message(
            f"Unknown renewal_strategy '{renewal_strategy}' on schedule "
            f"{schedule_ref}; fell back to anchor+grace",
            level="error",
        )
        # Fallback + alarm, never fallback + silence.
        roll_policy = RollPolicy.from_due_date

    anchor = completed_at
    if roll_policy is RollPolicy.from_due_date:
        anchor = _resolve_due_date_anchor(
            completed_at=completed_at,
            previous_due_date=previous_due_date,
            early_renewal_grace_days=early_renewal_grace_days,
        )

    return _project_from_anchor(
        anchor=anchor,
        completed_at=completed_at,
        completed_mileage=completed_mileage,
        interval_months=interval_months,
        interval_miles=interval_miles,
        annual_mileage_rate=annual_mileage_rate,
    )


def reproject_for_mileage_update(
    *,
    current_mileage: int,
    mileage_recorded_at: date,
    next_due_mileage: int | None,
    annual_mileage_rate: int,
    time_due_date: date | None,
) -> date:
    if next_due_mileage is None:
        if time_due_date is None:
            raise ValueError("time_due_date is required when next_due_mileage is not set")
        return time_due_date

    if annual_mileage_rate <= 0:
        raise ValueError("annual_mileage_rate must be > 0 when reprojection uses mileage")

    miles_remaining = next_due_mileage - current_mileage
    days = (miles_remaining / annual_mileage_rate) * 365
    mileage_due_date = mileage_recorded_at + timedelta(days=round(days))

    if time_due_date is not None:
        return min(mileage_due_date, time_due_date)
    return mileage_due_date