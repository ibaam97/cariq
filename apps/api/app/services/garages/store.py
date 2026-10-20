"""Garage search orchestration: query rounding, distance, sorting, call logging."""

from __future__ import annotations

import logging

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.constants import GARAGE_QUERY_ROUNDING_DECIMALS
from app.models import ExternalAPICall
from app.schemas.garages import GarageResult, GarageSearchUnavailable
from app.services.garages.geo import haversine_distance_m
from app.services.garages.places_client import PlacesProvider
from app.services.garages.provider import (
    AttemptRecorder,
    GarageProvider,
    GarageProviderError,
    ProviderAttempt,
)

logger = logging.getLogger(__name__)

OPERATION_SEARCH_NEARBY = "search_nearby"

# Results are deliberately NOT cached or persisted. Google's Places terms forbid
# pre-fetching, caching, or storing Places content (name, address, rating, phone,
# website, hours); only place_id is exempt. Cost is controlled by the field mask and
# by the per-user rate limit + global daily spend cap on the search endpoint. At beta
# scale we sit inside the per-SKU free threshold, so a response cache bought little
# while risking compliance.


def rounded_centre(lat: float, lng: float) -> tuple[float, float]:
    # `+ 0.0` normalises -0.0 to 0.0.
    return (
        round(lat, GARAGE_QUERY_ROUNDING_DECIMALS) + 0.0,
        round(lng, GARAGE_QUERY_ROUNDING_DECIMALS) + 0.0,
    )


def _with_distances(results: list[GarageResult], lat: float, lng: float) -> list[GarageResult]:
    # Computed here, not per provider: no garage API returns distance from our centre.
    with_distance = [
        result.model_copy(
            update={
                "distance_m": (
                    haversine_distance_m(lat, lng, result.lat, result.lng)
                    if result.lat is not None and result.lng is not None
                    else None
                )
            }
        )
        for result in results
    ]
    return sorted(with_distance, key=lambda r: (r.distance_m is None, r.distance_m or 0.0))


def _attempt_recorder(db: AsyncSession, service: str) -> AttemptRecorder:
    async def record(attempt: ProviderAttempt) -> None:
        # Best-effort: a failure to write the audit row must never break the search.
        try:
            db.add(
                ExternalAPICall(
                    service=service,
                    operation=attempt.operation,
                    status_code=attempt.status_code,
                    latency_ms=attempt.latency_ms,
                    status=attempt.status,
                    error_type=attempt.error_type,
                )
            )
            await db.commit()
        except SQLAlchemyError:
            await db.rollback()
            logger.warning("Failed to record %s external_api_calls row", service, exc_info=True)

    return record


async def geocode_location(
    db: AsyncSession,
    query: str,
    *,
    provider: GarageProvider,
) -> tuple[float, float, str] | GarageSearchUnavailable | None:
    try:
        return await provider.geocode(
            query,
            on_attempt=_attempt_recorder(db, provider.name),
        )
    except GarageProviderError:
        logger.warning("Garage provider %s geocoding failed", provider.name, exc_info=True)
        return GarageSearchUnavailable(reason="search_failed")


async def find_garages(
    db: AsyncSession,
    lat: float,
    lng: float,
    radius_m: int,
    *,
    provider: GarageProvider | None = None,
) -> list[GarageResult] | GarageSearchUnavailable:
    if not settings.google_places_enabled:
        return GarageSearchUnavailable(reason="disabled")

    resolved_provider = provider or PlacesProvider()
    # Send a ~1.1km-rounded centre so the user's precise location never leaves our
    # server. Distances still use the caller's real position.
    query_lat, query_lng = rounded_centre(lat, lng)
    try:
        results = await resolved_provider.search_nearby(
            lat=query_lat,
            lng=query_lng,
            radius_m=radius_m,
            on_attempt=_attempt_recorder(db, resolved_provider.name),
        )
    except GarageProviderError:
        logger.warning("Garage provider %s search failed", resolved_provider.name, exc_info=True)
        return GarageSearchUnavailable(reason="search_failed")
    return _with_distances(results, lat, lng)
