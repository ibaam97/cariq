from __future__ import annotations

import json
from collections.abc import AsyncIterator
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete

from app.core.security import create_access_token, hash_password
from app.db.session import AsyncSessionLocal
from app.main import app
from app.models import Message, User
from app.schemas.diagnosis import GatheringTurn
from app.services.diagnosis.outcome import ModelTurn, Origin
from app.services.diagnosis.pipeline import PipelineResult
from app.services.diagnosis.store import create_diagnosis


@pytest.fixture
async def two_auth_clients() -> AsyncIterator[tuple[AsyncClient, str, AsyncClient, str, str, str]]:
    email_a = f"router-a-{uuid4()}@test.local"
    email_b = f"router-b-{uuid4()}@test.local"

    async with AsyncSessionLocal() as session:
        user_a = User(email=email_a, country="GB", password_hash=hash_password("pw-a"))
        user_b = User(email=email_b, country="GB", password_hash=hash_password("pw-b"))
        session.add_all([user_a, user_b])
        await session.commit()
        await session.refresh(user_a)
        await session.refresh(user_b)

    token_a = create_access_token(str(user_a.id))
    token_b = create_access_token(str(user_b.id))

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
        headers={"Authorization": f"Bearer {token_a}"},
    ) as client_a, AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
        headers={"Authorization": f"Bearer {token_b}"},
    ) as client_b:
        yield client_a, str(user_a.id), client_b, str(user_b.id), email_a, email_b

    async with AsyncSessionLocal() as session:
        await session.execute(delete(User).where(User.email.in_([email_a, email_b])))
        await session.commit()


@pytest.mark.asyncio
async def test_cross_user_turn_access_returns_404(
    two_auth_clients: tuple[AsyncClient, str, AsyncClient, str, str, str],
) -> None:
    client_a, user_a_id, client_b, _, _, _ = two_auth_clients

    async with AsyncSessionLocal() as session:
        diagnosis = (await create_diagnosis(session, user_a_id, "car", "user")).diagnosis

    response = await client_b.post(
        f"/diagnosis/{diagnosis.id}/turn",
        json={"user_message": "hello", "car_context": "car", "user_context": "user"},
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Diagnosis not found"


@pytest.mark.asyncio
async def test_turn_uses_persisted_history_for_questions_remaining(
    monkeypatch: pytest.MonkeyPatch,
    two_auth_clients: tuple[AsyncClient, str, AsyncClient, str, str, str],
) -> None:
    client, user_id, _, _, _, _ = two_auth_clients

    async with AsyncSessionLocal() as session:
        diagnosis = (await create_diagnosis(session, user_id, "car", "user")).diagnosis
        session.add(
            Message(
                diagnosis_id=diagnosis.id,
                role="assistant",
                content=json.dumps({"phase": "gathering", "intent": "ask", "message": "q1"}),
                intent="ask",
                phase="gathering",
                origin=Origin.model.value,
            )
        )
        session.add(
            Message(
                diagnosis_id=diagnosis.id,
                role="assistant",
                content=json.dumps({"phase": "gathering", "intent": "ask", "message": "q2"}),
                intent="ask",
                phase="gathering",
                origin=Origin.model.value,
            )
        )
        await session.commit()

    captured: dict[str, int] = {}

    async def _fake_run_diagnosis_turn(**kwargs: object) -> PipelineResult:
        captured["questions_remaining"] = int(kwargs["questions_remaining"])
        return PipelineResult(
            outcome=ModelTurn(
                turn=GatheringTurn(phase="gathering", intent="ask", message="next question"),
                origin=Origin.model,
            ),
            raw_text=json.dumps(
                {"phase": "gathering", "intent": "ask", "message": "next question"}
            ),
        )

    monkeypatch.setattr("app.routers.diagnoses.run_diagnosis_turn", _fake_run_diagnosis_turn)

    response = await client.post(
        f"/diagnosis/{diagnosis.id}/turn",
        json={"user_message": "new symptom", "car_context": "car", "user_context": "user"},
    )

    assert response.status_code == 200
    assert captured["questions_remaining"] == 2


@pytest.mark.asyncio
async def test_turn_on_terminal_diagnosis_returns_409(
    two_auth_clients: tuple[AsyncClient, str, AsyncClient, str, str, str],
) -> None:
    client, user_id, _, _, _, _ = two_auth_clients

    async with AsyncSessionLocal() as session:
        diagnosis = (await create_diagnosis(session, user_id, "car", "user")).diagnosis
        diagnosis.status = "closed"
        await session.commit()

    response = await client.post(
        f"/diagnosis/{diagnosis.id}/turn",
        json={"user_message": "still there", "car_context": "car", "user_context": "user"},
    )

    assert response.status_code == 409
    assert response.json()["detail"] == "Diagnosis is already complete or closed"


@pytest.mark.asyncio
async def test_abandon_closes_active_frees_slot_without_refund(
    two_auth_clients: tuple[AsyncClient, str, AsyncClient, str, str, str],
) -> None:
    client, _, _, _, _, _ = two_auth_clients

    created = (await client.post("/diagnosis", json={})).json()
    assert created["resumed"] is False

    abandoned = await client.post(f"/diagnosis/{created['id']}/abandon")
    assert abandoned.status_code == 200
    assert abandoned.json()["status"] == "closed"

    # Slot freed: the next create is a genuinely new diagnosis, not a resume.
    recreated = (await client.post("/diagnosis", json={})).json()
    assert recreated["resumed"] is False
    assert recreated["id"] != created["id"]

    # Quota is NOT refunded on abandon: two genuine creates == two used.
    usage = (await client.get("/usage")).json()
    assert usage["used"] == 2


@pytest.mark.asyncio
async def test_abandon_cross_user_returns_404(
    two_auth_clients: tuple[AsyncClient, str, AsyncClient, str, str, str],
) -> None:
    _client_a, user_a_id, client_b, _, _, _ = two_auth_clients

    async with AsyncSessionLocal() as session:
        diagnosis = (await create_diagnosis(session, user_a_id, "car", "user")).diagnosis

    response = await client_b.post(f"/diagnosis/{diagnosis.id}/abandon")

    assert response.status_code == 404
    assert response.json()["detail"] == "Diagnosis not found"


@pytest.mark.asyncio
async def test_abandon_on_terminal_diagnosis_returns_409(
    two_auth_clients: tuple[AsyncClient, str, AsyncClient, str, str, str],
) -> None:
    client, user_id, _, _, _, _ = two_auth_clients

    async with AsyncSessionLocal() as session:
        diagnosis = (await create_diagnosis(session, user_id, "car", "user")).diagnosis
        diagnosis.status = "closed"
        await session.commit()

    response = await client.post(f"/diagnosis/{diagnosis.id}/abandon")

    assert response.status_code == 409
    assert response.json()["detail"] == "Diagnosis is already complete or closed"
