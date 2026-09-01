from __future__ import annotations

from datetime import date

import pytest
from httpx import AsyncClient


async def _create_car(client: AsyncClient) -> str:
    response = await client.post(
        "/cars",
        json={"make": "Ford", "model": "Focus", "year": 2020, "fuel_type": "petrol"},
    )
    assert response.status_code == 201
    return str(response.json()["id"])


@pytest.mark.asyncio
async def test_bulk_endpoint_creates_and_reports_skipped(authenticated_client: AsyncClient) -> None:
    car_id = await _create_car(authenticated_client)

    first = await authenticated_client.post(
        f"/cars/{car_id}/maintenance/bulk",
        json={
            "schedules": [
                {"type": "mot", "known_next_due_date": date(2026, 12, 1).isoformat()},
                {"type": "insurance"},
            ]
        },
    )
    assert first.status_code == 201
    body = first.json()
    assert body["skipped"] == []
    created = {item["type"]: item for item in body["created"]}
    assert created["mot"]["next_due_date"] == "2026-12-01"
    assert created["insurance"]["next_due_date"] is None
    assert created["insurance"]["status"] == "needs_date"
    assert created["insurance"]["days_until_due"] is None
    assert created["insurance"]["is_overdue"] is False

    second = await authenticated_client.post(
        f"/cars/{car_id}/maintenance/bulk",
        json={"schedules": [{"type": "mot"}, {"type": "full_service"}]},
    )
    assert second.status_code == 201
    assert second.json()["skipped"] == ["mot"]
    assert [item["type"] for item in second.json()["created"]] == ["full_service"]


@pytest.mark.asyncio
async def test_bulk_endpoint_rejects_unknown_preset(authenticated_client: AsyncClient) -> None:
    car_id = await _create_car(authenticated_client)

    response = await authenticated_client.post(
        f"/cars/{car_id}/maintenance/bulk",
        json={"schedules": [{"type": "mot"}, {"type": "definitely_not_a_preset"}]},
    )
    assert response.status_code == 400

    listed = await authenticated_client.get(f"/cars/{car_id}/maintenance")
    assert listed.status_code == 200
    assert listed.json() == []


@pytest.mark.asyncio
async def test_bulk_endpoint_on_unknown_car_is_404(authenticated_client: AsyncClient) -> None:
    response = await authenticated_client.post(
        "/cars/00000000-0000-0000-0000-000000000000/maintenance/bulk",
        json={"schedules": [{"type": "mot"}]},
    )
    assert response.status_code == 404
