from __future__ import annotations

from datetime import date, datetime
from enum import StrEnum
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class ScheduleRollPolicy(StrEnum):
    from_completion = "from_completion"
    from_due_date = "from_due_date"
    custom = "custom"


class ScheduleStatus(StrEnum):
    pending = "pending"
    completed = "completed"
    dismissed = "dismissed"
    needs_date = "needs_date"


class MaintenanceSchedule(Base):
    __tablename__ = "maintenance_schedules"
    __table_args__ = (
        CheckConstraint(
            "interval_months is not null or interval_miles is not null",
            name="maintenance_schedules_interval_present_check",
        ),
        CheckConstraint(
            "roll_policy in ('from_completion', 'from_due_date', 'custom')",
            name="maintenance_schedules_roll_policy_check",
        ),
        CheckConstraint(
            "status in ('pending', 'completed', 'dismissed', 'needs_date')",
            name="maintenance_schedules_status_check",
        ),
        CheckConstraint(
            "next_due_date is not null or status = 'needs_date'",
            name="maintenance_schedules_due_date_present_check",
        ),
        Index("maintenance_schedules_car_id_idx", "car_id"),
        Index("maintenance_schedules_next_due_date_idx", "next_due_date"),
        Index(
            "maintenance_schedules_status_next_due_date_idx",
            "status",
            "next_due_date",
        ),
    )

    id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    car_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("cars.id", ondelete="CASCADE"),
        nullable=False,
    )
    type: Mapped[str] = mapped_column(String(40), nullable=False)
    interval_months: Mapped[int | None] = mapped_column(Integer, nullable=True)
    interval_miles: Mapped[int | None] = mapped_column(Integer, nullable=True)
    seeded_completed_at: Mapped[date | None] = mapped_column(Date, nullable=True)
    seeded_completed_mileage: Mapped[int | None] = mapped_column(Integer, nullable=True)
    next_due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    next_due_mileage: Mapped[int | None] = mapped_column(Integer, nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    roll_policy: Mapped[ScheduleRollPolicy] = mapped_column(String(20), nullable=False)
    early_renewal_grace_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    renewal_strategy: Mapped[str | None] = mapped_column(String(80), nullable=True)
    last_notified_at: Mapped[date | None] = mapped_column(Date, nullable=True)
    due_date_overridden: Mapped[bool] = mapped_column(
        nullable=False,
        server_default=text("false"),
    )
    status: Mapped[ScheduleStatus] = mapped_column(
        String(20),
        nullable=False,
        server_default=text("'pending'"),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )


class MaintenanceEvent(Base):
    __tablename__ = "maintenance_events"
    __table_args__ = (Index("maintenance_events_schedule_id_idx", "schedule_id"),)

    id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    schedule_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("maintenance_schedules.id", ondelete="CASCADE"),
        nullable=False,
    )
    completed_at: Mapped[date] = mapped_column(Date, nullable=False)
    mileage_at_completion: Mapped[int | None] = mapped_column(Integer, nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    cost_pence: Mapped[int | None] = mapped_column(Integer, nullable=True)
    currency: Mapped[str | None] = mapped_column(String(3), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )