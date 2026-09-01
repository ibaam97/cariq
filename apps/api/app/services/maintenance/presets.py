from __future__ import annotations

from pydantic import BaseModel

from app.services.maintenance.projection import (
    RENEWAL_STRATEGIES,
    RollPolicy,
    UnknownRenewalStrategy,
)


# Pre-ticked in the onboarding checklist. Server-owned: the client never decides this.
_SUGGESTED_TYPES = frozenset(
    {
        "mot",
        "nct",
        "insurance",
        "road_tax",
        "motor_tax",
        "full_service",
        "oil_change",
    }
)


class Preset(BaseModel):
    type: str
    label: str
    interval_months: int | None
    interval_miles: int | None
    roll_policy: RollPolicy
    country: str
    interval_months_after_10y: int | None = None
    early_renewal_grace_days: int | None = None
    renewal_strategy: str | None = None

    @property
    def suggested(self) -> bool:
        return self.type in _SUGGESTED_TYPES


_GB_PRESETS: tuple[Preset, ...] = (
    Preset(
        type="mot",
        label="MOT",
        interval_months=12,
        interval_miles=None,
        roll_policy=RollPolicy.from_due_date,
        country="GB",
        early_renewal_grace_days=31,
    ),
    Preset(
        type="road_tax",
        label="Road tax",
        interval_months=12,
        interval_miles=None,
        roll_policy=RollPolicy.from_due_date,
        country="GB",
        early_renewal_grace_days=31,
    ),
    Preset(
        type="insurance",
        label="Insurance",
        interval_months=12,
        interval_miles=None,
        roll_policy=RollPolicy.from_due_date,
        country="GB",
        early_renewal_grace_days=31,
    ),
    Preset(
        type="full_service",
        label="Full service",
        interval_months=12,
        interval_miles=10000,
        roll_policy=RollPolicy.from_completion,
        country="GB",
        early_renewal_grace_days=None,
    ),
    Preset(
        type="oil_change",
        label="Oil change",
        interval_months=12,
        interval_miles=10000,
        roll_policy=RollPolicy.from_completion,
        country="GB",
        early_renewal_grace_days=None,
    ),
    Preset(
        type="brake_fluid",
        label="Brake fluid",
        interval_months=24,
        interval_miles=None,
        roll_policy=RollPolicy.from_completion,
        country="GB",
        early_renewal_grace_days=None,
    ),
    Preset(
        type="cambelt",
        label="Cambelt",
        interval_months=60,
        interval_miles=70000,
        roll_policy=RollPolicy.from_completion,
        country="GB",
        early_renewal_grace_days=None,
    ),
)

_IE_PRESETS: tuple[Preset, ...] = (
    Preset(
        type="nct",
        label="NCT",
        interval_months=24,
        interval_miles=None,
        roll_policy=RollPolicy.custom,
        country="IE",
        interval_months_after_10y=12,
        early_renewal_grace_days=31,
        renewal_strategy="ie_nct",
    ),
    Preset(
        type="motor_tax",
        label="Motor tax",
        interval_months=12,
        interval_miles=None,
        roll_policy=RollPolicy.from_due_date,
        country="IE",
        early_renewal_grace_days=31,
    ),
    Preset(
        type="insurance",
        label="Insurance",
        interval_months=12,
        interval_miles=None,
        roll_policy=RollPolicy.from_due_date,
        country="IE",
        early_renewal_grace_days=31,
    ),
    Preset(
        type="full_service",
        label="Full service",
        interval_months=12,
        interval_miles=10000,
        roll_policy=RollPolicy.from_completion,
        country="IE",
        early_renewal_grace_days=None,
    ),
    Preset(
        type="oil_change",
        label="Oil change",
        interval_months=12,
        interval_miles=10000,
        roll_policy=RollPolicy.from_completion,
        country="IE",
        early_renewal_grace_days=None,
    ),
    Preset(
        type="brake_fluid",
        label="Brake fluid",
        interval_months=24,
        interval_miles=None,
        roll_policy=RollPolicy.from_completion,
        country="IE",
        early_renewal_grace_days=None,
    ),
    Preset(
        type="cambelt",
        label="Cambelt",
        interval_months=60,
        interval_miles=70000,
        roll_policy=RollPolicy.from_completion,
        country="IE",
        early_renewal_grace_days=None,
    ),
)

_PRESETS_BY_COUNTRY: dict[str, tuple[Preset, ...]] = {
    "GB": _GB_PRESETS,
    "IE": _IE_PRESETS,
}

ALL_PRESETS: tuple[Preset, ...] = _GB_PRESETS + _IE_PRESETS


# TODO: uk_road_tax stays on generic from_due_date for now because monthly-period
# anchoring rules need calendar period semantics beyond this generic model.
def get_presets(country: str) -> list[Preset]:
    normalized = country.strip().upper()
    return list(_PRESETS_BY_COUNTRY.get(normalized, ()))


def validate_renewal_strategies() -> None:
    """Every preset strategy key must resolve to a registered function."""
    missing = {
        p.renewal_strategy
        for p in ALL_PRESETS
        if p.renewal_strategy and p.renewal_strategy not in RENEWAL_STRATEGIES
    }
    if missing:
        raise UnknownRenewalStrategy(
            f"Presets reference unregistered renewal strategies: {sorted(missing)}"
        )