"""find_garages orchestration tests: fake provider, zero network."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from pathlib import Path

import httpx
import pytest
from sqlalchemy import delete, func, select

from app.core.config import settings
from app.db.session import AsyncSessionLocal
from app.models import ExternalAPICall
from app.schemas.garages import GarageResult, GarageSearchUnavailable
from app.services.garages import places_client
from app.services.garages.geo import haversine_distance_m
from app.services.garages.places_client import (
    FIXTURE_PATH,
    PlacesProvider,
    map_nearby_response,
)
from app.services.garages.provider import (
    AttemptRecorder,
    GarageProvider,
    GarageProviderError,
    ProviderAttempt,
)
from app.services.garages.store import find_garages, rounded_centre

RADIUS_M = 15_000
FAKE_NAME = "fake_garages"
SYNTHETIC_PATH = Path(__file__).parents[2] / "fixtures" / "places_nearby_synthetic.json"
POINT_A = (53.3441, -6.2675)

GARAGES = [
    GarageResult(place_id="far", name="Far Garage", lat=53.40, lng=-6.27),
    GarageResult(place_id="unlocated", name="No Location Garage"),
    GarageResult(place_id="near", name="Near Garage", lat=53.345, lng=-6.268, rating=4.5),
]


class FakeProvider:
    """A non-Places provider: proves find_garages depends only on the protocol."""

    def __init__(
        self,
        results: list[GarageResult] | None = None,
        *,
        fail: bool = False,
        error_type: str | None = None,
    ) -> None:
        self.name = FAKE_NAME
        self.calls: list[tuple[float, float, int]] = []
        self._results = GARAGES if results is None else results
        self._fail = fail
        self._error_type = error_type

    async def search_nearby(
        self, *, lat: float, lng: float, radius_m: int, on_attempt: AttemptRecorder
    ) -> list[GarageResult]:
        self.calls.append((lat, lng, radius_m))
        if self._fail:
            await on_attempt(ProviderAttempt(503, 7, "failed", "server_error"))
            raise GarageProviderError("down")
        await on_attempt(ProviderAttempt(200, 7, "succeeded", self._error_type))
        return list(self._results)

    async def get_details(
        self, place_id: str, *, on_attempt: AttemptRecorder
    ) -> GarageResult | None:
        return next((garage for garage in self._results if garage.place_id == place_id), None)

    async def geocode(
        self, query: str, *, on_attempt: AttemptRecorder
    ) -> tuple[float, float, str] | None:
        return None


async def _clear_fake_calls() -> None:
    async with AsyncSessionLocal() as session:
        await session.execute(delete(ExternalAPICall).where(ExternalAPICall.service == FAKE_NAME))
        await session.commit()


async def _call_rows(service: str) -> list[ExternalAPICall]:
    async with AsyncSessionLocal() as session:
        return list(
            (
                await session.execute(
                    select(ExternalAPICall)
                    .where(ExternalAPICall.service == service)
                    .order_by(ExternalAPICall.created_at)
                )
            ).scalars()
        )


async def _call_count(service: str) -> int:
    async with AsyncSessionLocal() as session:
        return (
            await session.execute(
                select(func.count())
                .select_from(ExternalAPICall)
                .where(ExternalAPICall.service == service)
            )
        ).scalar_one()


@pytest.fixture(autouse=True)
async def _enabled(monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[None]:
    monkeypatch.setattr(settings, "google_places_enabled", True)
    await _clear_fake_calls()
    yield
    await _clear_fake_calls()


async def _find(
    provider: GarageProvider, point: tuple[float, float]
) -> list[GarageResult] | GarageSearchUnavailable:
    async with AsyncSessionLocal() as session:
        return await find_garages(session, point[0], point[1], RADIUS_M, provider=provider)


async def test_disabled_returns_unavailable_without_a_call(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "google_places_enabled", False)
    provider = FakeProvider()

    assert await _find(provider, POINT_A) == GarageSearchUnavailable(reason="disabled")
    assert provider.calls == []
    assert await _call_count(FAKE_NAME) == 0


def test_rounded_centre_is_about_1km_and_normalises_negative_zero() -> None:
    assert rounded_centre(*POINT_A) == (53.34, -6.27)
    assert rounded_centre(-0.001, -0.001) == (0.0, 0.0)
    assert str(rounded_centre(-0.001, -0.001)[0]) == "0.0"


async def test_provider_is_queried_at_rounded_centre_not_precise_location() -> None:
    provider = FakeProvider()
    await _find(provider, POINT_A)
    assert provider.calls == [(53.34, -6.27, RADIUS_M)]


async def test_non_places_provider_works_unchanged() -> None:
    result = await _find(FakeProvider(), POINT_A)

    assert isinstance(result, list)
    assert [g.place_id for g in result] == ["near", "far", "unlocated"]
    near = result[0]
    assert near.rating == 4.5
    # Distance from the caller's real position, not the rounded query centre.
    assert near.distance_m == pytest.approx(haversine_distance_m(*POINT_A, 53.345, -6.268))


async def test_results_sorted_by_distance_with_unknown_last() -> None:
    result = await _find(FakeProvider(), POINT_A)

    assert isinstance(result, list)
    known = [g.distance_m for g in result if g.distance_m is not None]
    assert known == sorted(known) and len(known) == 2
    assert result[-1].distance_m is None


async def test_results_are_never_cached() -> None:
    # Google's terms forbid caching Places content: every search goes to the provider.
    provider = FakeProvider()

    await _find(provider, POINT_A)
    await _find(provider, POINT_A)

    assert len(provider.calls) == 2


async def test_zero_results_is_success() -> None:
    assert await _find(FakeProvider([]), POINT_A) == []


async def test_provider_failure_is_unavailable() -> None:
    provider = FakeProvider(fail=True)
    assert await _find(provider, POINT_A) == GarageSearchUnavailable(reason="search_failed")


async def test_call_log_service_comes_from_provider_name() -> None:
    await _find(FakeProvider(), POINT_A)
    await _find(FakeProvider(fail=True), POINT_A)

    rows = await _call_rows(FAKE_NAME)
    assert [(r.operation, r.status, r.status_code, r.user_id) for r in rows] == [
        ("search_nearby", "succeeded", 200, None),
        ("search_nearby", "failed", 503, None),
    ]


async def test_call_log_failure_never_breaks_the_search() -> None:
    # error_type exceeds its varchar(100) column, so the audit insert fails in Postgres.
    result = await _find(FakeProvider(error_type="x" * 101), POINT_A)

    assert isinstance(result, list) and len(result) == 3
    assert await _call_count(FAKE_NAME) == 0


# --- Places path end-to-end through the seam: proves no behaviour change. ---


@pytest.fixture
def live_places(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "google_places_use_fixture", False)
    monkeypatch.setattr(settings, "google_places_api_key", "test-places-key")
    monkeypatch.setattr(places_client, "PLACES_RETRY_BACKOFF_S", 0)


@pytest.mark.usefixtures("live_places")
async def test_places_success_logs_one_google_places_row() -> None:
    before = await _call_count("google_places")
    synthetic = json.loads(SYNTHETIC_PATH.read_text())
    transport = httpx.MockTransport(lambda request: httpx.Response(200, json=synthetic))

    async with httpx.AsyncClient(transport=transport) as client:
        result = await _find(PlacesProvider(client=client), (53.352, -6.262))

    assert isinstance(result, list)
    assert [g.place_id for g in result] == [
        "synthetic_small_garage",
        "synthetic_dublin_garage",
        "synthetic_minimal_garage",
    ]
    assert await _call_count("google_places") == before + 1


@pytest.mark.usefixtures("live_places")
async def test_places_5xx_logs_each_attempt_then_unavailable() -> None:
    before = await _call_count("google_places")
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(503)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await _find(PlacesProvider(client=client), POINT_A)

    assert result == GarageSearchUnavailable(reason="search_failed")
    assert calls == 2
    assert await _call_count("google_places") == before + 2


async def test_default_provider_in_fixture_mode_makes_no_outbound_call(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "google_places_use_fixture", True)
    before = await _call_count("google_places")

    async with AsyncSessionLocal() as session:
        result = await find_garages(session, *POINT_A, RADIUS_M)

    recorded = map_nearby_response(json.loads(FIXTURE_PATH.read_text()))
    assert isinstance(result, list)
    assert sorted(g.place_id for g in result) == sorted(g.place_id for g in recorded)
    assert await _call_count("google_places") == before
