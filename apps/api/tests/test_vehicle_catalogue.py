"""Tests for the vehicle catalogue endpoints."""

from __future__ import annotations

from collections.abc import AsyncIterator

import pytest
from httpx import AsyncClient
from sqlalchemy import text

from app.db.session import AsyncSessionLocal
from scripts.seed_vehicle_catalogue import seed_catalogue


@pytest.fixture
async def empty_catalogue() -> AsyncIterator[None]:
    async with AsyncSessionLocal() as session:
        await session.execute(text("delete from vehicle_catalogue"))
        await session.commit()
    yield


@pytest.fixture
async def seeded_catalogue() -> AsyncIterator[None]:
    async with AsyncSessionLocal() as session:
        await session.execute(text("delete from vehicle_catalogue"))
        await session.commit()
        await seed_catalogue(session)
    yield


async def test_makes_empty_returns_empty_list(
    authenticated_client: AsyncClient,
    empty_catalogue: None,
) -> None:
    response = await authenticated_client.get("/vehicle-catalogue/makes")
    assert response.status_code == 200
    assert response.json() == []


async def test_makes_after_seed_returns_sorted_distinct_list(
    authenticated_client: AsyncClient,
    seeded_catalogue: None,
) -> None:
    response = await authenticated_client.get("/vehicle-catalogue/makes")
    assert response.status_code == 200
    makes = response.json()

    assert isinstance(makes, list)
    assert "Volkswagen" in makes
    assert "Toyota" in makes
    assert "Ford" in makes
    assert makes == sorted(makes)
    assert len(makes) == len(set(makes))
    assert response.headers.get("Cache-Control") == "public, max-age=86400"
    assert response.headers.get("ETag")


async def test_models_for_known_make_returns_sorted_list(
    authenticated_client: AsyncClient,
    seeded_catalogue: None,
) -> None:
    response = await authenticated_client.get("/vehicle-catalogue/makes/Volkswagen/models")
    assert response.status_code == 200
    models = response.json()

    assert isinstance(models, list)
    assert len(models) > 0
    assert "Golf" in models
    assert models == sorted(models)


async def test_models_for_unknown_make_returns_empty_list_not_404(
    authenticated_client: AsyncClient,
    seeded_catalogue: None,
) -> None:
    response = await authenticated_client.get("/vehicle-catalogue/makes/NotARealBrand/models")
    assert response.status_code == 200
    assert response.json() == []


async def test_makes_if_none_match_returns_304_with_no_body(
    authenticated_client: AsyncClient,
    seeded_catalogue: None,
) -> None:
    first = await authenticated_client.get("/vehicle-catalogue/makes")
    assert first.status_code == 200
    etag = first.headers["ETag"]

    second = await authenticated_client.get(
        "/vehicle-catalogue/makes",
        headers={"If-None-Match": etag},
    )
    assert second.status_code == 304
    assert second.content == b""
    assert second.headers.get("ETag") == etag
    assert second.headers.get("Cache-Control") == "public, max-age=86400"


async def test_models_if_none_match_returns_304(
    authenticated_client: AsyncClient,
    seeded_catalogue: None,
) -> None:
    first = await authenticated_client.get("/vehicle-catalogue/makes/Volkswagen/models")
    assert first.status_code == 200
    etag = first.headers["ETag"]

    second = await authenticated_client.get(
        "/vehicle-catalogue/makes/Volkswagen/models",
        headers={"If-None-Match": etag},
    )
    assert second.status_code == 304
    assert second.content == b""


async def test_makes_requires_authentication() -> None:
    from httpx import ASGITransport
    from httpx import AsyncClient as RawClient

    from app.main import app

    async with RawClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/vehicle-catalogue/makes")
    assert response.status_code in (401, 403)


async def test_model_details_returns_metadata(
    authenticated_client: AsyncClient,
    seeded_catalogue: None,
) -> None:
    response = await authenticated_client.get("/vehicle-catalogue/makes/Volkswagen/models/Golf")
    assert response.status_code == 200
    body = response.json()
    assert body["make"] == "Volkswagen"
    assert body["model"] == "Golf"
    assert isinstance(body["fuel_types"], list)
    assert isinstance(body["transmission_options"], list)
    assert isinstance(body["drivetrain_options"], list)
    assert response.headers.get("Cache-Control") == "public, max-age=86400"
    assert response.headers.get("ETag")


async def test_model_details_unknown_returns_404(
    authenticated_client: AsyncClient,
    seeded_catalogue: None,
) -> None:
    response = await authenticated_client.get(
        "/vehicle-catalogue/makes/Volkswagen/models/NotARealModel"
    )
    assert response.status_code == 404


async def test_model_details_if_none_match_returns_304(
    authenticated_client: AsyncClient,
    seeded_catalogue: None,
) -> None:
    first = await authenticated_client.get("/vehicle-catalogue/makes/Volkswagen/models/Golf")
    assert first.status_code == 200
    etag = first.headers["ETag"]

    second = await authenticated_client.get(
        "/vehicle-catalogue/makes/Volkswagen/models/Golf",
        headers={"If-None-Match": etag},
    )
    assert second.status_code == 304
    assert second.content == b""
