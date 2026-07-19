from __future__ import annotations

import json
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Diagnosis, DiagnosisResultRecord, DiagnosisStatus, Message, MessageRole
from app.services.diagnosis.outcome import Closed, ModelTurn, TurnOutcome
from app.services.diagnosis.prompt_loader import PROMPT_HASH, PROMPT_VERSION
from app.services.diagnosis.quota import check_and_reserve_quota


class DiagnosisNotFoundError(RuntimeError):
    pass


class DiagnosisTerminalError(RuntimeError):
    pass


async def get_diagnosis_for_user(
    db: AsyncSession,
    diagnosis_id: UUID,
    user_id: str,
) -> Diagnosis | None:
    stmt = select(Diagnosis).where(Diagnosis.id == diagnosis_id, Diagnosis.user_id == UUID(user_id))
    return (await db.execute(stmt)).scalar_one_or_none()


async def create_diagnosis(
    db: AsyncSession,
    user_id: str,
    car_context: str,
    user_context: str,
) -> Diagnosis:
    del car_context
    del user_context

    await check_and_reserve_quota(db, user_id)

    diagnosis = Diagnosis(
        user_id=UUID(user_id),
        status=DiagnosisStatus.active,
        prompt_version=PROMPT_VERSION,
        prompt_hash=PROMPT_HASH,
    )
    db.add(diagnosis)
    await db.commit()
    await db.refresh(diagnosis)
    return diagnosis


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

    serialized = raw_text if raw_text.strip() else _serialize_turn_for_storage(outcome)
    phase = outcome.turn.phase
    intent = outcome.turn.intent.value if phase == "gathering" else None

    db.add(
        Message(
            diagnosis_id=diagnosis.id,
            role=MessageRole.assistant,
            content=serialized,
            intent=intent,
            phase=phase,
            origin=outcome.origin.value,
        )
    )

    if phase == "complete":
        result = outcome.turn.result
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
