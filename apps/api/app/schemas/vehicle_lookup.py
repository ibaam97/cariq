from __future__ import annotations

from datetime import date

from pydantic import BaseModel, Field


class VehicleLookupIn(BaseModel):
    reg: str = Field(min_length=1, max_length=32)


class VehicleLookupResult(BaseModel):
    reg_normalised: str
    make: str | None = None
    model: str | None = None
    version: str | None = None
    reg_date: date | None = None
    year: int | None = None
    fuel_type: str | None = None
    body: str | None = None
    doors: int | None = None
    colour: str | None = None
    transmission: str | None = None
    engine_cc: int | None = None
    vin: str | None = None
    nct_expiry: date | None = None
    tax_expiry: date | None = None
    insurance_expiry: date | None = None
    has_legal_dates: bool
    data_age_warning: bool


class VehicleLookupUnavailable(BaseModel):
    reason: str
    remaining_user_lookups: int | None = None
