from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from uuid import UUID, uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, select

from app.core.config import settings
from app.core.security import create_access_token, hash_password
from app.db.session import AsyncSessionLocal
from app.main import app
from app.models import (
    Diagnosis,
    DiagnosisResultRecord,
    ExternalAPICall,
    GarageSearchUserCounter,
    User,
)
from app.schemas.garages import GarageResult
from app.services.garages.provider import AttemptRecorder, ProviderAttempt
from app.services.garages.rate_limit import (
    GARAGE_SEARCHES_PER_HOUR,
    _hour_key,
)


class FakeGarageProvider:
    def __init__(
        self,
        *,
        results_by_radius: dict[int, list[GarageResult]] | None = None,
        geocode_result: tuple[float, float, str] | None = (53.34, -6.26, "Dublin, Ireland"),
    ) -> None:
        self.name = f"fake_{uuid4().hex}"
        self.results_by_radius = results_by_radius or {
            15_000: [GarageResult(place_id="p1", name="Garage", lat=53.34, lng=-6.26)],
            40_000: [],
        }
        self.geocode_result = geocode_result
        self.events: list[tuple[object, ...]] = []

    async def geocode(
        self, query: str, *, on_attempt: AttemptRecorder
    ) -> tuple[float, float, str] | None:
        self.events.append(("geocode", query))
        await on_attempt(ProviderAttempt(200, 1, "succeeded", operation="geocode"))
        return self.geocode_result

    async def search_nearby(
        self,
        *,
        lat: float,
        lng: float,
        radius_m: int,
        on_attempt: AttemptRecorder,
    ) -> list[GarageResult]:
        self.events.append(("search", lat, lng, radius_m))
        await on_attempt(ProviderAttempt(200, 1, "succeeded"))
        return list(self.results_by_radius.get(radius_m, []))

    async def get_details(
        self, place_id: str, *, on_attempt: AttemptRecorder
    ) -> GarageResult | None:
        return None


@pytest.fixture
async def garage_client(
    monkeypatch: pytest.MonkeyPatch,
) -> AsyncIterator[tuple[str, AsyncClient, FakeGarageProvider]]:
    email = f"garage-search-{uuid4()}@cariq.test"
    async with AsyncSessionLocal() as session:
        user = User(email=email, country="IE", password_hash=hash_password("test-password"))
        session.add(user)
        await session.commit()
        await session.refresh(user)
        user_id = str(user.id)

    provider = FakeGarageProvider()
    monkeypatch.setattr(settings, "google_places_enabled", True)
    from app.api.routes.garages import get_garage_provider

    app.dependency_overrides[get_garage_provider] = lambda: provider

    token = create_access_token(user_id)
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
        headers={"Authorization": f"Bearer {token}"},
    ) as client:
        yield user_id, client, provider

    app.dependency_overrides.pop(get_garage_provider, None)
    async with AsyncSessionLocal() as session:
        await session.execute(
            delete(ExternalAPICall).where(ExternalAPICall.service == provider.name)
        )
        await session.execute(delete(User).where(User.id == UUID(user_id)))
        await session.commit()


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"lat": 53.34},
        {"lng": -6.26},
        {"lat": 53.34, "lng": -6.26, "query": "Dublin"},
    ],
)
async def test_location_modes_require_either_gps_pair_or_query(
    garage_client: tuple[str, AsyncClient, FakeGarageProvider],
    body: dict[str, object],
) -> None:
    _, client, provider = garage_client

    response = await client.post("/garages/search", json=body)

    assert response.status_code == 400
    assert provider.events == []


async def test_client_cannot_set_radius(
    garage_client: tuple[str, AsyncClient, FakeGarageProvider],
) -> None:
    _, client, provider = garage_client

    response = await client.post(
        "/garages/search", json={"lat": 53.34, "lng": -6.26, "radius_m": 1}
    )

    assert response.status_code == 422
    assert provider.events == []


async def test_gps_search_uses_fixed_radius_and_returns_sorted_results(
    garage_client: tuple[str, AsyncClient, FakeGarageProvider],
) -> None:
    _, client, provider = garage_client
    provider.results_by_radius[15_000] = [
        GarageResult(place_id="far", name="Far", lat=53.4, lng=-6.26),
        GarageResult(place_id="near", name="Near", lat=53.341, lng=-6.26),
    ]

    response = await client.post("/garages/search", json={"lat": 53.34, "lng": -6.26})

    assert response.status_code == 200
    body = response.json()
    assert body["radius_m"] == 15_000
    assert body["search_centre"] == {"lat": 53.34, "lng": -6.26, "label": None}
    assert [garage["place_id"] for garage in body["garages"]] == ["near", "far"]
    assert [event[3] for event in provider.events if event[0] == "search"] == [15_000]


async def test_empty_default_radius_widens_once_and_reports_used_radius(
    garage_client: tuple[str, AsyncClient, FakeGarageProvider],
) -> None:
    _, client, provider = garage_client
    provider.results_by_radius = {15_000: [], 40_000: []}

    response = await client.post("/garages/search", json={"lat": 53.34, "lng": -6.26})

    assert response.status_code == 200
    assert response.json()["garages"] == []
    assert response.json()["radius_m"] == 40_000
    assert [event[3] for event in provider.events] == [15_000, 40_000]


