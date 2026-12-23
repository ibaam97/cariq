from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    PrimaryKeyConstraint,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base
from app.models.types import StrEnumText


class DiagnosisStatus(StrEnum):
    active = "active"
    complete = "complete"
    closed = "closed"


class MessageRole(StrEnum):
    user = "user"
    assistant = "assistant"


class Diagnosis(Base):
    __tablename__ = "diagnoses"
    __table_args__ = (
        CheckConstraint(
            "status in ('active', 'complete', 'closed')",
            name="diagnoses_status_check",
        ),
        Index("diagnoses_user_id_idx", "user_id"),
        Index("diagnoses_car_id_idx", "car_id"),
    )
    id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
        comment="Primary key for a diagnosis conversation.",
    )
    user_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        comment="Owning user.",
    )
    car_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("cars.id", ondelete="SET NULL"),
        nullable=True,
        comment="Car this diagnosis is about; nulled if the car is later deleted.",
    )
    status: Mapped[DiagnosisStatus] = mapped_column(
        StrEnumText(DiagnosisStatus),
        nullable=False,
        server_default=text("'active'"),
        comment="Diagnosis status: active, complete, or closed.",
    )
    prompt_version: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        comment="Prompt version snapshot at diagnosis creation.",
    )
    prompt_hash: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        comment="Prompt hash snapshot at diagnosis creation.",
    )
    car_context: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        server_default=text("''"),
        comment="Car profile snapshot injected into the prompt on every turn.",
    )
    user_context: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        server_default=text("''"),
        comment="User-provided context snapshot injected into the prompt on every turn.",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        comment="Row creation timestamp.",
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        comment="Row update timestamp.",
    )


class Message(Base):
    __tablename__ = "messages"
    __table_args__ = (
        CheckConstraint(
            "role in ('user', 'assistant')",
            name="messages_role_check",
        ),
        Index("messages_diagnosis_id_idx", "diagnosis_id"),
    )

    id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
        comment="Primary key for a diagnosis message.",
    )
    diagnosis_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("diagnoses.id", ondelete="CASCADE"),
        nullable=False,
        comment="Owning diagnosis thread.",
    )
    role: Mapped[MessageRole] = mapped_column(
        Text,
        nullable=False,
        comment="Message role: user or assistant.",
    )
    content: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        comment="Raw text body for the message.",
    )
    intent: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
        comment="Assistant gathering intent: ask or redirect.",
    )
    phase: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
        comment="Assistant phase: gathering or complete.",
    )
    origin: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
        comment="Assistant origin provenance from TurnOutcome.",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        comment="Row creation timestamp.",
    )


class DiagnosisResultRecord(Base):
    __tablename__ = "diagnosis_results"
    __table_args__ = (
        CheckConstraint(
            "judge_outcome IN ('pass', 'escalated', 'blocked', 'judge_unavailable', "
            "'failed_closed')",
            name="diagnosis_results_judge_outcome_check",
        ),
    )

    id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
        comment="Primary key for persisted diagnosis result.",
    )
    diagnosis_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("diagnoses.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        comment="Owning diagnosis conversation (1:1).",
    )
    origin: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        comment="Result origin: model, budget_forced, or safety_escalated.",
    )
    likely_cause: Mapped[str] = mapped_column(Text, nullable=False)
    confidence_pct: Mapped[int] = mapped_column(Integer, nullable=False)
    explanation_md: Mapped[str] = mapped_column(Text, nullable=False)
    safety_critical: Mapped[bool] = mapped_column(nullable=False)
    difficulty: Mapped[str] = mapped_column(Text, nullable=False)
    currency: Mapped[str] = mapped_column(Text, nullable=False)
    recommended_next_step: Mapped[str] = mapped_column(Text, nullable=False)
    also_possible: Mapped[list[dict[str, str]]] = mapped_column(JSONB, nullable=False)
    parts: Mapped[list[dict[str, object | None]]] = mapped_column(JSONB, nullable=False)
    diy_cost_low_pence: Mapped[int | None] = mapped_column(Integer, nullable=True)
    diy_cost_high_pence: Mapped[int | None] = mapped_column(Integer, nullable=True)
    garage_cost_low_pence: Mapped[int] = mapped_column(Integer, nullable=False)
    garage_cost_high_pence: Mapped[int] = mapped_column(Integer, nullable=False)
    judge_outcome: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
        comment="Safety judge outcome: pass, escalated, blocked, judge_unavailable, "
        "failed_closed. NULL for results stored before the judge existed.",
    )
    judge_issues: Mapped[list[str] | None] = mapped_column(
        JSONB,
        nullable=True,
        comment="Issues the safety judge reported (JudgeIssue values).",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )


class UsageCounter(Base):
    __tablename__ = "usage_counters"
    __table_args__ = (
        PrimaryKeyConstraint("user_id", "month", name="usage_counters_pkey"),
    )

    user_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    month: Mapped[str] = mapped_column(Text, nullable=False)
    count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        server_default=text("0"),
    )
