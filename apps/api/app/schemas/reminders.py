from __future__ import annotations

from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel


class ReminderFeedItem(BaseModel):
    id: UUID
    schedule_id: UUID
    car_id: UUID
    car_label: str
    type: str
    label: str
    due_date: date
    kind: str
    days_overdue: int
    read_at: datetime | None
    created_at: datetime


class ReminderFeedResponse(BaseModel):
    unread_count: int
    items: list[ReminderFeedItem]


class ReminderReadResponse(BaseModel):
    ok: bool


class ReminderReadAllResponse(BaseModel):
    ok: bool
    marked: int
