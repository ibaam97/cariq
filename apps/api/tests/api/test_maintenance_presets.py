from __future__ import annotations

from collections.abc import AsyncIterator
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete

from app.core.security import create_access_token, hash_password
from app.db.session import AsyncSessionLocal
from app.main import app
from app.models import User
from app.services.user_context import UnsupportedCountryError


@pytest.fixture
async def maintenance_auth_clients() -> AsyncIterator[tuple[AsyncClient, AsyncClient, str, str]]:
    email_gb = f"maintenance-gb-{uuid4()}@example.com"
    email_ie = f"maintenance-ie-{uuid4()}@example.com"

    async with AsyncSessionLocal() as session:
        user_gb = User(email=email_gb, country="GB", password_hash=hash_password("pw"))
        user_ie = User(email=email_ie, country="IE", password_hash=hash_password("pw"))
        session.add_all([user_gb, user_ie])
        await session.commit()
        await session.refresh(user_gb)
        await session.refresh(user_ie)

    client_gb = AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
        headers={"Authorization": f"Bearer {create_access_token(str(user_gb.id))}"},
    )
    client_ie = AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
        headers={"Authorization": f"Bearer {create_access_token(str(user_ie.id))}"},
    )

    async with client_gb, client_ie:
        yield client_gb, client_ie, email_gb, email_ie

    async with AsyncSessionLocal() as session:
        await session.execute(delete(User).where(User.email.in_([email_gb, email_ie])))
        await session.commit()


@pytest.mark.asyncio
async def test_maintenance_presets_use_persisted_user_country(
    maintenance_auth_clients: tuple[AsyncClient, AsyncClient, str, str],
) -> None:
    client_gb, client_ie, _, _ = maintenance_auth_clients

    response_gb = await client_gb.get("/maintenance/presets")
    response_ie = await client_ie.get("/maintenance/presets")

    assert response_gb.status_code == 200
    assert response_ie.status_code == 200
    assert {preset["type"] for preset in response_gb.json()} == {
        "mot",
        "road_tax",
        "insurance",
        "full_service",
        "oil_change",
        "brake_fluid",
        "cambelt",
    }
    assert {preset["type"] for preset in response_ie.json()} == {
        "nct",
        "motor_tax",
        "insurance",
        "full_service",
        "oil_change",
        "brake_fluid",
        "cambelt",
    }


@pytest.mark.asyncio
async def test_maintenance_presets_mark_suggested_server_side(
    maintenance_auth_clients: tuple[AsyncClient, AsyncClient, str, str],
) -> None:
    client_gb, client_ie, _, _ = maintenance_auth_clients

    suggested_gb = {
        p["type"] for p in (await client_gb.get("/maintenance/presets")).json() if p["suggested"]
    }
    suggested_ie = {
        p["type"] for p in (await client_ie.get("/maintenance/presets")).json() if p["suggested"]
    }

    assert suggested_gb == {"mot", "road_tax", "insurance", "full_service", "oil_change"}
    assert suggested_ie == {"nct", "motor_tax", "insurance", "full_service", "oil_change"}


@pytest.mark.asyncio
async def test_maintenance_presets_country_is_not_client_overridable(
    maintenance_auth_clients: tuple[AsyncClient, AsyncClient, str, str],
) -> None:
    client_gb, _, _, _ = maintenance_auth_clients

    response = await client_gb.get("/maintenance/presets?country=IE")

    assert response.status_code == 200
    assert {preset["type"] for preset in response.json()} == {
        "mot",
        "road_tax",
        "insurance",
        "full_service",
        "oil_change",
        "brake_fluid",
        "cambelt",
    }


@pytest.mark.asyncio
async def test_maintenance_presets_unsupported_country_returns_400(
    maintenance_auth_clients: tuple[AsyncClient, AsyncClient, str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client_gb, _, _, _ = maintenance_auth_clients

    def _raise_unsupported(_user: User) -> str:
        raise UnsupportedCountryError("Unsupported country code 'FR'. Supported countries: GB, IE.")

    monkeypatch.setattr("app.services.maintenance.store.get_user_country", _raise_unsupported)

    response = await client_gb.get("/maintenance/presets")

    assert response.status_code == 400
    assert "Unsupported country code 'FR'" in response.json()["detail"]