from __future__ import annotations

from datetime import date, datetime
from enum import StrEnum
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.services.maintenance.projection import RollPolicy


class ScheduleStatus(StrEnum):
    pending = "pending"
    completed = "completed"
    dismissed = "dismissed"


class MaintenancePresetOut(BaseModel):
    type: str
    label: str
    interval_months: int | None
    interval_miles: int | None
    roll_policy: RollPolicy
    early_renewal_grace_days: int | None
    renewal_strategy: str | None


class MaintenanceScheduleCreate(BaseModel):
    type: str = Field(min_length=1)
    interval_months: int | None = Field(default=None, ge=1)
    interval_miles: int | None = Field(default=None, ge=1)
    last_completed_at: date | None = None
    last_completed_mileage: int | None = Field(default=None, ge=0)
    known_next_due_date: date | None = None
    note: str | None = None

    @model_validator(mode="after")
    def validate_due_date_source(self) -> "MaintenanceScheduleCreate":
        has_last_completed = self.last_completed_at is not None
        has_known_due = self.known_next_due_date is not None
        if has_last_completed == has_known_due:
            raise ValueError(
                "provide exactly one of last_completed_at or known_next_due_date"
            )
        return self


class MaintenanceScheduleUpdate(BaseModel):
    interval_months: int | None = Field(default=None, ge=1)
    interval_miles: int | None = Field(default=None, ge=1)
    next_due_date: date | None = None
    status: ScheduleStatus | None = None
    note: str | None = None

    @model_validator(mode="after")
    def validate_patch(self) -> "MaintenanceScheduleUpdate":
        if not self.model_fields_set:
            raise ValueError("at least one field must be provided")
        return self


class MaintenanceScheduleRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    car_id: UUID
    type: str
    interval_months: int | None
    interval_miles: int | None
    next_due_date: date
    next_due_mileage: int | None
    note: str | None
    roll_policy: RollPolicy
    early_renewal_grace_days: int | None
    renewal_strategy: str | None
    last_notified_at: date | None
    due_date_overridden: bool
    status: ScheduleStatus
    created_at: datetime
    updated_at: datetime
    is_overdue: bool
    days_until_due: int
    is_mileage_derived: bool


class MaintenanceEventRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    schedule_id: UUID
    completed_at: date
    mileage_at_completion: int | None
    note: str | None
    cost_pence: int | None
    currency: str | None
    created_at: datetime