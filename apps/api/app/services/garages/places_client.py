"""Google Places API (New) provider. Server-side only.

Everything Google-specific lives in this module: endpoint, headers, field mask,
request body, response shape, mapping, and retry policy.

"""

from __future__ import annotations

import asyncio
import json
import logging
from pathlib import Path
from time import perf_counter
from typing import Literal
from urllib.parse import quote

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.core.config import settings
from app.core.constants import PLACES_REQUEST_TIMEOUT_S, PLACES_RETRY_BACKOFF_S
from app.schemas.garages import GarageResult
from app.services.garages.provider import AttemptRecorder, GarageProviderError, ProviderAttempt

logger = logging.getLogger(__name__)

# Google Maps Platform ToS:
#   - place_id          -> cacheable indefinitely
#   - lat/lng           -> cacheable up to 30 days
#   - name, address, rating, hours, phone, website -> NO caching exception
#   - separately: must not use the API to build a POI database
# Therefore: no response cache. Searches are live. Persist place_id only.
PROVIDER_NAME = "google_places"
PLACES_NEARBY_URL = "https://places.googleapis.com/v1/places:searchNearby"
PLACES_TEXT_SEARCH_URL = "https://places.googleapis.com/v1/places:searchText"
PLACES_DETAILS_URL = "https://places.googleapis.com/v1/places"
PLACES_INCLUDED_TYPES = ["car_repair"]
FIXTURE_PATH = Path(__file__).parents[3] / "tests" / "fixtures" / "places_nearby_garages.json"
MAX_ATTEMPTS = 2

# PRICING CONTROL — review any change here like a schema change.
# Places (New) bills each call at the HIGHEST SKU tier of any field requested, so a
# single extra field reprices every search. There is no flat monthly credit since
# March 2025; free usage is per-SKU thresholds.
# rating/userRatingCount are a deliberate cost decision: they push us to the richer
# SKU tier, accepted because a garage list without ratings is much weaker.
# Nearby/Text Search masks use the `places.` prefix; Place Details masks do NOT.
# Never copy this mask to another endpoint.
FIELD_MASK = ",".join(
    [
        "places.id",
        "places.displayName",
        "places.formattedAddress",
        "places.location",
        "places.rating",
        "places.userRatingCount",
        "places.currentOpeningHours.openNow",
        "places.nationalPhoneNumber",
        "places.websiteUri",
    ]
)

# PRICING CONTROL — review changes like a schema change. Place Details has its own
# SKU billing and its field mask does NOT use the Nearby Search `places.` prefix.
# rating/userRatingCount are a deliberate richer-SKU cost decision, matching search.
# Never copy this mask to Nearby Search or another endpoint.
DETAILS_FIELD_MASK = ",".join(
    [
        "id",
        "displayName",
        "formattedAddress",
        "location",
        "rating",
        "userRatingCount",
        "currentOpeningHours.openNow",
        "nationalPhoneNumber",
        "websiteUri",
    ]
)

# PRICING CONTROL — Text Search is a separate billable call; keep this to the
# minimum fields needed to centre a search. Text Search uses the `places.` prefix,
# unlike Place Details. Do not add fields without reviewing the per-call SKU cost.
TEXT_SEARCH_FIELD_MASK = "places.location,places.formattedAddress"


