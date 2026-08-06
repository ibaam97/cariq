from __future__ import annotations

import json
from collections.abc import AsyncIterator
from datetime import UTC, date, datetime
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete

from app.core.security import create_access_token, hash_password
from app.db.session import AsyncSessionLocal
from app.main import app
from app.models import DiagnosisStatus, Message, User
from app.schemas.diagnosis import CompleteTurn, CostRange, DiagnosisResult
from app.services.diagnosis.outcome import ModelTurn, Origin
from app.services.diagnosis.quota import QuotaExceededError
from app.services.diagnosis.store import (
    append_assistant_outcome,
    create_diagnosis,
    get_active_diagnosis,
)


async def _close_active(user_id: str) -> None:
    # Terminalise the active so the next create is genuinely new (the one-active
    # rule otherwise resumes it without consuming quota).
    async with AsyncSessionLocal() as session:
        active = await get_active_diagnosis(session, user_id)
        assert active is not None
        active.status = DiagnosisStatus.closed
        await session.commit()


def _auth_client(user_id: str) -> AsyncClient:
    token = create_access_token(user_id)
    return AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
        headers={"Authorization": f"Bearer {token}"},
    )


def _expected_reset() -> str:
    now = datetime.now(UTC)
    if now.month == 12:
        return date(now.year + 1, 1, 1).isoformat()
    return date(now.year, now.month + 1, 1).isoformat()


def _complete_outcome() -> ModelTurn:
    result = DiagnosisResult(
        likely_cause="Worn brake pads",
        confidence_pct=82,
        also_possible=[],
        explanation_md="Signs point to worn front pads.",
        safety_critical=True,
        difficulty="professional_only",
        currency="GBP",
        diy_cost_pence=None,
        garage_cost_pence=CostRange(low=14000, high=22000),
        parts=[],
        recommended_next_step="seek_professional_urgent",
    )
    return ModelTurn(
        turn=CompleteTurn(phase="complete", result=result),
        origin=Origin.safety_escalated,
    )


@pytest.fixture
async def user_and_client() -> AsyncIterator[tuple[str, AsyncClient, str]]:
    email = f"usage-{uuid4()}@test.local"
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
async def test_usage_zero_used_for_new_user(
    user_and_client: tuple[str, AsyncClient, str],
) -> None:
    _, client, _ = user_and_client

    response = await client.get("/usage")

    assert response.status_code == 200
    body = response.json()
    assert body["used"] == 0
    assert body["limit"] == 3
    assert body["remaining"] == 3
    assert body["is_pro"] is False
    assert body["month"] == datetime.now(UTC).strftime("%Y-%m")
    assert body["resets_on"] == _expected_reset()


@pytest.mark.asyncio
async def test_usage_reflects_creates(
    user_and_client: tuple[str, AsyncClient, str],
) -> None:
    user_id, client, _ = user_and_client

    for _ in range(2):
        async with AsyncSessionLocal() as session:
            await create_diagnosis(session, user_id, "car", "user")
        await _close_active(user_id)

    body = (await client.get("/usage")).json()
    assert body["used"] == 2
    assert body["remaining"] == 1


@pytest.mark.asyncio
async def test_usage_over_limit_reports_zero_remaining(
    user_and_client: tuple[str, AsyncClient, str],
) -> None:
    user_id, client, _ = user_and_client

    for _ in range(3):
        async with AsyncSessionLocal() as session:
            await create_diagnosis(session, user_id, "car", "user")
        await _close_active(user_id)
    async with AsyncSessionLocal() as session:
        with pytest.raises(QuotaExceededError):
            await create_diagnosis(session, user_id, "car", "user")

    body = (await client.get("/usage")).json()
    assert body["remaining"] == 0
    assert body["used"] == 4


@pytest.mark.asyncio
async def test_usage_is_ownership_scoped(
    user_and_client: tuple[str, AsyncClient, str],
) -> None:
    owner_id, _owner_client, _ = user_and_client

    async with AsyncSessionLocal() as session:
        for _ in range(2):
            await create_diagnosis(session, owner_id, "car", "user")

    other_email = f"usage-other-{uuid4()}@test.local"
    async with AsyncSessionLocal() as session:
        other = User(email=other_email, country="GB", password_hash=hash_password("pw"))
        session.add(other)
        await session.commit()
        await session.refresh(other)

    async with _auth_client(str(other.id)) as other_client:
        body = (await other_client.get("/usage")).json()

    assert body["used"] == 0
    assert body["remaining"] == 3

    async with AsyncSessionLocal() as session:
        await session.execute(delete(User).where(User.email == other_email))
        await session.commit()


