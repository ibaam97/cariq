from __future__ import annotations

import json
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    Car,
    Diagnosis,
    DiagnosisResultRecord,
    DiagnosisStatus,
    Message,
    MessageRole,
)
from app.schemas.diagnosis import (
    CompleteTurn,
    DiagnosisHomeOut,
    DiagnosisListItemOut,
    GatheringTurn,
    HomeActiveOut,
    HomeRecentItemOut,
)
from app.schemas.judge import JudgeIssue, JudgeOutcome
from app.services.diagnosis.enforcement import count_asked
from app.services.diagnosis.outcome import Closed, ModelTurn, TurnOutcome
from app.services.diagnosis.prompt_loader import PROMPT_HASH, PROMPT_VERSION
from app.services.diagnosis.quota import check_and_reserve_quota, get_usage

HOME_RECENT_LIMIT = 20


class DiagnosisNotFoundError(RuntimeError):
    pass


class DiagnosisTerminalError(RuntimeError):
    pass


@dataclass(frozen=True)
class DiagnosisCreation:
    diagnosis: Diagnosis
    resumed: bool


async def get_diagnosis_for_user(
    db: AsyncSession,
    diagnosis_id: UUID,
    user_id: str,
) -> Diagnosis | None:
    stmt = select(Diagnosis).where(Diagnosis.id == diagnosis_id, Diagnosis.user_id == UUID(user_id))
    return (await db.execute(stmt)).scalar_one_or_none()


async def get_active_diagnosis(db: AsyncSession, user_id: str) -> Diagnosis | None:
    stmt = (
        select(Diagnosis)
        .where(Diagnosis.user_id == UUID(user_id), Diagnosis.status == DiagnosisStatus.active)
        .order_by(Diagnosis.created_at.desc(), Diagnosis.id.desc())
        .limit(1)
    )
    return (await db.execute(stmt)).scalar_one_or_none()


async def create_diagnosis(
    db: AsyncSession,
    user_id: str,
    car_context: str,
    user_context: str,
    *,
    car_id: str | None = None,
) -> DiagnosisCreation:
    # One active diagnosis per user: one problem at a time. Resuming the existing
    # active never consumes quota — this prevents quota-dodging via abandoned
    # actives and keeps the home page a binary (continue XOR start new).
    existing = await get_active_diagnosis(db, user_id)
    if existing is not None:
        return DiagnosisCreation(diagnosis=existing, resumed=True)

    await check_and_reserve_quota(db, user_id)

    diagnosis = Diagnosis(
        user_id=UUID(user_id),
        car_id=UUID(car_id) if car_id else None,
        status=DiagnosisStatus.active,
        prompt_version=PROMPT_VERSION,
        prompt_hash=PROMPT_HASH,
        car_context=car_context,
        user_context=user_context,
    )
    db.add(diagnosis)
    await db.commit()
    await db.refresh(diagnosis)
    return DiagnosisCreation(diagnosis=diagnosis, resumed=False)


async def append_user_message(
    db: AsyncSession,
    user_id: str,
    diagnosis_id: UUID,
    content: str,
) -> None:
    diagnosis = await get_diagnosis_for_user(db, diagnosis_id, user_id)
    if diagnosis is None:
        raise DiagnosisNotFoundError("Diagnosis not found")
    if diagnosis.status in {DiagnosisStatus.complete, DiagnosisStatus.closed}:
        raise DiagnosisTerminalError("Diagnosis is already terminal")

    db.add(
        Message(
            diagnosis_id=diagnosis.id,
            role=MessageRole.user,
            content=content,
            intent=None,
            phase=None,
            origin=None,
        )
    )
    await db.commit()


def _serialize_turn_for_storage(turn: ModelTurn) -> str:
    return json.dumps(turn.turn.model_dump(mode="python"), ensure_ascii=True)


def _closed_content(reason: str) -> str:
    return f"[closed] reason={reason}"