async def test_text_search_geocodes_first_and_logs_two_billable_calls(
    garage_client: tuple[str, AsyncClient, FakeGarageProvider],
) -> None:
    user_id, client, provider = garage_client

    response = await client.post("/garages/search", json={"query": "Rathmines, Dublin"})

    assert response.status_code == 200
    assert response.json()["search_centre"] == {
        "lat": 53.34,
        "lng": -6.26,
        "label": "Dublin, Ireland",
    }
    assert [event[0] for event in provider.events] == ["geocode", "search"]
    async with AsyncSessionLocal() as session:
        rows = list(
            (
                await session.scalars(
                    select(ExternalAPICall)
                    .where(ExternalAPICall.service == provider.name)
                    .order_by(ExternalAPICall.id)
                )
            ).all()
        )
    assert len(rows) == 2
    assert {row.operation for row in rows} == {"geocode", "search_nearby"}


async def test_unresolvable_text_query_does_not_search(
    garage_client: tuple[str, AsyncClient, FakeGarageProvider],
) -> None:
    _, client, provider = garage_client
    provider.geocode_result = None

    response = await client.post("/garages/search", json={"query": "unfindable place"})

    assert response.status_code == 404
    assert [event[0] for event in provider.events] == ["geocode"]


async def test_rate_limit_returns_429_without_exposing_count(
    garage_client: tuple[str, AsyncClient, FakeGarageProvider],
) -> None:
    _, client, _ = garage_client

    responses = await asyncio.gather(
        *(
            client.post("/garages/search", json={"lat": 53.34, "lng": -6.26})
            for _ in range(GARAGE_SEARCHES_PER_HOUR + 1)
        )
    )

    assert sum(response.status_code == 200 for response in responses) == GARAGE_SEARCHES_PER_HOUR
    limited = next(response for response in responses if response.status_code == 429)
    assert limited.json()["detail"] == "Too many garage searches. Please try again later."
    assert str(GARAGE_SEARCHES_PER_HOUR + 1) not in limited.text


async def test_concurrent_last_slot_is_atomic(
    garage_client: tuple[str, AsyncClient, FakeGarageProvider],
) -> None:
    user_id, client, _ = garage_client
    async with AsyncSessionLocal() as session:
        session.add(
            GarageSearchUserCounter(
                user_id=UUID(user_id),
                hour_key=_hour_key(),
                count=GARAGE_SEARCHES_PER_HOUR - 1,
            )
        )
        await session.commit()

    responses = await asyncio.gather(
        client.post("/garages/search", json={"lat": 53.34, "lng": -6.26}),
        client.post("/garages/search", json={"lat": 53.34, "lng": -6.26}),
    )

    assert sorted(response.status_code for response in responses) == [200, 429]


async def test_diagnosis_context_is_display_only_and_cross_user_is_404(
    garage_client: tuple[str, AsyncClient, FakeGarageProvider],
) -> None:
    user_id, client, provider = garage_client
    async with AsyncSessionLocal() as session:
        diagnosis = Diagnosis(
            user_id=UUID(user_id),
            prompt_version="v1",
            prompt_hash="hash",
            car_context="car",
            user_context="user",
        )
        session.add(diagnosis)
        await session.flush()
        session.add(
            DiagnosisResultRecord(
                diagnosis_id=diagnosis.id,
                origin="model",
                likely_cause="Brake fault",
                confidence_pct=80,
                explanation_md="",
                safety_critical=True,
                difficulty="professional",
                currency="GBP",
                recommended_next_step="See a professional",
                also_possible=[],
                parts=[],
                diy_cost_low_pence=None,
                diy_cost_high_pence=None,
                garage_cost_low_pence=0,
                garage_cost_high_pence=0,
            )
        )
        diagnosis_without_result = Diagnosis(
            user_id=UUID(user_id),
            prompt_version="v1",
            prompt_hash="hash",
            car_context="car",
            user_context="user",
        )
        session.add(diagnosis_without_result)
        other_user = User(
            email=f"other-{uuid4()}@cariq.test",
            country="IE",
            password_hash=hash_password("test-password"),
        )
        session.add(other_user)
        await session.flush()
        foreign_diagnosis = Diagnosis(
            user_id=other_user.id,
            prompt_version="v1",
            prompt_hash="hash",
            car_context="car",
            user_context="user",
        )
        session.add(foreign_diagnosis)
        await session.commit()
        diagnosis_id = str(diagnosis.id)
        diagnosis_without_result_id = str(diagnosis_without_result.id)
        foreign_id = str(foreign_diagnosis.id)
        other_user_id = other_user.id

    with_context = await client.post(
        "/garages/search",
        json={"lat": 53.34, "lng": -6.26, "diagnosis_id": diagnosis_id},
    )
    without_context = await client.post("/garages/search", json={"lat": 53.34, "lng": -6.26})
    pending_result = await client.post(
        "/garages/search",
        json={
            "lat": 53.34,
            "lng": -6.26,
            "diagnosis_id": diagnosis_without_result_id,
        },
    )
    assert with_context.status_code == without_context.status_code == 200
    assert pending_result.status_code == 200
    assert with_context.json()["diagnosis_context"] == {
        "likely_cause": "Brake fault",
        "safety_critical": True,
    }
    assert without_context.json()["diagnosis_context"] is None
    assert pending_result.json()["diagnosis_context"] is None
    searches = [event for event in provider.events if event[0] == "search"]
    assert searches[0] == searches[1] == searches[2]

    try:
        foreign_response = await client.post(
            "/garages/search",
            json={"lat": 53.34, "lng": -6.26, "diagnosis_id": foreign_id},
        )
        assert foreign_response.status_code == 404
    finally:
        async with AsyncSessionLocal() as session:
            await session.execute(delete(User).where(User.id == other_user_id))
            await session.commit()
