from __future__ import annotations

import json
from collections.abc import AsyncIterator
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sse_starlette.sse import EventSourceResponse

from app.api.deps import get_current_user, get_diagnosis_or_404
from app.db.session import AsyncSessionLocal, get_db
from app.models import Diagnosis, DiagnosisStatus
from app.schemas.diagnosis import (
	DiagnosisHomeOut,
	DiagnosisListItemOut,
	DiagnosisResultOut,
	DiagnosisStateOut,
	MessageOut,
	UsageOut,
)
from app.services.auth import get_user
from app.services.cars import get_car_for_user
from app.services.diagnosis.context import format_car_context
from app.services.diagnosis.enforcement import questions_remaining
from app.services.diagnosis.llm_logging import is_over_daily_cap
from app.services.diagnosis.pipeline import run_diagnosis_turn
from app.services.diagnosis.quota import QuotaExceededError, get_usage
from app.services.diagnosis.sse import outcome_to_event
from app.services.diagnosis.store import (
	abandon_diagnosis,
	append_assistant_outcome,
	append_user_message,
	create_diagnosis,
	get_diagnosis_result,
	get_home,
	list_diagnoses,
	list_diagnosis_messages,
	list_message_history,
)
from app.services.user_context import build_user_context

router = APIRouter(prefix="/diagnosis", tags=["diagnosis"])
# /usage and /diagnoses live outside the /diagnosis prefix.
account_router = APIRouter(tags=["diagnosis"])


class CreateDiagnosisRequest(BaseModel):
	car_id: UUID | None = None


class CreateDiagnosisResponse(BaseModel):
	id: UUID
	resumed: bool = False


class AbandonDiagnosisResponse(BaseModel):
	id: UUID
	status: str


class DiagnosisTurnRequest(BaseModel):
	user_message: str = Field(min_length=1)


@router.post("", response_model=CreateDiagnosisResponse, status_code=status.HTTP_201_CREATED)
async def create_diagnosis_endpoint(
	payload: CreateDiagnosisRequest,
	user_id: str = Depends(get_current_user),
	db: AsyncSession = Depends(get_db),
) -> CreateDiagnosisResponse:
	# Build the car context server-side from the owned car — never trust a
	# client-supplied context string. The snapshot is then injected on every turn.
	car_context = ""
	car_id: str | None = None
	if payload.car_id is not None:
		car = await get_car_for_user(db, payload.car_id, user_id)
		if car is None:
			raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Car not found")
		car_context = format_car_context(car)
		car_id = str(payload.car_id)

	user = await get_user(db, UUID(user_id))
	if user is None:
		raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
	# server-assembled ONLY. user_context is injected into the system prompt —
	# accepting it from the client would be a prompt-injection vector.
	user_context = build_user_context(user)

	try:
		creation = await create_diagnosis(
			db,
			user_id,
			car_context,
			user_context,
			car_id=car_id,
		)
	except QuotaExceededError as exc:
		raise HTTPException(
			status_code=status.HTTP_429_TOO_MANY_REQUESTS,
			detail="Monthly diagnosis quota exceeded",
		) from exc

	return CreateDiagnosisResponse(id=creation.diagnosis.id, resumed=creation.resumed)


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

	# Prompt context is snapshotted onto the diagnosis at creation (server-owned);
	# the client never supplies it per turn.
	car_context = diagnosis.car_context
	user_context = diagnosis.user_context

	async def event_stream() -> AsyncIterator[dict[str, str]]:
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
					car_context=car_context,
					user_context=user_context,
					questions_remaining=remaining,
				)
				# PERSIST FIRST, then emit exactly one typed frame for the turn.
				await append_assistant_outcome(
					stream_db,
					user_id,
					diagnosis_id,
					result.outcome,
					raw_text=result.raw_text,
					judge_outcome=result.judge_outcome,
					judge_issues=result.judge_issues,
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

	car = await get_car_for_user(db, diagnosis.car_id, user_id) if diagnosis.car_id else None

	return DiagnosisStateOut(
		id=diagnosis.id,
		status=diagnosis.status.value,
		car_id=diagnosis.car_id,
		car_make=car.make if car else None,
		car_model=car.model if car else None,
		car_year=car.year if car else None,
		messages=[MessageOut.model_validate(row) for row in messages],
		result=DiagnosisResultOut.model_validate(result_record) if result_record else None,
	)


@router.post("/{diagnosis_id}/abandon", response_model=AbandonDiagnosisResponse)
async def abandon_diagnosis_endpoint(
	diagnosis_id: UUID,
	user_id: str = Depends(get_current_user),
	db: AsyncSession = Depends(get_db),
	diagnosis: Diagnosis = Depends(get_diagnosis_or_404),
) -> AbandonDiagnosisResponse:
	# Ownership is enforced by get_diagnosis_or_404 (404 for missing/not-owned).
	if diagnosis.status in {DiagnosisStatus.complete, DiagnosisStatus.closed}:
		raise HTTPException(
			status_code=status.HTTP_409_CONFLICT,
			detail="Diagnosis is already complete or closed",
		)

	abandoned = await abandon_diagnosis(db, user_id, diagnosis_id)
	return AbandonDiagnosisResponse(id=abandoned.id, status=abandoned.status.value)


@account_router.get("/usage", response_model=UsageOut)
async def get_usage_endpoint(
	user_id: str = Depends(get_current_user),
	db: AsyncSession = Depends(get_db),
) -> UsageOut:
	return await get_usage(db, user_id)


@account_router.get("/diagnoses/home", response_model=DiagnosisHomeOut)
async def diagnoses_home_endpoint(
	user_id: str = Depends(get_current_user),
	db: AsyncSession = Depends(get_db),
) -> DiagnosisHomeOut:
	return await get_home(db, user_id)


@account_router.get("/diagnoses", response_model=list[DiagnosisListItemOut])
async def list_diagnoses_endpoint(
	user_id: str = Depends(get_current_user),
	db: AsyncSession = Depends(get_db),
) -> list[DiagnosisListItemOut]:
	return await list_diagnoses(db, user_id)