async def append_assistant_outcome(
    db: AsyncSession,
    user_id: str,
    diagnosis_id: UUID,
    outcome: TurnOutcome,
    raw_text: str,
    judge_outcome: JudgeOutcome | None = None,
    judge_issues: list[JudgeIssue] | None = None,
) -> None:
    diagnosis = await get_diagnosis_for_user(db, diagnosis_id, user_id)
    if diagnosis is None:
        raise DiagnosisNotFoundError("Diagnosis not found")
    if diagnosis.status in {DiagnosisStatus.complete, DiagnosisStatus.closed}:
        raise DiagnosisTerminalError("Diagnosis is already terminal")

    if isinstance(outcome, Closed):
        db.add(
            Message(
                diagnosis_id=diagnosis.id,
                role=MessageRole.assistant,
                content=_closed_content(outcome.reason.value),
                intent=None,
                phase=None,
                origin=None,
            )
        )
        diagnosis.status = DiagnosisStatus.closed
        await db.commit()
        return

    if not isinstance(outcome, ModelTurn):
        raise TypeError("Unexpected non-closed outcome")

    turn = outcome.turn
    serialized = raw_text if raw_text.strip() else _serialize_turn_for_storage(outcome)
    if isinstance(turn, GatheringTurn):
        phase: str = turn.phase
        intent: str | None = turn.intent.value
        message_payload = Message(
            diagnosis_id=diagnosis.id,
            role=MessageRole.assistant,
            content=serialized,
            intent=intent,
            phase=phase,
            origin=outcome.origin.value,
        )
        db.add(message_payload)
    elif isinstance(turn, CompleteTurn):
        phase = turn.phase
        intent = None
        message_payload = Message(
            diagnosis_id=diagnosis.id,
            role=MessageRole.assistant,
            content=serialized,
            intent=intent,
            phase=phase,
            origin=outcome.origin.value,
        )
        db.add(message_payload)
        result = turn.result
        diy_low = result.diy_cost_pence.low if result.diy_cost_pence is not None else None
        diy_high = result.diy_cost_pence.high if result.diy_cost_pence is not None else None

        db.add(
            DiagnosisResultRecord(
                diagnosis_id=diagnosis.id,
                origin=outcome.origin.value,
                likely_cause=result.likely_cause,
                confidence_pct=result.confidence_pct,
                explanation_md=result.explanation_md,
                safety_critical=result.safety_critical,
                difficulty=result.difficulty.value,
                currency=result.currency.value,
                recommended_next_step=result.recommended_next_step.value,
                also_possible=[item.model_dump(mode="python") for item in result.also_possible],
                parts=[item.model_dump(mode="python") for item in result.parts],
                diy_cost_low_pence=diy_low,
                diy_cost_high_pence=diy_high,
                garage_cost_low_pence=result.garage_cost_pence.low,
                garage_cost_high_pence=result.garage_cost_pence.high,
                judge_outcome=judge_outcome.value if judge_outcome is not None else None,
                judge_issues=[issue.value for issue in judge_issues or []]
                if judge_outcome is not None
                else None,
            )
        )
        diagnosis.status = DiagnosisStatus.complete

    await db.commit()


async def list_message_history(
    db: AsyncSession,
    user_id: str,
    diagnosis_id: UUID,
) -> list[dict[str, str]]:
    diagnosis = await get_diagnosis_for_user(db, diagnosis_id, user_id)
    if diagnosis is None:
        raise DiagnosisNotFoundError("Diagnosis not found")

    stmt = (
        select(Message)
        .where(Message.diagnosis_id == diagnosis.id)
        .order_by(Message.created_at.asc(), Message.id.asc())
    )
    rows = list((await db.execute(stmt)).scalars().all())
    return [{"role": str(row.role), "content": row.content} for row in rows]


async def list_diagnosis_messages(
    db: AsyncSession,
    user_id: str,
    diagnosis_id: UUID,
) -> list[Message]:
    diagnosis = await get_diagnosis_for_user(db, diagnosis_id, user_id)
    if diagnosis is None:
        raise DiagnosisNotFoundError("Diagnosis not found")

    stmt = (
        select(Message)
        .where(Message.diagnosis_id == diagnosis.id)
        .order_by(Message.created_at.asc(), Message.id.asc())
    )
    return list((await db.execute(stmt)).scalars().all())


async def abandon_diagnosis(
    db: AsyncSession,
    user_id: str,
    diagnosis_id: UUID,
) -> Diagnosis:
    # Frees the single active slot so the user can start a new diagnosis. Quota
    # is NOT refunded (it was consumed on create — consistent with consume-first).
    diagnosis = await get_diagnosis_for_user(db, diagnosis_id, user_id)
    if diagnosis is None:
        raise DiagnosisNotFoundError("Diagnosis not found")
    if diagnosis.status in {DiagnosisStatus.complete, DiagnosisStatus.closed}:
        raise DiagnosisTerminalError("Diagnosis is already terminal")

    db.add(
        Message(
            diagnosis_id=diagnosis.id,
            role=MessageRole.assistant,
            content=_closed_content("abandoned"),
            intent=None,
            phase=None,
            origin=None,
        )
    )
    diagnosis.status = DiagnosisStatus.closed
    await db.commit()
    await db.refresh(diagnosis)
    return diagnosis


