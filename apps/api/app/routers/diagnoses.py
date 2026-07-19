from __future__ import annotations

import json
from collections.abc import AsyncIterator
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sse_starlette.sse import EventSourceResponse

from app.api.deps import get_diagnosis_or_404, get_current_user
from app.db.session import AsyncSessionLocal, get_db
from app.models import Diagnosis, DiagnosisStatus
from app.schemas.diagnosis import DiagnosisResultOut, DiagnosisStateOut, MessageOut
from app.services.diagnosis.enforcement import questions_remaining
from app.services.diagnosis.llm_logging import is_over_daily_cap
from app.services.diagnosis.pipeline import run_diagnosis_turn
from app.services.diagnosis.quota import QuotaExceededError
from app.services.diagnosis.sse import outcome_to_event
from app.services.diagnosis.store import (
	append_assistant_outcome,
	append_user_message,
	create_diagnosis,
	get_diagnosis_result,
	list_diagnosis_messages,
	list_message_history,
)

router = APIRouter(prefix="/diagnosis", tags=["diagnosis"])


class CreateDiagnosisRequest(BaseModel):
	car_context: str = ""
	user_context: str = ""


class CreateDiagnosisResponse(BaseModel):
	id: UUID


class DiagnosisTurnRequest(BaseModel):
	user_message: str = Field(min_length=1)
	car_context: str = ""
	user_context: str = ""


@router.post("", response_model=CreateDiagnosisResponse, status_code=status.HTTP_201_CREATED)
async def create_diagnosis_endpoint(
	payload: CreateDiagnosisRequest,
	user_id: str = Depends(get_current_user),
	db: AsyncSession = Depends(get_db),
) -> CreateDiagnosisResponse:
	try:
		diagnosis = await create_diagnosis(
			db,
			user_id,
			car_context=payload.car_context,
			user_context=payload.user_context,
		)
	except QuotaExceededError as exc:
		raise HTTPException(
			status_code=status.HTTP_429_TOO_MANY_REQUESTS,
			detail="Monthly diagnosis quota exceeded",
		) from exc

	return CreateDiagnosisResponse(id=diagnosis.id)


@router.post("/{diagnosis_id}/turn")
async def run_turn_endpoint(
	diagnosis_id: UUID,
	payload: DiagnosisTurnRequest,
	user_id: str = Depends(get_current_user),
	db: AsyncSession = Depends(get_db),
	diagnosis: Diagnosis = Depends(get_diagnosis_or_404),
) -> EventSourceResponse:
	# Pre-stream gates: normal HTTP errors BEFORE opening the stream.
	if diagnosis.status in {DiagnosisStatus.complete, DiagnosisStatus.closed}:
		raise HTTPException(
			status_code=status.HTTP_409_CONFLICT,
			detail="Diagnosis is already complete or closed",
		)

	if await is_over_daily_cap(db):
		# Spend-cap gate: never call the model when over the daily cap.
		raise HTTPException(
			status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
			detail="daily_capacity_reached",
		)

	async def event_stream() -> AsyncIterator[dict]:
		# The request-scoped session is torn down once this handler returns the
		# streaming response, so the generator uses its own session for the turn.
		try:
			async with AsyncSessionLocal() as stream_db:
				# questions_remaining is derived from persisted history, never the client.
				persisted_history = await list_message_history(stream_db, user_id, diagnosis_id)
				remaining = questions_remaining(persisted_history)

				await append_user_message(stream_db, user_id, diagnosis_id, payload.user_message)
				result = await run_diagnosis_turn(
					db=stream_db,
					user_id=user_id,
					history=persisted_history,
					new_user_message=payload.user_message,
					car_context=payload.car_context,
					user_context=payload.user_context,
					questions_remaining=remaining,
				)
				# PERSIST FIRST, then emit exactly one typed frame for the turn.
				await append_assistant_outcome(
					stream_db,
					user_id,
					diagnosis_id,
					result.outcome,
					raw_text=result.raw_text,
				)
			event_name, event_payload = outcome_to_event(result.outcome)
			yield {"event": event_name, "data": json.dumps(event_payload)}
			yield {"event": "done", "data": "{}"}
		except Exception:
			# Never surface a raw 500 mid-stream. The user message is already
			# persisted; the client refetches state and sees the gap.
			yield {"event": "error", "data": json.dumps({"detail": "turn_failed"})}

	return EventSourceResponse(event_stream(), ping=15)


@router.get("/{diagnosis_id}", response_model=DiagnosisStateOut)
async def get_diagnosis_state_endpoint(
	diagnosis_id: UUID,
	user_id: str = Depends(get_current_user),
	db: AsyncSession = Depends(get_db),
	diagnosis: Diagnosis = Depends(get_diagnosis_or_404),
) -> DiagnosisStateOut:
	messages = await list_diagnosis_messages(db, user_id, diagnosis_id)
	result_record = await get_diagnosis_result(db, user_id, diagnosis_id)

	return DiagnosisStateOut(
		id=diagnosis.id,
		status=str(diagnosis.status),
		messages=[MessageOut.model_validate(row) for row in messages],
		result=DiagnosisResultOut.model_validate(result_record) if result_record else None,
	)
