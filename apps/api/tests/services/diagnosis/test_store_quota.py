from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from sqlalchemy import delete, select

from app.db.session import AsyncSessionLocal
from app.models import (
    DiagnosisResultRecord,
    DiagnosisStatus,
    Message,
    UsageCounter,
    User,
)
from app.schemas.diagnosis import CompleteTurn, CostRange, DiagnosisResult, GatheringTurn
from app.services.diagnosis.enforcement import count_asked, questions_remaining
from app.services.diagnosis.outcome import Closed, ClosedReason, ModelTurn, Origin
from app.services.diagnosis.quota import QuotaExceededError, check_and_reserve_quota
from app.services.diagnosis.store import (
    DiagnosisTerminalError,
    append_assistant_outcome,
    append_user_message,
    create_diagnosis,
    get_active_diagnosis,
    get_diagnosis_for_user,
    list_message_history,
)


def _result_payload() -> DiagnosisResult:
    return DiagnosisResult(
        likely_cause="Brake fluid leak",
        confidence_pct=77,
        also_possible=[{"cause": "Worn pad", "why": "Can add pedal travel."}],
        explanation_md="Brake fluid is visible near the rear calliper.",
        safety_critical=True,
        difficulty="professional_only",
        currency="GBP",
        diy_cost_pence=None,
        garage_cost_pence=CostRange(low=15000, high=35000),
        parts=[{"name": "Brake line", "approx_cost_pence": None}],
        recommended_next_step="seek_professional_urgent",
    )


async def _create_user(email: str, *, tier: str = "free", country: str = "GB") -> User:
    async with AsyncSessionLocal() as session:
        user = User(email=email, country=country, password_hash="hash", tier=tier)
        session.add(user)
        await session.commit()
        await session.refresh(user)
        return user


async def _cleanup_users(*emails: str) -> None:
    async with AsyncSessionLocal() as session:
        await session.execute(delete(User).where(User.email.in_(list(emails))))
        await session.commit()


async def _close_active(user_id: str) -> None:
    # Terminalise the active diagnosis so the next create is a genuine new one
    # (the one-active rule otherwise resumes it without consuming quota).
    async with AsyncSessionLocal() as session:
        active = await get_active_diagnosis(session, user_id)
        assert active is not None
        active.status = DiagnosisStatus.closed
        await session.commit()


@pytest.mark.asyncio
async def test_quota_three_creates_pass_fourth_fails() -> None:
    email = f"quota-{uuid4()}@test.local"
    user = await _create_user(email)

    try:
        for _ in range(3):
            async with AsyncSessionLocal() as session:
                await create_diagnosis(session, str(user.id), "car", "user")
            await _close_active(str(user.id))

        async with AsyncSessionLocal() as session:
            with pytest.raises(QuotaExceededError):
                await create_diagnosis(session, str(user.id), "car", "user")
    finally:
        await _cleanup_users(email)


@pytest.mark.asyncio
async def test_create_diagnosis_increments_usage_counter_by_n() -> None:
    email = f"count-{uuid4()}@test.local"
    user = await _create_user(email)
    month = datetime.now(UTC).strftime("%Y-%m")

    try:
        # Three genuine creates: close the active between each so the one-active
        # rule doesn't short-circuit to a (quota-free) resume.
        for _ in range(3):
            async with AsyncSessionLocal() as session:
                await create_diagnosis(session, str(user.id), "car", "user")
            await _close_active(str(user.id))

        async with AsyncSessionLocal() as session:
            stmt = select(UsageCounter.count).where(
                UsageCounter.user_id == user.id,
                UsageCounter.month == month,
            )
            assert (await session.execute(stmt)).scalar_one() == 3

        # Fourth create is rejected, and the counter stays over the limit.
        async with AsyncSessionLocal() as session:
            with pytest.raises(QuotaExceededError):
                await create_diagnosis(session, str(user.id), "car", "user")

        async with AsyncSessionLocal() as session:
            stmt = select(UsageCounter.count).where(
                UsageCounter.user_id == user.id,
                UsageCounter.month == month,
            )
            assert (await session.execute(stmt)).scalar_one() == 4
    finally:
        await _cleanup_users(email)


@pytest.mark.asyncio
async def test_create_with_active_returns_same_id_and_skips_quota() -> None:
    email = f"active-{uuid4()}@test.local"
    user = await _create_user(email)
    month = datetime.now(UTC).strftime("%Y-%m")

    try:
        async with AsyncSessionLocal() as session:
            first = await create_diagnosis(session, str(user.id), "car", "user")
            assert first.resumed is False

        async with AsyncSessionLocal() as session:
            second = await create_diagnosis(session, str(user.id), "car", "user")
            assert second.resumed is True
            assert second.diagnosis.id == first.diagnosis.id

        # Only the genuine first create consumed quota.
        async with AsyncSessionLocal() as session:
            stmt = select(UsageCounter.count).where(
                UsageCounter.user_id == user.id,
                UsageCounter.month == month,
            )
            assert (await session.execute(stmt)).scalar_one() == 1
    finally:
        await _cleanup_users(email)


