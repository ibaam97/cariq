from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, Index, String, UniqueConstraint, func, text
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class SavedGarage(Base):
    """User-owned saved place IDs; provider content must always be fetched live."""

    __tablename__ = "saved_garages"
    __table_args__ = (
        Index("saved_garages_user_id_idx", "user_id"),
        UniqueConstraint("user_id", "place_id", name="saved_garages_user_place_key"),
        {
            "comment": (
                "Only provider place IDs are stored. Google Maps Platform terms prohibit "
                "caching or storing other Places content."
            )
        },
    )

    id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    user_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    # The place ID is the ONLY Google content stored here. Google Maps Platform
    # terms exempt it from caching restrictions; names/details must be fetched live.
    place_id: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        comment="The only provider content persisted; fetch all display details live.",
    )
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    diagnosis_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("diagnoses.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
