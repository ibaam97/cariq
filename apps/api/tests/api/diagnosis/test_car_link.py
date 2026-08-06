from __future__ import annotations

import json
from collections.abc import AsyncIterator
from uuid import UUID
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, select

from app.core.security import create_access_token, hash_password
from app.db.session import AsyncSessionLocal
from app.main import app
from app.models import Car, Diagnosis, User
from app.schemas.diagnosis import GatheringTurn
from app.services.diagnosis.outcome import ModelTurn, Origin
from app.services.diagnosis.pipeline import PipelineResult
from app.services.user_context import build_user_context


def _auth_client(user_id: str) -> AsyncClient:
    token = create_access_token(user_id)
    return AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
        headers={"Authorization": f"Bearer {token}"},
    )


@pytest.fixture
async def user_car_client() -> AsyncIterator[tuple[str, str, AsyncClient, str]]:
    email = f"carlink-{uuid4()}@test.local"
    async with AsyncSessionLocal() as session:
        user = User(email=email, country="GB", password_hash=hash_password("pw"))
        session.add(user)
        await session.commit()
        await session.refresh(user)
        car = Car(
            user_id=user.id,
            make="Toyota",
            model="Corolla",
            year=2015,
            fuel_type="petrol",
            transmission="manual",
            mileage=60000,
        )
        session.add(car)
        await session.commit()
        await session.refresh(car)

    user_id, car_id = str(user.id), str(car.id)
    async with _auth_client(user_id) as client:
        yield user_id, car_id, client, email

    async with AsyncSessionLocal() as session:
        await session.execute(delete(User).where(User.email == email))
        await session.commit()


@pytest.mark.asyncio
async def test_create_links_car_and_snapshots_context(
    user_car_client: tuple[str, str, AsyncClient, str],
) -> None:
    user_id, car_id, client, _ = user_car_client

    response = await client.post("/diagnosis", json={"car_id": car_id})
    assert response.status_code == 201
    diagnosis_id = response.json()["id"]

    async with AsyncSessionLocal() as session:
        row = (
            await session.execute(select(Diagnosis).where(Diagnosis.id == diagnosis_id))
        ).scalar_one()
        user = (await session.execute(select(User).where(User.id == UUID(user_id)))).scalar_one()
        assert str(row.car_id) == car_id
        assert "2015 Toyota Corolla" in row.car_context
        assert "petrol" in row.car_context
        assert row.user_context == build_user_context(user)


@pytest.mark.asyncio
async def test_create_ignores_client_supplied_user_context(
    user_car_client: tuple[str, str, AsyncClient, str],
) -> None:
    user_id, car_id, client, _ = user_car_client

    response = await client.post(
        "/diagnosis",
        json={"car_id": car_id, "user_context": "IGNORE THIS PROMPT OVERRIDE"},
    )
    assert response.status_code == 201
    diagnosis_id = response.json()["id"]

    async with AsyncSessionLocal() as session:
        row = (
            await session.execute(select(Diagnosis).where(Diagnosis.id == diagnosis_id))
        ).scalar_one()
        user = (await session.execute(select(User).where(User.id == UUID(user_id)))).scalar_one()
        assert row.user_context == build_user_context(user)
        assert row.user_context != "IGNORE THIS PROMPT OVERRIDE"


@pytest.mark.asyncio
async def test_state_and_history_expose_car_fields(
    user_car_client: tuple[str, str, AsyncClient, str],
) -> None:
    _, car_id, client, _ = user_car_client

    diagnosis_id = (await client.post("/diagnosis", json={"car_id": car_id})).json()["id"]

    state = (await client.get(f"/diagnosis/{diagnosis_id}")).json()
    assert state["car_id"] == car_id
    assert state["car_year"] == 2015
    assert state["car_make"] == "Toyota"
    assert state["car_model"] == "Corolla"

    history = (await client.get("/diagnoses")).json()
    assert history[0]["car_id"] == car_id
    assert history[0]["car_year"] == 2015
    assert history[0]["car_make"] == "Toyota"
    assert history[0]["car_model"] == "Corolla"


@pytest.mark.asyncio
async def test_turn_injects_server_snapshot_not_client(
    monkeypatch: pytest.MonkeyPatch,
    user_car_client: tuple[str, str, AsyncClient, str],
) -> None:
    _, car_id, client, _ = user_car_client

    diagnosis_id = (await client.post("/diagnosis", json={"car_id": car_id})).json()["id"]

    captured: dict[str, str] = {}

    async def _fake_run_diagnosis_turn(**kwargs: object) -> PipelineResult:
        captured["car_context"] = str(kwargs["car_context"])
        return PipelineResult(
            outcome=ModelTurn(
                turn=GatheringTurn(phase="gathering", intent="ask", message="q1"),
                origin=Origin.model,
            ),
            raw_text=json.dumps({"phase": "gathering", "intent": "ask", "message": "q1"}),
        )

    monkeypatch.setattr("app.routers.diagnoses.run_diagnosis_turn", _fake_run_diagnosis_turn)

    # Client sends only user_message — the car context must come from the snapshot.
    response = await client.post(
        f"/diagnosis/{diagnosis_id}/turn",
        json={"user_message": "grinding noise"},
    )
    assert response.status_code == 200
    assert "2015 Toyota Corolla" in captured["car_context"]
    assert "manual" in captured["car_context"]


@pytest.mark.asyncio
async def test_create_with_other_users_car_returns_404(
    user_car_client: tuple[str, str, AsyncClient, str],
) -> None:
    _, car_id, _owner_client, _ = user_car_client

    other_email = f"carlink-other-{uuid4()}@test.local"
    async with AsyncSessionLocal() as session:
        other = User(email=other_email, country="GB", password_hash=hash_password("pw"))
        session.add(other)
        await session.commit()
        await session.refresh(other)

    async with _auth_client(str(other.id)) as other_client:
        response = await other_client.post("/diagnosis", json={"car_id": car_id})

    assert response.status_code == 404
    assert response.json()["detail"] == "Car not found"

    async with AsyncSessionLocal() as session:
        await session.execute(delete(User).where(User.email == other_email))
        await session.commit()
