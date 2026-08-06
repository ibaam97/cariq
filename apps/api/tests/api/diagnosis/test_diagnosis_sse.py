from __future__ import annotations

import json
from collections.abc import AsyncIterator
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete

from app.core.security import create_access_token, hash_password
from app.db.session import AsyncSessionLocal
from app.main import app
from app.models import DiagnosisResultRecord, Message, User
from app.schemas.diagnosis import CompleteTurn, CostRange, DiagnosisResult
from app.services.diagnosis.outcome import ModelTurn, Origin
from app.services.diagnosis.pipeline import PipelineResult
from app.services.diagnosis.store import create_diagnosis


def _auth_client(user_id: str) -> AsyncClient:
    token = create_access_token(user_id)
    return AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
        headers={"Authorization": f"Bearer {token}"},
    )


def _complete_pipeline_result() -> PipelineResult:
    result = DiagnosisResult(
        likely_cause="Worn brake pads",
        confidence_pct=80,
        also_possible=[],
        explanation_md="Signs point to worn front brake pads.",
        safety_critical=False,
        difficulty="easy",
        currency="GBP",
        diy_cost_pence=CostRange(low=1000, high=2000),
        garage_cost_pence=CostRange(low=5000, high=9000),
        parts=[],
        recommended_next_step="monitor",
    )
    return PipelineResult(
        outcome=ModelTurn(
            turn=CompleteTurn(phase="complete", result=result),
            origin=Origin.model,
        ),
        raw_text=json.dumps({"phase": "complete"}),
    )


@pytest.fixture
async def user_and_client() -> AsyncIterator[tuple[str, AsyncClient, str]]:
    email = f"sse-{uuid4()}@test.local"
    async with AsyncSessionLocal() as session:
        user = User(email=email, country="GB", password_hash=hash_password("pw"))
        session.add(user)
        await session.commit()
        await session.refresh(user)
    user_id = str(user.id)

    async with _auth_client(user_id) as client:
        yield user_id, client, email

    async with AsyncSessionLocal() as session:
        await session.execute(delete(User).where(User.email == email))
        await session.commit()


@pytest.mark.asyncio
async def test_over_daily_cap_returns_503_and_never_calls_model(
    monkeypatch: pytest.MonkeyPatch,
    user_and_client: tuple[str, AsyncClient, str],
) -> None:
    user_id, client, _ = user_and_client

    async with AsyncSessionLocal() as session:
        diagnosis = (await create_diagnosis(session, user_id, "car", "user")).diagnosis

    async def _fake_over_cap(_: object) -> bool:
        return True

    called = {"pipeline": False}

    async def _fake_run_diagnosis_turn(**_: object) -> PipelineResult:
        called["pipeline"] = True
        return _complete_pipeline_result()

    monkeypatch.setattr("app.routers.diagnoses.is_over_daily_cap", _fake_over_cap)
    monkeypatch.setattr("app.routers.diagnoses.run_diagnosis_turn", _fake_run_diagnosis_turn)

    response = await client.post(
        f"/diagnosis/{diagnosis.id}/turn",
        json={"user_message": "grinding when braking"},
    )

    assert response.status_code == 503
    assert response.json()["detail"] == "daily_capacity_reached"
    assert called["pipeline"] is False


@pytest.mark.asyncio
async def test_stream_persists_before_result_event(
    monkeypatch: pytest.MonkeyPatch,
    user_and_client: tuple[str, AsyncClient, str],
) -> None:
    user_id, client, _ = user_and_client

    async with AsyncSessionLocal() as session:
        diagnosis = (await create_diagnosis(session, user_id, "car", "user")).diagnosis

    order: list[str] = []

    async def _fake_run_diagnosis_turn(**_: object) -> PipelineResult:
        return _complete_pipeline_result()

    async def _spy_append_assistant_outcome(*_: object, **__: object) -> None:
        order.append("persist")

    def _spy_outcome_to_event(_: object) -> tuple[str, dict]:
        order.append("map")
        return "result", {"likely_cause": "Worn brake pads"}

    monkeypatch.setattr("app.routers.diagnoses.run_diagnosis_turn", _fake_run_diagnosis_turn)
    monkeypatch.setattr(
        "app.routers.diagnoses.append_assistant_outcome", _spy_append_assistant_outcome
    )
    monkeypatch.setattr("app.routers.diagnoses.outcome_to_event", _spy_outcome_to_event)

    response = await client.post(
        f"/diagnosis/{diagnosis.id}/turn",
        json={"user_message": "grinding when braking"},
    )

    assert response.status_code == 200
    assert order == ["persist", "map"]
    assert "result" in response.text
    assert "done" in response.text


@pytest.mark.asyncio
async def test_get_state_returns_ordered_messages_and_result(
    user_and_client: tuple[str, AsyncClient, str],
) -> None:
    user_id, client, _ = user_and_client

    async with AsyncSessionLocal() as session:
        diagnosis = (await create_diagnosis(session, user_id, "car", "user")).diagnosis
        base = datetime.now(timezone.utc)
        session.add(
            Message(
                diagnosis_id=diagnosis.id,
                role="user",
                content="grinding when braking",
                intent=None,
                phase=None,
                origin=None,
                created_at=base,
            )
        )
        session.add(
            Message(
                diagnosis_id=diagnosis.id,
                role="assistant",
                content=json.dumps(
                    {"phase": "gathering", "intent": "ask", "message": "since when?"}
                ),
                intent="ask",
                phase="gathering",
                origin=Origin.model.value,
                created_at=base + timedelta(seconds=1),
            )
        )
        session.add(
            DiagnosisResultRecord(
                diagnosis_id=diagnosis.id,
                origin=Origin.safety_escalated.value,
                likely_cause="Worn brake pads",
                confidence_pct=90,
                explanation_md="Brake pads worn.",
                safety_critical=True,
                difficulty="professional_only",
                currency="GBP",
                recommended_next_step="seek_professional_urgent",
                also_possible=[],
                parts=[],
                diy_cost_low_pence=None,
                diy_cost_high_pence=None,
                garage_cost_low_pence=14000,
                garage_cost_high_pence=22000,
            )
        )
        await session.commit()

    response = await client.get(f"/diagnosis/{diagnosis.id}")

    assert response.status_code == 200
    body = response.json()
    assert body["id"] == str(diagnosis.id)
    assert [m["role"] for m in body["messages"]] == ["user", "assistant"]
    assert body["messages"][1]["origin"] == "model"
    assert body["result"]["origin"] == "safety_escalated"
    assert body["result"]["diy_cost_low_pence"] is None
    assert body["result"]["garage_cost_low_pence"] == 14000


@pytest.mark.asyncio
async def test_get_state_cross_user_returns_404(
    user_and_client: tuple[str, AsyncClient, str],
) -> None:
    owner_id, _owner_client, _ = user_and_client

    async with AsyncSessionLocal() as session:
        diagnosis = (await create_diagnosis(session, owner_id, "car", "user")).diagnosis

    other_email = f"sse-other-{uuid4()}@test.local"
    async with AsyncSessionLocal() as session:
        other = User(email=other_email, country="GB", password_hash=hash_password("pw"))
        session.add(other)
        await session.commit()
        await session.refresh(other)

    async with _auth_client(str(other.id)) as other_client:
        response = await other_client.get(f"/diagnosis/{diagnosis.id}")

    assert response.status_code == 404
    assert response.json()["detail"] == "Diagnosis not found"

    async with AsyncSessionLocal() as session:
        await session.execute(delete(User).where(User.email == other_email))
        await session.commit()
