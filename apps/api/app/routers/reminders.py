from __future__ import annotations

from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.db.session import get_db
from app.schemas.reminders import (
	ReminderFeedResponse,
	ReminderReadAllResponse,
	ReminderReadResponse,
)
from app.services.maintenance.feed import (
	get_reminders_feed,
	mark_all_reminders_read,
	mark_reminder_read,
)

router = APIRouter(prefix="/reminders", tags=["reminders"])


@router.get("", response_model=ReminderFeedResponse)
async def list_reminders(
	user_id: str = Depends(get_current_user),
	db: AsyncSession = Depends(get_db),
) -> ReminderFeedResponse:
	return await get_reminders_feed(db, user_id, today=date.today())


@router.post("/{reminder_id}/read", response_model=ReminderReadResponse)
async def read_reminder(
	reminder_id: UUID,
	user_id: str = Depends(get_current_user),
	db: AsyncSession = Depends(get_db),
) -> ReminderReadResponse:
	found = await mark_reminder_read(db, user_id, reminder_id)
	if not found:
		raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Reminder not found")
	return ReminderReadResponse(ok=True)


@router.post("/read-all", response_model=ReminderReadAllResponse)
async def read_all_reminders(
	user_id: str = Depends(get_current_user),
	db: AsyncSession = Depends(get_db),
) -> ReminderReadAllResponse:
	marked = await mark_all_reminders_read(db, user_id)
	return ReminderReadAllResponse(ok=True, marked=marked)
