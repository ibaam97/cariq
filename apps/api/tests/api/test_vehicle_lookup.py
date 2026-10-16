from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient

from app.core.config import settings
from app.main import app


@pytest.mark.asyncio
async def test_vehicle_lookup_requires_auth() -> None:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post("/vehicle-lookup", json={"reg": "12D12345"})

    assert response.status_code == 401


@pytest.mark.asyncio
async def test_vehicle_lookup_returns_typed_disabled_response(
    authenticated_client: AsyncClient,
    monkeypatch,
) -> None:
    monkeypatch.setattr(settings, "motorcheck_enabled", False)

    response = await authenticated_client.post("/vehicle-lookup", json={"reg": "12D12345"})

    assert response.status_code == 200
    assert response.json()["reason"] == "disabled"
    assert "remaining_user_lookups" in response.json()


@pytest.mark.asyncio
async def test_vehicle_lookup_rejects_implausible_reg_before_lookup(
    authenticated_client: AsyncClient,
    monkeypatch,
) -> None:
    monkeypatch.setattr(settings, "motorcheck_enabled", True)

    response = await authenticated_client.post("/vehicle-lookup", json={"reg": "not-a-reg"})

    assert response.status_code == 400
    assert response.json()["detail"] == "Enter a plausible Irish registration number"