@pytest.mark.asyncio
async def test_create_without_active_consumes_quota() -> None:
    email = f"noactive-{uuid4()}@test.local"
    user = await _create_user(email)
    month = datetime.now(UTC).strftime("%Y-%m")

    try:
        async with AsyncSessionLocal() as session:
            first = await create_diagnosis(session, str(user.id), "car", "user")
            assert first.resumed is False
        await _close_active(str(user.id))

        async with AsyncSessionLocal() as session:
            second = await create_diagnosis(session, str(user.id), "car", "user")
            assert second.resumed is False
            assert second.diagnosis.id != first.diagnosis.id

        async with AsyncSessionLocal() as session:
            stmt = select(UsageCounter.count).where(
                UsageCounter.user_id == user.id,
                UsageCounter.month == month,
            )
            assert (await session.execute(stmt)).scalar_one() == 2
    finally:
        await _cleanup_users(email)


@pytest.mark.asyncio
async def test_quota_resets_next_month_and_is_user_scoped() -> None:
    email_a = f"quota-a-{uuid4()}@test.local"
    email_b = f"quota-b-{uuid4()}@test.local"
    user_a = await _create_user(email_a)
    user_b = await _create_user(email_b)

    try:
        async with AsyncSessionLocal() as session:
            for _ in range(3):
                await check_and_reserve_quota(
                    session,
                    str(user_a.id),
                    now=datetime(2026, 7, 5, tzinfo=UTC),
                )

            with pytest.raises(QuotaExceededError):
                await check_and_reserve_quota(
                    session,
                    str(user_a.id),
                    now=datetime(2026, 7, 5, tzinfo=UTC),
                )

            await check_and_reserve_quota(
                session,
                str(user_a.id),
                now=datetime(2026, 8, 1, tzinfo=UTC),
            )

            for _ in range(3):
                await check_and_reserve_quota(
                    session,
                    str(user_b.id),
                    now=datetime(2026, 7, 5, tzinfo=UTC),
                )
    finally:
        await _cleanup_users(email_a, email_b)


@pytest.mark.asyncio
async def test_quota_race_on_last_slot_allows_exactly_one_success() -> None:
    email = f"quota-race-{uuid4()}@test.local"
    user = await _create_user(email)

    try:
        async with AsyncSessionLocal() as session:
            await check_and_reserve_quota(
                session, str(user.id), now=datetime(2026, 7, 5, tzinfo=UTC)
            )
            await check_and_reserve_quota(
                session, str(user.id), now=datetime(2026, 7, 5, tzinfo=UTC)
            )

        async def reserve_once() -> str:
            async with AsyncSessionLocal() as session:
                try:
                    await check_and_reserve_quota(
                        session,
                        str(user.id),
                        now=datetime(2026, 7, 5, tzinfo=UTC),
                    )
                    return "ok"
                except QuotaExceededError:
                    return "quota"

        r1, r2 = await asyncio.gather(reserve_once(), reserve_once())
        assert sorted([r1, r2]) == ["ok", "quota"]

        async with AsyncSessionLocal() as session:
            stmt = select(UsageCounter.count).where(
                UsageCounter.user_id == user.id,
                UsageCounter.month == "2026-07",
            )
            final_count = (await session.execute(stmt)).scalar_one()
            assert final_count == 4
    finally:
        await _cleanup_users(email)


@pytest.mark.asyncio
async def test_get_diagnosis_for_user_enforces_ownership() -> None:
    email_a = f"own-a-{uuid4()}@test.local"
    email_b = f"own-b-{uuid4()}@test.local"
    user_a = await _create_user(email_a)
    user_b = await _create_user(email_b)

    try:
        async with AsyncSessionLocal() as session:
            creation = await create_diagnosis(session, str(user_a.id), "car", "user")
            diagnosis_id = creation.diagnosis.id

        async with AsyncSessionLocal() as session:
            seen_by_owner = await get_diagnosis_for_user(session, diagnosis_id, str(user_a.id))
            seen_by_other = await get_diagnosis_for_user(session, diagnosis_id, str(user_b.id))

        assert seen_by_owner is not None
        assert seen_by_other is None
    finally:
        await _cleanup_users(email_a, email_b)


