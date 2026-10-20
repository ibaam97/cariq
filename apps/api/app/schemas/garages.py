from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class GarageSearchUnavailable(BaseModel):
    reason: Literal["disabled", "search_failed", "location_not_found"]


class GarageResult(BaseModel):
    place_id: str
    name: str
    address: str | None = None
    lat: float | None = None
    lng: float | None = None
    rating: float | None = None
    rating_count: int | None = None
    open_now: bool | None = None
    phone: str | None = None
    website: str | None = None
    distance_m: float | None = None


class GarageSearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)
    query: str | None = Field(default=None, min_length=1, max_length=200)
    diagnosis_id: UUID | None = None


class SearchCentre(BaseModel):
    lat: float
    lng: float
    label: str | None = None


class DiagnosisGarageContext(BaseModel):
    likely_cause: str
    safety_critical: bool


class GarageSearchResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    garages: list[GarageResult]
    search_centre: SearchCentre
    radius_m: int
    diagnosis_context: DiagnosisGarageContext | None
