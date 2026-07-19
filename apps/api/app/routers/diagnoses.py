from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_diagnosis_or_404, get_current_user
from app.db.session import get_db
from app.models import Diagnosis, DiagnosisStatus
from app.services.diagnosis.enforcement import questions_remaining
from app.services.diagnosis.outcome import TurnOutcome
from app.services.diagnosis.pipeline import run_diagnosis_turn
from app.services.diagnosis.quota import QuotaExceededError
from app.services.diagnosis.store import (
	DiagnosisTerminalError,
	append_assistant_outcome,
	append_user_message,
	create_diagnosis,
	list_message_history,
)

router = APIRouter(prefix="/diagnosis", tags=["diagnosis"])


class CreateDiagnosisRequest(BaseModel):
	car_context: str = ""
	user_context: str = ""


class CreateDiagnosisResponse(BaseModel):
	id: UUID


class DiagnosisTurnRequest(BaseModel):
	message: str = Field(min_length=1)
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


@router.post("/{diagnosis_id}/turn", response_model=TurnOutcome)
async def run_turn_endpoint(
	diagnosis_id: UUID,
	payload: DiagnosisTurnRequest,
	user_id: str = Depends(get_current_user),
	db: AsyncSession = Depends(get_db),
	diagnosis: Diagnosis = Depends(get_diagnosis_or_404),
) -> TurnOutcome:
	if diagnosis.status in {DiagnosisStatus.complete, DiagnosisStatus.closed}:
		raise HTTPException(
			status_code=status.HTTP_409_CONFLICT,
			detail="Diagnosis is already complete or closed",
		)

	persisted_history = await list_message_history(db, user_id, diagnosis_id)
	remaining = questions_remaining(persisted_history)

	try:
		result = await run_diagnosis_turn(
			db=db,
			user_id=user_id,
			history=persisted_history,
			new_user_message=payload.message,
			car_context=payload.car_context,
			user_context=payload.user_context,
			questions_remaining=remaining,
		)
		await append_user_message(db, user_id, diagnosis_id, payload.message)
		await append_assistant_outcome(
			db,
			user_id,
			diagnosis_id,
			result.outcome,
			raw_text=result.raw_text,
		)
	except DiagnosisTerminalError as exc:
		raise HTTPException(
			status_code=status.HTTP_409_CONFLICT,
			detail="Diagnosis is already complete or closed",
		) from exc

	return result.outcome
