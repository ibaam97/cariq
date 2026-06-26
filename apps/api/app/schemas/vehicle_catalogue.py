"""Vehicle catalogue response schemas."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class VehicleModelDetails(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    make: str
    model: str
    body_type: str | None
    vehicle_category: str | None
    fuel_types: list[str]
    transmission_options: list[str]
    drivetrain_options: list[str]
    production_start_year: int | None
    production_end_year: int | None
    country_of_origin: str | None
