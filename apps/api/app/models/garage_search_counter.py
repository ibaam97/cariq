from __future__ import annotations

from uuid import UUID

from sqlalchemy import ForeignKey, Integer, PrimaryKeyConstraint, String, text
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class GarageSearchUserCounter(Base):
    __tablename__ = "garage_search_user_counters"
    __table_args__ = (
        PrimaryKeyConstraint("user_id", "hour_key", name="garage_search_user_counters_pkey"),
    )

    user_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    hour_key: Mapped[str] = mapped_column(String(13), nullable=False)
    count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        server_default=text("0"),
    )
