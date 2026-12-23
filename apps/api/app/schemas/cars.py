from __future__ import annotations

from datetime import date, datetime
from enum import StrEnum
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class FuelType(StrEnum):
    petrol = "petrol"
    diesel = "diesel"
    hybrid = "hybrid"
    phev = "phev"
    ev = "ev"


class Transmission(StrEnum):
    manual = "manual"
    automatic = "automatic"
    dct = "dct"
    cvt = "cvt"
    single_speed = "single_speed"


class Drivetrain(StrEnum):
    fwd = "fwd"
    rwd = "rwd"
    awd = "awd"


class CarCreate(BaseModel):
    make: str = Field(min_length=1)
    model: str = Field(min_length=1)
    year: int
    mileage: int | None = Field(default=None, ge=0)
    annual_mileage_rate: int | None = Field(default=None, ge=1)
    fuel_type: FuelType
    transmission: Transmission | None = None
    drivetrain: Drivetrain | None = None
    last_service_date: date | None = None
    tyre_date: date | None = None
    nct_mot_due: date | None = None

    @field_validator("year")
    @classmethod
    def validate_year(cls, value: int) -> int:
        current_year = date.today().year
        if value < 1980 or value > current_year + 1:
            raise ValueError("year must be between 1980 and next calendar year")
        return value


class CarUpdate(BaseModel):
    make: str | None = Field(default=None, min_length=1)
    model: str | None = Field(default=None, min_length=1)
    year: int | None = None
    mileage: int | None = Field(default=None, ge=0)
    annual_mileage_rate: int | None = Field(default=None, ge=1)
    fuel_type: FuelType | None = None
    transmission: Transmission | None = None
    drivetrain: Drivetrain | None = None
    last_service_date: date | None = None
    tyre_date: date | None = None
    nct_mot_due: date | None = None

    @field_validator("year")
    @classmethod
    def validate_year(cls, value: int | None) -> int | None:
        if value is None:
            return None
        current_year = date.today().year
        if value < 1980 or value > current_year + 1:
            raise ValueError("year must be between 1980 and next calendar year")
        return value

    @model_validator(mode="after")
    def validate_patch(self) -> CarUpdate:
        if not self.model_fields_set or all(
            getattr(self, field) is None for field in self.model_fields_set
        ):
            raise ValueError("at least one field must be provided")
        return self


class CarRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    make: str
    model: str
    year: int
    mileage: int | None
    annual_mileage_rate: int | None
    fuel_type: FuelType
    transmission: Transmission | None
    drivetrain: Drivetrain | None
    last_service_date: date | None
    tyre_date: date | None
    nct_mot_due: date | None
    created_at: datetime
    updated_at: datetime