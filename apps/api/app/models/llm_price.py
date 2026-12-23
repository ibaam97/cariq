from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Integer, Text, UniqueConstraint, func, text
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class LLMPrice(Base):
    """LLM list prices in integer pence per million tokens; the only pricing source.

    Prices change by inserting a new row with a later effective_from, never by editing
    a row, so historical costs stay reproducible.
    """

    __tablename__ = "llm_prices"
    __table_args__ = (
        UniqueConstraint("model", "effective_from", name="llm_prices_model_effective_from_key"),
        CheckConstraint(
            "input_pence_per_mtok >= 0 and output_pence_per_mtok >= 0",
            name="llm_prices_non_negative_check",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    model: Mapped[str] = mapped_column(Text, nullable=False, comment="Provider model id.")
    input_pence_per_mtok: Mapped[int] = mapped_column(
        Integer, nullable=False, comment="Input price in pence per million tokens."
    )
    output_pence_per_mtok: Mapped[int] = mapped_column(
        Integer, nullable=False, comment="Output price in pence per million tokens."
    )
    effective_from: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        comment="UTC instant from which this price applies.",
    )
    source: Mapped[str] = mapped_column(
        Text, nullable=False, comment="Where the price came from and when it was verified."
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
