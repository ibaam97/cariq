"""Authenticated garage search endpoint."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.config import settings
from app.db.session import get_db
from app.models import DiagnosisResultRecord
from app.schemas.garages import (
    DiagnosisGarageContext,
    GarageSearchRequest,
    GarageSearchResponse,
    GarageSearchUnavailable,
    SearchCentre,
)
from app.services.diagnosis.store import get_diagnosis_for_user
from app.services.garages.places_client import PlacesProvider
from app.services.garages.provider import GarageProvider
from app.services.garages.rate_limit import (
    GarageSearchRateLimitExceeded,
    reserve_garage_search,
)
from app.services.garages.search import search_nearby_garages
from app.services.garages.store import geocode_location

router = APIRouter(prefix="/garages", tags=["garages"])


def get_garage_provider() -> GarageProvider:
    return PlacesProvider()


@router.post("/search", response_model=GarageSearchResponse)
async def search_garages(
    request: GarageSearchRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
    user_id: Annotated[str, Depends(get_current_user)],
    provider: Annotated[GarageProvider, Depends(get_garage_provider)],
) -> GarageSearchResponse:
    has_gps = request.lat is not None and request.lng is not None
    has_partial_gps = (request.lat is None) != (request.lng is None)
    has_query = request.query is not None
    if has_partial_gps or has_gps == has_query:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Provide either both lat/lng or a query, but not both.",
        )
    if request.query is not None and not request.query.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Location query must not be empty.",
        )
    diagnosis_context = await _diagnosis_context(db, user_id, request.diagnosis_id)

    if not settings.google_places_enabled:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Garage search is currently unavailable.",
        )

    try:
        await reserve_garage_search(db, user_id)
    except GarageSearchRateLimitExceeded as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many garage searches. Please try again later.",
        ) from exc

    label: str | None = None
    if request.query is not None:
        geocoded = await geocode_location(db, request.query.strip(), provider=provider)
        if isinstance(geocoded, GarageSearchUnavailable):
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Garage location lookup is temporarily unavailable.",
            )
        if geocoded is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Could not find that location. Try a nearby town or postcode.",
            )
        lat, lng, label = geocoded
    else:
        assert request.lat is not None and request.lng is not None
        lat, lng = request.lat, request.lng

    garages, radius_m = await search_nearby_garages(
        db,
        lat=lat,
        lng=lng,
        provider=provider,
    )
    if isinstance(garages, GarageSearchUnavailable):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Garage search is temporarily unavailable.",
        )

    return GarageSearchResponse(
        garages=garages,
        search_centre=SearchCentre(lat=lat, lng=lng, label=label),
        radius_m=radius_m,
        diagnosis_context=diagnosis_context,
    )


async def _diagnosis_context(
    db: AsyncSession,
    user_id: str,
    diagnosis_id: UUID | None,
) -> DiagnosisGarageContext | None:
    if diagnosis_id is None:
        return None

    diagnosis = await get_diagnosis_for_user(db, diagnosis_id, user_id)
    if diagnosis is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Diagnosis not found")

    result = await db.scalar(
        select(DiagnosisResultRecord).where(DiagnosisResultRecord.diagnosis_id == diagnosis.id)
    )
    if result is None:
        return None

    # Diagnosis data is display-only: Places categories cannot reliably match a
    # fault specialism, so the response is a factual directory, not a recommendation.
    return DiagnosisGarageContext(
        likely_cause=result.likely_cause,
        safety_critical=result.safety_critical,
    )
