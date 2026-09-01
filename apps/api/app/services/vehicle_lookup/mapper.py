from __future__ import annotations

from datetime import date
from typing import Any

from app.schemas.vehicle_lookup import VehicleLookupResult


def _first(*values: object) -> object | None:
    return next((value for value in values if value not in (None, "")), None)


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


def map_identity_response(raw: dict[str, object], *, reg_normalised: str) -> VehicleLookupResult:
    vehicle = _mapping(raw, "vehicle")
    nvdf = _mapping(raw, "nvdf")

    reg_date = _date(
        _first(vehicle.get("regDate"), nvdf.get("regDate"), nvdf.get("regDateIe"))
    )
    nct_expiry = _date(_first(vehicle.get("NCTExpiryDate"), nvdf.get("nctExpDate")))
    tax_expiry = _date(_first(vehicle.get("taxExpiryDate"), nvdf.get("taxExpDate")))
    insurance_expiry = _date(nvdf.get("insuranceExpDate"))
    expiry_dates = (nct_expiry, tax_expiry, insurance_expiry)

    return VehicleLookupResult(
        reg_normalised=reg_normalised,
        make=_first(vehicle.get("make"), nvdf.get("make")),
        model=_first(vehicle.get("model"), nvdf.get("model")),
        version=_first(vehicle.get("version"), nvdf.get("version")),
        reg_date=reg_date,
        year=_integer(_first(vehicle.get("year"), nvdf.get("year")))
        or (reg_date.year if reg_date else None),
        fuel_type=_first(
            vehicle.get("fuel"), vehicle.get("fuelType"), nvdf.get("fuel"), nvdf.get("fuelType")
        ),
        body=_first(
            vehicle.get("body"), vehicle.get("bodyType"), nvdf.get("body"), nvdf.get("bodyType")
        ),
        doors=_integer(_first(vehicle.get("doors"), nvdf.get("doors"))),
        colour=_first(
            vehicle.get("colour"), vehicle.get("color"), nvdf.get("colour"), nvdf.get("color")
        ),
        transmission=_first(vehicle.get("transmission"), nvdf.get("transmission")),
        engine_cc=_integer(
            _first(
                vehicle.get("engineCc"),
                vehicle.get("engineCC"),
                nvdf.get("engineCc"),
                nvdf.get("engineCC"),
            )
        ),
        vin=_first(vehicle.get("vin"), vehicle.get("VIN"), nvdf.get("vin"), nvdf.get("VIN")),
        nct_expiry=nct_expiry,
        tax_expiry=tax_expiry,
        insurance_expiry=insurance_expiry,
        data_age_warning=any(
            expiry is not None and expiry < date.today() for expiry in expiry_dates
        ),
    )