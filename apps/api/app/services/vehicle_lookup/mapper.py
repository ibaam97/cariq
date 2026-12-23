from __future__ import annotations

from datetime import date
from typing import Any

from app.schemas.vehicle_lookup import VehicleLookupResult


def _first(*values: object) -> object | None:
    return next((value for value in values if value not in (None, "")), None)


def _text(*values: object) -> str | None:
    return next((value for value in values if isinstance(value, str) and value), None)


def _mapping(raw: dict[str, object], key: str) -> dict[str, Any]:
    value = raw.get(key)
    return value if isinstance(value, dict) else {}


def _date(value: object | None) -> date | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        return date.fromisoformat(value[:10])
    except ValueError:
        return None


def _integer(value: object | None) -> int | None:
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.isdigit():
        return int(value)
    return None


def _normalise_transmission(value: object | None) -> str | None:
    if not isinstance(value, str) or not value:
        return None
    cleaned = value.strip()
    if cleaned.upper() == "A":
        return "Automatic"
    if cleaned.upper() == "M":
        return "Manual"
    return cleaned


def map_identity_response(raw: dict[str, object], *, reg_normalised: str) -> VehicleLookupResult:
    vehicle = _mapping(raw, "vehicle")

    reg_date = _date(_first(vehicle.get("reg_date"), vehicle.get("reg_date_ie")))
    nct_expiry = _date(vehicle.get("NCT_expiry_date"))
    tax_expiry = _date(vehicle.get("tax_expiry_date"))
    insurance_expiry = _date(vehicle.get("insuranceExpDate"))
    expiry_dates = (nct_expiry, tax_expiry, insurance_expiry)

    has_legal_dates = any(expiry is not None for expiry in expiry_dates)
    data_age_warning = any(expiry is not None and expiry < date.today() for expiry in expiry_dates)

    return VehicleLookupResult(
        reg_normalised=reg_normalised,
        make=_text(vehicle.get("make")),
        model=_text(vehicle.get("model")),
        version=_text(vehicle.get("version")),
        reg_date=reg_date,
        year=_integer(vehicle.get("year_of_manufacture")) or (reg_date.year if reg_date else None),
        fuel_type=_text(vehicle.get("fuel"), vehicle.get("fuel_type")),
        body=_text(vehicle.get("body"), vehicle.get("body_type")),
        doors=_integer(vehicle.get("doors")),
        colour=_text(vehicle.get("colour"), vehicle.get("color")),
        transmission=_normalise_transmission(_first(vehicle.get("transmission"))),
        engine_cc=_integer(_first(vehicle.get("engine_cc"), vehicle.get("engineCc"))),
        vin=_text(vehicle.get("chassis_no"), vehicle.get("vin"), vehicle.get("VIN")),
        nct_expiry=nct_expiry,
        tax_expiry=tax_expiry,
        insurance_expiry=insurance_expiry,
        has_legal_dates=has_legal_dates,
        data_age_warning=data_age_warning,
    )
