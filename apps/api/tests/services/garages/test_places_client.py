"""PlacesProvider tests: fake transport, zero network, no DB."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path

import httpx
import pytest

from app.core.config import settings
from app.schemas.garages import GarageResult
from app.services.garages import places_client
from app.services.garages.places_client import (
    DETAILS_FIELD_MASK,
    FIELD_MASK,
    FIXTURE_PATH,
    PLACES_NEARBY_URL,
    PLACES_TEXT_SEARCH_URL,
    TEXT_SEARCH_FIELD_MASK,
    PlacesClientError,
    PlacesProvider,
    map_nearby_response,
)
from app.services.garages.provider import GarageProvider, GarageProviderError, ProviderAttempt

# Anonymised real Dublin capture used by fixture mode: real shape and field-presence
# pattern, no Google content (their terms forbid storing it). Structural assertions only.
FIXTURE = json.loads(FIXTURE_PATH.read_text())
# Hand-written edge cases (missing rating/phone/website/location). Exact assertions.
SYNTHETIC_PATH = Path(__file__).parents[2] / "fixtures" / "places_nearby_synthetic.json"
SYNTHETIC = json.loads(SYNTHETIC_PATH.read_text())
OK_BODY = {"places": [{"id": "p1", "displayName": {"text": "Garage"}}]}


class Attempts:
    def __init__(self) -> None:
        self.seen: list[ProviderAttempt] = []

    async def __call__(self, attempt: ProviderAttempt) -> None:
        self.seen.append(attempt)


@pytest.fixture(autouse=True)
def _live_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "google_places_use_fixture", False)
    monkeypatch.setattr(settings, "google_places_api_key", "test-places-key")
    monkeypatch.setattr(settings, "places_max_results", 20)
    monkeypatch.setattr(places_client, "PLACES_RETRY_BACKOFF_S", 0)


async def _search(
    handler: Callable[[httpx.Request], httpx.Response], attempts: Attempts
) -> list[GarageResult]:
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider: GarageProvider = PlacesProvider(client=client)
        return await provider.search_nearby(
            lat=53.35, lng=-6.26, radius_m=15_000, on_attempt=attempts
        )


def test_field_mask_is_a_single_nearby_search_constant() -> None:
    fields = FIELD_MASK.split(",")
    assert all(field.startswith("places.") for field in fields)
    assert "places.rating" in fields
    assert "places.userRatingCount" in fields
    assert PLACES_NEARBY_URL == "https://places.googleapis.com/v1/places:searchNearby"


def test_details_mask_is_separate_and_has_no_places_prefix() -> None:
    fields = DETAILS_FIELD_MASK.split(",")
    assert all(not field.startswith("places.") for field in fields)
    assert "rating" in fields
    assert "userRatingCount" in fields


def test_text_search_mask_is_separate_and_minimal() -> None:
    assert TEXT_SEARCH_FIELD_MASK == "places.location,places.formattedAddress"
    assert all(field.startswith("places.") for field in TEXT_SEARCH_FIELD_MASK.split(","))


def test_provider_name() -> None:
    assert PlacesProvider().name == "google_places"


async def test_request_carries_key_mask_and_body() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json=OK_BODY)

    attempts = Attempts()
    assert await _search(handler, attempts) == [GarageResult(place_id="p1", name="Garage")]

    [request] = requests
    assert request.method == "POST"
    assert str(request.url) == PLACES_NEARBY_URL
    assert request.headers["X-Goog-Api-Key"] == "test-places-key"
    assert request.headers["X-Goog-FieldMask"] == FIELD_MASK
    assert json.loads(request.content) == {
        "includedTypes": ["car_repair"],
        "maxResultCount": 20,
        "rankPreference": "DISTANCE",
        "locationRestriction": {
            "circle": {"center": {"latitude": 53.35, "longitude": -6.26}, "radius": 15000.0}
        },
    }
    assert attempts.seen == [ProviderAttempt(200, attempts.seen[0].latency_ms, "succeeded")]


async def test_geocode_uses_text_search_mask_and_ie_gb_bias() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(
            200,
            json={
                "places": [
                    {
                        "location": {"latitude": 53.32, "longitude": -6.27},
                        "formattedAddress": "Rathmines, Dublin, Ireland",
                    }
                ]
            },
        )

    attempts = Attempts()
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = PlacesProvider(client=client)
        result = await provider.geocode("Rathmines, Dublin", on_attempt=attempts)

    assert result == (53.32, -6.27, "Rathmines, Dublin, Ireland")
    [request] = requests
    assert str(request.url) == PLACES_TEXT_SEARCH_URL
    assert request.headers["X-Goog-FieldMask"] == TEXT_SEARCH_FIELD_MASK
    body = json.loads(request.content)
    assert body["textQuery"] == "Rathmines, Dublin"
    assert body["includedRegionCodes"] == ["IE", "GB"]
    assert attempts.seen[0].operation == "geocode"


async def test_geocode_empty_response_returns_none() -> None:
    attempts = Attempts()
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(lambda request: httpx.Response(200, json={"places": []}))
    ) as client:
        provider = PlacesProvider(client=client)
        assert await provider.geocode("nowhere", on_attempt=attempts) is None


def test_mapping_synthetic_edge_cases_to_domain_results() -> None:
    results = map_nearby_response(SYNTHETIC)

    assert results[0] == GarageResult(
        place_id="synthetic_dublin_garage",
        name="Example Dublin Garage",
        address="1 Example Street, Dublin, Ireland",
        lat=53.35,
        lng=-6.26,
        rating=4.6,
        rating_count=123,
        open_now=True,
        phone="01 000 0000",
        website="https://garage.example",
    )
    assert results[1].name == "Example Small Garage"
    assert results[1].address == "2 Example Road, Dublin, Ireland"
    assert (results[1].rating, results[1].rating_count) == (None, None)
    assert (results[1].phone, results[1].website) == (None, None)
    assert results[1].open_now is False
    assert results[2] == GarageResult(
        place_id="synthetic_minimal_garage", name="Example Minimal Garage"
    )
    # Distance is the orchestrator's job, never the provider's.
    assert all(r.distance_m is None for r in results)


def test_recorded_fixture_is_a_valid_nearby_response() -> None:
    assert "error" not in FIXTURE
    results = map_nearby_response(FIXTURE)
    assert results
    assert all(r.place_id and r.name for r in results)


@pytest.mark.parametrize("raw", [{"places": []}, {}])
def test_empty_response_maps_to_empty_list(raw: dict[str, object]) -> None:
    assert map_nearby_response(raw) == []


def test_mapper_does_not_mutate_raw_response() -> None:
    raw = json.loads(SYNTHETIC_PATH.read_text())
    map_nearby_response(raw)
    assert raw == SYNTHETIC


@pytest.mark.parametrize("place", [{"displayName": {"text": "Missing ID"}}, {"id": "missing_name"}])
async def test_unexpected_shape_is_a_provider_error(place: dict[str, object]) -> None:
    attempts = Attempts()
    with pytest.raises(GarageProviderError):
        await _search(lambda request: httpx.Response(200, json={"places": [place]}), attempts)
    assert [a.status for a in attempts.seen] == ["succeeded"]


async def test_5xx_retries_exactly_once_then_raises() -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(503)

    attempts = Attempts()
    with pytest.raises(PlacesClientError) as exc_info:
        await _search(handler, attempts)

    assert calls == 2
    assert exc_info.value.status_code == 503
    assert [(a.status, a.status_code) for a in attempts.seen] == [("failed", 503)] * 2


async def test_5xx_then_success_returns_results() -> None:
    responses = iter([httpx.Response(500), httpx.Response(200, json=OK_BODY)])

    attempts = Attempts()
    assert len(await _search(lambda request: next(responses), attempts)) == 1
    assert [a.status for a in attempts.seen] == ["failed", "succeeded"]


async def test_transport_error_retries_once() -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise httpx.ConnectError("connection refused", request=request)
        return httpx.Response(200, json=OK_BODY)

    attempts = Attempts()
    assert len(await _search(handler, attempts)) == 1
    assert calls == 2
    assert [(a.status, a.status_code, a.error_type) for a in attempts.seen] == [
        ("failed", None, "ConnectError"),
        ("succeeded", 200, None),
    ]


@pytest.mark.parametrize("status_code", [400, 403, 429])
async def test_4xx_does_not_retry(status_code: int) -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(status_code)

    attempts = Attempts()
    with pytest.raises(PlacesClientError):
        await _search(handler, attempts)

    assert calls == 1
    assert [(a.status, a.status_code) for a in attempts.seen] == [("failed", status_code)]


async def test_invalid_json_raises_and_is_reported() -> None:
    attempts = Attempts()
    with pytest.raises(PlacesClientError):
        await _search(lambda request: httpx.Response(200, content=b"not json"), attempts)
    assert [(a.status, a.error_type) for a in attempts.seen] == [("failed", "invalid_json")]


async def test_fixture_mode_makes_no_network_call(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "google_places_use_fixture", True)

    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("fixture mode must not hit the network")

    attempts = Attempts()
    assert await _search(handler, attempts) == map_nearby_response(FIXTURE)
    assert attempts.seen == []


async def test_get_details_uses_its_own_mask_and_maps_domain_result() -> None:
    requests: list[httpx.Request] = []
    details = {
        "id": "ChIJtest123",
        "displayName": {"text": "Live Garage"},
        "formattedAddress": "1 Example Street",
        "location": {"latitude": 53.35, "longitude": -6.26},
        "rating": 4.8,
    }

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json=details)

    attempts = Attempts()
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider: GarageProvider = PlacesProvider(client=client)
        result = await provider.get_details("ChIJtest123", on_attempt=attempts)

    assert result == GarageResult(
        place_id="ChIJtest123",
        name="Live Garage",
        address="1 Example Street",
        lat=53.35,
        lng=-6.26,
        rating=4.8,
    )
    [request] = requests
    assert request.method == "GET"
    assert request.url.path == "/v1/places/ChIJtest123"
    assert request.headers["X-Goog-Api-Key"] == "test-places-key"
    assert request.headers["X-Goog-FieldMask"] == DETAILS_FIELD_MASK
    assert all(not field.startswith("places.") for field in DETAILS_FIELD_MASK.split(","))
    assert [attempt.status for attempt in attempts.seen] == ["succeeded"]


async def test_get_details_returns_none_for_missing_place() -> None:
    attempts = Attempts()
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(lambda request: httpx.Response(404))
    ) as client:
        provider = PlacesProvider(client=client)
        result = await provider.get_details("unknown", on_attempt=attempts)

    assert result is None
    assert [
        (attempt.status_code, attempt.status, attempt.error_type) for attempt in attempts.seen
    ] == [(404, "failed", "not_found")]


async def test_fixture_details_resolves_by_id_without_network(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "google_places_use_fixture", True)
    fixture = json.loads(FIXTURE_PATH.read_text())
    place_id = fixture["places"][0]["id"]
    attempts = Attempts()

    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("fixture mode must not make a network call")

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = PlacesProvider(client=client)
        result = await provider.get_details(place_id, on_attempt=attempts)

    assert result is not None
    assert result.place_id == place_id
    assert attempts.seen == []