@pytest.mark.asyncio
async def test_list_diagnoses_newest_first_with_likely_cause(
    user_and_client: tuple[str, AsyncClient, str],
) -> None:
    user_id, client, _ = user_and_client

    async with AsyncSessionLocal() as session:
        first = (await create_diagnosis(session, user_id, "car", "user")).diagnosis
    await _close_active(user_id)
    async with AsyncSessionLocal() as session:
        second = (await create_diagnosis(session, user_id, "car", "user")).diagnosis
        await append_assistant_outcome(
            session,
            user_id,
            second.id,
            _complete_outcome(),
            raw_text=json.dumps({"phase": "complete"}),
        )

    body = (await client.get("/diagnoses")).json()

    assert [item["id"] for item in body] == [str(second.id), str(first.id)]
    assert body[0]["status"] == "complete"
    assert body[0]["likely_cause"] == "Worn brake pads"
    assert body[1]["likely_cause"] is None


@pytest.mark.asyncio
async def test_list_diagnoses_is_ownership_scoped(
    user_and_client: tuple[str, AsyncClient, str],
) -> None:
    owner_id, _owner_client, _ = user_and_client

    async with AsyncSessionLocal() as session:
        await create_diagnosis(session, owner_id, "car", "user")

    other_email = f"hist-other-{uuid4()}@test.local"
    async with AsyncSessionLocal() as session:
        other = User(email=other_email, country="GB", password_hash=hash_password("pw"))
        session.add(other)
        await session.commit()
        await session.refresh(other)

    async with _auth_client(str(other.id)) as other_client:
        body = (await other_client.get("/diagnoses")).json()

    assert body == []

    async with AsyncSessionLocal() as session:
        await session.execute(delete(User).where(User.email == other_email))
        await session.commit()


@pytest.mark.asyncio
async def test_home_shows_active_preview_usage_and_recent(
    user_and_client: tuple[str, AsyncClient, str],
) -> None:
    user_id, client, _ = user_and_client

    # A completed (terminal) diagnosis for history; completing it frees the slot.
    async with AsyncSessionLocal() as session:
        done = (await create_diagnosis(session, user_id, "car", "user")).diagnosis
        await append_assistant_outcome(
            session,
            user_id,
            done.id,
            _complete_outcome(),
            raw_text=json.dumps({"phase": "complete"}),
        )

    # A genuinely new active diagnosis with one asked question.
    async with AsyncSessionLocal() as session:
        active = (await create_diagnosis(session, user_id, "car", "user")).diagnosis
        session.add(
            Message(
                diagnosis_id=active.id,
                role="assistant",
                content=json.dumps(
                    {"phase": "gathering", "intent": "ask", "message": "How long has it happened?"}
                ),
                intent="ask",
                phase="gathering",
                origin=Origin.model.value,
            )
        )
        await session.commit()

    body = (await client.get("/diagnoses/home")).json()

    assert body["active"]["id"] == str(active.id)
    assert body["active"]["last_message_preview"] == "How long has it happened?"
    assert body["active"]["questions_answered"] == 1
    assert body["usage"]["used"] == 2
    assert body["usage"]["remaining"] == 1
    # recent is terminal-only and newest-first; the active must not appear.
    assert [item["id"] for item in body["recent"]] == [str(done.id)]
    assert body["recent"][0]["status"] == "complete"
    assert body["recent"][0]["safety_critical"] is True


@pytest.mark.asyncio
async def test_home_is_ownership_scoped(
    user_and_client: tuple[str, AsyncClient, str],
) -> None:
    owner_id, _owner_client, _ = user_and_client

    async with AsyncSessionLocal() as session:
        await create_diagnosis(session, owner_id, "car", "user")

    other_email = f"home-other-{uuid4()}@test.local"
    async with AsyncSessionLocal() as session:
        other = User(email=other_email, country="GB", password_hash=hash_password("pw"))
        session.add(other)
        await session.commit()
        await session.refresh(other)

    async with _auth_client(str(other.id)) as other_client:
        body = (await other_client.get("/diagnoses/home")).json()

    assert body["active"] is None
    assert body["recent"] == []
    assert body["usage"]["used"] == 0
    assert body["usage"]["remaining"] == 3

    async with AsyncSessionLocal() as session:
        await session.execute(delete(User).where(User.email == other_email))
        await session.commit()