@pytest.mark.asyncio
async def test_terminal_guard_blocks_appending_to_complete_or_closed() -> None:
    email = f"terminal-{uuid4()}@test.local"
    user = await _create_user(email)

    try:
        async with AsyncSessionLocal() as session:
            creation = await create_diagnosis(session, str(user.id), "car", "user")
            diagnosis_complete = creation.diagnosis
            await append_assistant_outcome(
                session,
                str(user.id),
                diagnosis_complete.id,
                ModelTurn(
                    turn=CompleteTurn(phase="complete", result=_result_payload()),
                    origin=Origin.safety_escalated,
                ),
                raw_text=json.dumps(
                    {
                        "phase": "complete",
                        "result": _result_payload().model_dump(mode="python"),
                    }
                ),
            )

        async with AsyncSessionLocal() as session:
            with pytest.raises(DiagnosisTerminalError):
                await append_user_message(
                    session, str(user.id), diagnosis_complete.id, "one more message"
                )

        async with AsyncSessionLocal() as session:
            creation = await create_diagnosis(session, str(user.id), "car", "user")
            diagnosis_closed = creation.diagnosis
            await append_assistant_outcome(
                session,
                str(user.id),
                diagnosis_closed.id,
                Closed(reason=ClosedReason.off_topic),
                raw_text="",
            )

        async with AsyncSessionLocal() as session:
            with pytest.raises(DiagnosisTerminalError):
                await append_user_message(
                    session, str(user.id), diagnosis_closed.id, "one more message"
                )
    finally:
        await _cleanup_users(email)


@pytest.mark.asyncio
async def test_complete_outcome_persists_origin_and_result_row() -> None:
    email = f"complete-{uuid4()}@test.local"
    user = await _create_user(email)

    try:
        async with AsyncSessionLocal() as session:
            diagnosis = (await create_diagnosis(session, str(user.id), "car", "user")).diagnosis
            result = _result_payload()
            raw = json.dumps({"phase": "complete", "result": result.model_dump(mode="python")})

            await append_assistant_outcome(
                session,
                str(user.id),
                diagnosis.id,
                ModelTurn(
                    turn=CompleteTurn(phase="complete", result=result),
                    origin=Origin.safety_escalated,
                ),
                raw_text=raw,
            )

            msg_stmt = select(Message).where(Message.diagnosis_id == diagnosis.id)
            message = (await session.execute(msg_stmt)).scalar_one()

            result_stmt = select(DiagnosisResultRecord).where(
                DiagnosisResultRecord.diagnosis_id == diagnosis.id
            )
            record = (await session.execute(result_stmt)).scalar_one()

        assert message.origin == Origin.safety_escalated.value
        assert record.origin == Origin.safety_escalated.value
        assert record.diy_cost_low_pence is None
        assert record.diy_cost_high_pence is None
        assert record.garage_cost_low_pence == 15000
        assert record.garage_cost_high_pence == 35000
    finally:
        await _cleanup_users(email)


@pytest.mark.asyncio
async def test_closed_outcome_sets_status_closed_and_writes_no_result() -> None:
    email = f"closed-{uuid4()}@test.local"
    user = await _create_user(email)

    try:
        async with AsyncSessionLocal() as session:
            diagnosis = (await create_diagnosis(session, str(user.id), "car", "user")).diagnosis

            await append_assistant_outcome(
                session,
                str(user.id),
                diagnosis.id,
                Closed(reason=ClosedReason.off_topic),
                raw_text="ignored",
            )

            await session.refresh(diagnosis)

            result_stmt = select(DiagnosisResultRecord).where(
                DiagnosisResultRecord.diagnosis_id == diagnosis.id
            )
            results = list((await session.execute(result_stmt)).scalars().all())

            msg_stmt = select(Message).where(Message.diagnosis_id == diagnosis.id)
            messages = list((await session.execute(msg_stmt)).scalars().all())

        assert diagnosis.status == "closed"
        assert len(results) == 0
        assert len(messages) == 1
        assert messages[0].content.startswith("[closed]")
    finally:
        await _cleanup_users(email)


@pytest.mark.asyncio
async def test_questions_remaining_derived_from_persisted_history() -> None:
    email = f"history-{uuid4()}@test.local"
    user = await _create_user(email)

    try:
        async with AsyncSessionLocal() as session:
            diagnosis = (await create_diagnosis(session, str(user.id), "car", "user")).diagnosis
            await append_user_message(session, str(user.id), diagnosis.id, "First symptom")
            await append_assistant_outcome(
                session,
                str(user.id),
                diagnosis.id,
                ModelTurn(
                    turn=GatheringTurn(phase="gathering", intent="ask", message="Question 1"),
                    origin=Origin.model,
                ),
                raw_text=json.dumps(
                    {"phase": "gathering", "intent": "ask", "message": "Question 1"}
                ),
            )
            await append_user_message(session, str(user.id), diagnosis.id, "Second symptom")
            await append_assistant_outcome(
                session,
                str(user.id),
                diagnosis.id,
                ModelTurn(
                    turn=GatheringTurn(phase="gathering", intent="ask", message="Question 2"),
                    origin=Origin.model,
                ),
                raw_text=json.dumps(
                    {"phase": "gathering", "intent": "ask", "message": "Question 2"}
                ),
            )

            history = await list_message_history(session, str(user.id), diagnosis.id)

        assert count_asked(history) == 2
        assert questions_remaining(history) == 2
    finally:
        await _cleanup_users(email)
