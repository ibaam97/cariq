from __future__ import annotations

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_create_car_accepts_annual_mileage_rate(authenticated_client: AsyncClient) -> None:
    response = await authenticated_client.post(
        "/cars",
        json={
            "make": "Ford",
            "model": "Focus",
            "year": 2020,
            "mileage": 45000,
            "annual_mileage_rate": 9000,
            "fuel_type": "petrol",
        },
    )

    assert response.status_code == 201
    assert response.json()["annual_mileage_rate"] == 9000


@pytest.mark.asyncio
async def test_patch_car_updates_annual_mileage_rate(authenticated_client: AsyncClient) -> None:
    create_response = await authenticated_client.post(
        "/cars",
        json={
            "make": "Ford",
            "model": "Focus",
            "year": 2020,
            "mileage": 45000,
            "fuel_type": "petrol",
        },
    )
    assert create_response.status_code == 201
    car_id = create_response.json()["id"]

    patch_response = await authenticated_client.patch(
        f"/cars/{car_id}",
        json={"annual_mileage_rate": 11000},
    )

    assert patch_response.status_code == 200
    assert patch_response.json()["annual_mileage_rate"] == 11000