class PlacesClientError(GarageProviderError):
    def __init__(self, message: str, *, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


class _DisplayName(BaseModel):
    text: str


class _Location(BaseModel):
    latitude: float | None = None
    longitude: float | None = None


class _OpeningHours(BaseModel):
    open_now: bool | None = Field(default=None, alias="openNow")


class _Place(BaseModel):
    model_config = ConfigDict(strict=True)

    id: str
    display_name: _DisplayName = Field(alias="displayName")
    formatted_address: str | None = Field(default=None, alias="formattedAddress")
    location: _Location | None = None
    rating: float | None = None
    user_rating_count: int | None = Field(default=None, alias="userRatingCount")
    current_opening_hours: _OpeningHours | None = Field(default=None, alias="currentOpeningHours")
    national_phone_number: str | None = Field(default=None, alias="nationalPhoneNumber")
    website_uri: str | None = Field(default=None, alias="websiteUri")


class _NearbyResponse(BaseModel):
    # Nearby Search omits `places` altogether when nothing matches (e.g. rural areas).
    places: list[_Place] = Field(default_factory=list)


class _TextSearchPlace(BaseModel):
    location: _Location
    formatted_address: str = Field(alias="formattedAddress")


class _TextSearchResponse(BaseModel):
    places: list[_TextSearchPlace] = Field(default_factory=list)


def map_nearby_response(raw: dict[str, object]) -> list[GarageResult]:
    """Pure raw -> domain mapping. distance_m is left for the orchestrator."""
    response = _NearbyResponse.model_validate(raw)
    return [_place_to_result(place) for place in response.places]


def map_place(raw: dict[str, object]) -> GarageResult:
    """Map a Places Nearby or Place Details object to our provider-neutral domain type."""
    return _place_to_result(_Place.model_validate(raw))


def _place_to_result(place: _Place) -> GarageResult:
    return GarageResult(
        place_id=place.id,
        name=place.display_name.text,
        address=place.formatted_address,
        lat=place.location.latitude if place.location is not None else None,
        lng=place.location.longitude if place.location is not None else None,
        rating=place.rating,
        rating_count=place.user_rating_count,
        open_now=(
            place.current_opening_hours.open_now
            if place.current_opening_hours is not None
            else None
        ),
        phone=place.national_phone_number,
        website=place.website_uri,
    )


def _request_body(lat: float, lng: float, radius_m: int) -> dict[str, object]:
    return {
        "includedTypes": PLACES_INCLUDED_TYPES,
        "maxResultCount": settings.places_max_results,
        "rankPreference": "DISTANCE",
        "locationRestriction": {
            "circle": {
                "center": {"latitude": lat, "longitude": lng},
                "radius": float(radius_m),
            }
        },
    }


async def _post_with_retry(
    http_client: httpx.AsyncClient,
    url: str,
    body: dict[str, object],
    on_attempt: AttemptRecorder,
    *,
    field_mask: str = FIELD_MASK,
    operation: Literal["search_nearby", "geocode"] = "search_nearby",
) -> dict[str, object]:
    headers = {
        "X-Goog-Api-Key": settings.google_places_api_key,
        "X-Goog-FieldMask": field_mask,
    }
    # Unlike MotorCheck (where a retry could burn an irreplaceable lookup unit), a
    # Places retry costs cents, so one retry on transport errors or 5xx is worth it.
    for attempt in range(1, MAX_ATTEMPTS + 1):
        if attempt > 1:
            await asyncio.sleep(PLACES_RETRY_BACKOFF_S)
        started_at = perf_counter()
        try:
            response = await http_client.post(
                url, json=body, headers=headers, timeout=PLACES_REQUEST_TIMEOUT_S
            )
        except httpx.TransportError as exc:
            await on_attempt(
                ProviderAttempt(
                    status_code=None,
                    latency_ms=int((perf_counter() - started_at) * 1000),
                    status="failed",
                    error_type=type(exc).__name__,
                    operation=operation,
                )
            )
            if attempt < MAX_ATTEMPTS:
                continue
            raise PlacesClientError("Places request failed") from exc

        latency_ms = int((perf_counter() - started_at) * 1000)
        if response.is_server_error:
            await on_attempt(
                ProviderAttempt(
                    response.status_code, latency_ms, "failed", "server_error", operation=operation
                )
            )
            if attempt < MAX_ATTEMPTS:
                continue
            raise PlacesClientError(
                f"Places returned HTTP {response.status_code}", status_code=response.status_code
            )
        if response.is_error:
            await on_attempt(
                ProviderAttempt(
                    response.status_code, latency_ms, "failed", "client_error", operation=operation
                )
            )
            raise PlacesClientError(
                f"Places returned HTTP {response.status_code}", status_code=response.status_code
            )

        try:
            payload = response.json()
        except json.JSONDecodeError as exc:
            await on_attempt(
                ProviderAttempt(
                    response.status_code, latency_ms, "failed", "invalid_json", operation=operation
                )
            )
            raise PlacesClientError(
                "Places returned invalid JSON", status_code=response.status_code
            ) from exc
        if not isinstance(payload, dict):
            await on_attempt(
                ProviderAttempt(
                    response.status_code,
                    latency_ms,
                    "failed",
                    "invalid_payload",
                    operation=operation,
                )
            )
            raise PlacesClientError(
                "Places returned an invalid payload", status_code=response.status_code
            )
        await on_attempt(
            ProviderAttempt(response.status_code, latency_ms, "succeeded", operation=operation)
        )
        return payload

    raise AssertionError("unreachable: retry loop always returns or raises")


class PlacesProvider:
    def __init__(self, *, client: httpx.AsyncClient | None = None) -> None:
        self._client = client
        self._use_fixture = settings.google_places_use_fixture
        self.name = PROVIDER_NAME

    async def search_nearby(
        self,
        *,
        lat: float,
        lng: float,
        radius_m: int,
        on_attempt: AttemptRecorder,
    ) -> list[GarageResult]:
        raw = await self._fetch(lat, lng, radius_m, on_attempt)
        try:
            return map_nearby_response(raw)
        except ValidationError as exc:
            raise PlacesClientError("Places returned an unexpected response shape") from exc

    async def geocode(
        self,
        query: str,
        *,
        on_attempt: AttemptRecorder,
    ) -> tuple[float, float, str] | None:
        if self._use_fixture:
            logger.info("Google Places fixture mode is active; geocoding makes no network call")
            return None

        # This is a second billable provider call in text mode. We deliberately do
        # not persist these coordinates; they are used only for this live search.
        body: dict[str, object] = {
            "textQuery": query,
            "includedRegionCodes": ["IE", "GB"],
            "locationBias": {
                "rectangle": {
                    "low": {"latitude": 49.8, "longitude": -11.0},
                    "high": {"latitude": 60.9, "longitude": 2.0},
                }
            },
        }
        raw = await self._request_json(
            PLACES_TEXT_SEARCH_URL,
            body,
            on_attempt,
            field_mask=TEXT_SEARCH_FIELD_MASK,
            operation="geocode",
        )
        try:
            response = _TextSearchResponse.model_validate(raw)
        except ValidationError as exc:
            raise PlacesClientError("Places returned an unexpected geocoding response") from exc
        for place in response.places:
            if place.location.latitude is not None and place.location.longitude is not None:
                return (
                    place.location.latitude,
                    place.location.longitude,
                    place.formatted_address,
                )
        return None

    async def get_details(
        self,
        place_id: str,
        *,
        on_attempt: AttemptRecorder,
    ) -> GarageResult | None:
        if self._use_fixture:
            logger.info("Google Places fixture mode is active; no network call, no spend")
            fixture: dict[str, object] = json.loads(FIXTURE_PATH.read_text())
            places = fixture.get("places", [])
            if isinstance(places, list):
                for place in places:
                    if isinstance(place, dict) and place.get("id") == place_id:
                        try:
                            return map_place(place)
                        except ValidationError as exc:
                            raise PlacesClientError(
                                "Places fixture returned an unexpected response shape"
                            ) from exc
            return None

        url = f"{PLACES_DETAILS_URL}/{quote(place_id, safe='')}"
        if self._client is not None:
            raw = await self._get_with_retry(self._client, url, on_attempt)
        else:
            async with httpx.AsyncClient(timeout=PLACES_REQUEST_TIMEOUT_S) as http_client:
                raw = await self._get_with_retry(http_client, url, on_attempt)
        if raw is None:
            return None
        try:
            return map_place(raw)
        except ValidationError as exc:
            raise PlacesClientError("Places returned an unexpected response shape") from exc

    async def _fetch(
        self, lat: float, lng: float, radius_m: int, on_attempt: AttemptRecorder
    ) -> dict[str, object]:
        if self._use_fixture:
            logger.info("Google Places fixture mode is active; no network call, no spend")
            fixture: dict[str, object] = json.loads(FIXTURE_PATH.read_text())
            return fixture

        body = _request_body(lat, lng, radius_m)
        return await self._request_json(
            PLACES_NEARBY_URL, body, on_attempt, field_mask=FIELD_MASK, operation="search_nearby"
        )

    async def _request_json(
        self,
        url: str,
        body: dict[str, object],
        on_attempt: AttemptRecorder,
        *,
        field_mask: str,
        operation: Literal["search_nearby", "geocode"],
    ) -> dict[str, object]:
        if self._client is not None:
            return await _post_with_retry(
                self._client,
                url,
                body,
                on_attempt,
                field_mask=field_mask,
                operation=operation,
            )
        async with httpx.AsyncClient(timeout=PLACES_REQUEST_TIMEOUT_S) as http_client:
            return await _post_with_retry(
                http_client,
                url,
                body,
                on_attempt,
                field_mask=field_mask,
                operation=operation,
            )

    async def _get_with_retry(
        self,
        http_client: httpx.AsyncClient,
        url: str,
        on_attempt: AttemptRecorder,
    ) -> dict[str, object] | None:
        headers = {
            "X-Goog-Api-Key": settings.google_places_api_key,
            "X-Goog-FieldMask": DETAILS_FIELD_MASK,
        }
        # Use the same single retry policy as Nearby Search. Each attempt is logged.
        for attempt in range(1, MAX_ATTEMPTS + 1):
            if attempt > 1:
                await asyncio.sleep(PLACES_RETRY_BACKOFF_S)
            started_at = perf_counter()
            try:
                response = await http_client.get(
                    url, headers=headers, timeout=PLACES_REQUEST_TIMEOUT_S
                )
            except httpx.TransportError as exc:
                await on_attempt(
                    ProviderAttempt(
                        status_code=None,
                        latency_ms=int((perf_counter() - started_at) * 1000),
                        status="failed",
                        error_type=type(exc).__name__,
                        operation="place_details",
                    )
                )
                if attempt < MAX_ATTEMPTS:
                    continue
                raise PlacesClientError("Places details request failed") from exc

            latency_ms = int((perf_counter() - started_at) * 1000)
            if response.status_code == 404:
                await on_attempt(
                    ProviderAttempt(
                        response.status_code, latency_ms, "failed", "not_found", "place_details"
                    )
                )
                return None
            if response.is_server_error:
                await on_attempt(
                    ProviderAttempt(
                        response.status_code,
                        latency_ms,
                        "failed",
                        "server_error",
                        "place_details",
                    )
                )
                if attempt < MAX_ATTEMPTS:
                    continue
                raise PlacesClientError(
                    f"Places returned HTTP {response.status_code}",
                    status_code=response.status_code,
                )
            if response.is_error:
                await on_attempt(
                    ProviderAttempt(
                        response.status_code,
                        latency_ms,
                        "failed",
                        "client_error",
                        "place_details",
                    )
                )
                raise PlacesClientError(
                    f"Places returned HTTP {response.status_code}",
                    status_code=response.status_code,
                )
            try:
                payload = response.json()
            except json.JSONDecodeError as exc:
                await on_attempt(
                    ProviderAttempt(
                        response.status_code,
                        latency_ms,
                        "failed",
                        "invalid_json",
                        "place_details",
                    )
                )
                raise PlacesClientError(
                    "Places returned invalid JSON", status_code=response.status_code
                ) from exc
            if not isinstance(payload, dict):
                await on_attempt(
                    ProviderAttempt(
                        response.status_code,
                        latency_ms,
                        "failed",
                        "invalid_payload",
                        "place_details",
                    )
                )
                raise PlacesClientError(
                    "Places returned an invalid payload", status_code=response.status_code
                )
            await on_attempt(
                ProviderAttempt(
                    response.status_code,
                    latency_ms,
                    "succeeded",
                    operation="place_details",
                )
            )
            return payload
        raise AssertionError("unreachable: retry loop always returns or raises")