async def get_diagnosis_result(
    db: AsyncSession,
    user_id: str,
    diagnosis_id: UUID,
) -> DiagnosisResultRecord | None:
    diagnosis = await get_diagnosis_for_user(db, diagnosis_id, user_id)
    if diagnosis is None:
        raise DiagnosisNotFoundError("Diagnosis not found")

    stmt = select(DiagnosisResultRecord).where(
        DiagnosisResultRecord.diagnosis_id == diagnosis.id
    )
    return (await db.execute(stmt)).scalar_one_or_none()


async def list_diagnoses(db: AsyncSession, user_id: str) -> list[DiagnosisListItemOut]:
    # Ownership-scoped history, newest first. likely_cause comes from the 1:1
    # result row (null for active/closed diagnoses without a result). Raw car
    # fields come from the linked car (null if the car was later deleted); the
    # display label is composed at the UI boundary.
    stmt = (
        select(
            Diagnosis.id,
            Diagnosis.status,
            Diagnosis.created_at,
            Diagnosis.car_id,
            DiagnosisResultRecord.likely_cause,
            Car.make,
            Car.model,
            Car.year,
        )
        .outerjoin(
            DiagnosisResultRecord,
            DiagnosisResultRecord.diagnosis_id == Diagnosis.id,
        )
        .outerjoin(Car, Car.id == Diagnosis.car_id)
        .where(Diagnosis.user_id == UUID(user_id))
        .order_by(Diagnosis.created_at.desc(), Diagnosis.id.desc())
    )
    rows = (await db.execute(stmt)).all()
    return [
        DiagnosisListItemOut(
            id=row.id,
            status=row.status.value,
            likely_cause=row.likely_cause,
            created_at=row.created_at,
            car_id=row.car_id,
            car_make=row.make,
            car_model=row.model,
            car_year=row.year,
        )
        for row in rows
    ]


def _assistant_preview(content: str) -> str:
    # Assistant messages are persisted as serialized turn JSON; surface the
    # human-readable line (the question, or the likely cause) for the banner.
    text = content.strip()
    if text.startswith("[closed]"):
        return "Diagnosis closed."
    try:
        raw = json.loads(text)
    except json.JSONDecodeError:
        return text
    if not isinstance(raw, dict):
        return text
    if raw.get("phase") == "gathering":
        return str(raw.get("message", ""))
    if raw.get("phase") == "complete":
        result = raw.get("result", {})
        cause = result.get("likely_cause", "") if isinstance(result, dict) else ""
        return str(cause)
    return text


async def get_home(db: AsyncSession, user_id: str) -> DiagnosisHomeOut:
    # One round trip for the hub: the resumable active (if any), live quota
    # numbers, and terminal history. All ownership-scoped to user_id.
    active = await get_active_diagnosis(db, user_id)
    active_out: HomeActiveOut | None = None
    if active is not None:
        msg_stmt = (
            select(Message.role, Message.content)
            .where(Message.diagnosis_id == active.id)
            .order_by(Message.created_at.asc(), Message.id.asc())
        )
        rows = (await db.execute(msg_stmt)).all()
        history = [{"role": str(row.role), "content": row.content} for row in rows]
        last_assistant = next(
            (row.content for row in reversed(rows) if str(row.role) == MessageRole.assistant.value),
            None,
        )
        active_out = HomeActiveOut(
            id=active.id,
            last_message_preview=_assistant_preview(last_assistant) if last_assistant else None,
            questions_answered=count_asked(history),
            updated_at=active.updated_at,
        )

    usage = await get_usage(db, user_id)

    recent_stmt = (
        select(
            Diagnosis.id,
            Diagnosis.status,
            Diagnosis.created_at,
            DiagnosisResultRecord.likely_cause,
            DiagnosisResultRecord.safety_critical,
        )
        .outerjoin(
            DiagnosisResultRecord,
            DiagnosisResultRecord.diagnosis_id == Diagnosis.id,
        )
        .where(
            Diagnosis.user_id == UUID(user_id),
            Diagnosis.status.in_([DiagnosisStatus.complete, DiagnosisStatus.closed]),
        )
        .order_by(Diagnosis.created_at.desc(), Diagnosis.id.desc())
        .limit(HOME_RECENT_LIMIT)
    )
    recent_rows = (await db.execute(recent_stmt)).all()
    recent = [
        HomeRecentItemOut(
            id=row.id,
            status=row.status.value,
            likely_cause=row.likely_cause,
            safety_critical=bool(row.safety_critical),
            created_at=row.created_at,
        )
        for row in recent_rows
    ]

    return DiagnosisHomeOut(active=active_out, usage=usage, recent=recent)
