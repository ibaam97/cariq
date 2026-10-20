"""User-scoped persistence for place IDs only; hydrate details from the provider live."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Diagnosis, SavedGarage


class GarageDiagnosisNotFoundError(LookupError):
    """The requested diagnosis does not belong to the user."""


async def save_garage(
    db: AsyncSession,
    *,
    user_id: str,
    place_id: str,
    provider: str,
    diagnosis_id: str | None = None,
) -> SavedGarage:
    user_uuid = UUID(user_id)
    diagnosis_uuid = UUID(diagnosis_id) if diagnosis_id is not None else None
    if diagnosis_uuid is not None:
        owned_diagnosis = (
            await db.execute(
                select(Diagnosis.id).where(
                    Diagnosis.id == diagnosis_uuid,
                    Diagnosis.user_id == user_uuid,
                )
            )
        ).scalar_one_or_none()
        if owned_diagnosis is None:
            raise GarageDiagnosisNotFoundError("Diagnosis not found")

    saved = SavedGarage(
        user_id=user_uuid,
        place_id=place_id,
        provider=provider,
        diagnosis_id=diagnosis_uuid,
    )
    db.add(saved)
    await db.commit()
    await db.refresh(saved)
    return saved


async def get_saved_garage(
    db: AsyncSession,
    *,
    user_id: str,
    place_id: str,
) -> SavedGarage | None:
    return (
        await db.execute(
            select(SavedGarage).where(
                SavedGarage.user_id == UUID(user_id),
                SavedGarage.place_id == place_id,
            )
        )
    ).scalar_one_or_none()


async def list_saved_garages(db: AsyncSession, *, user_id: str) -> list[SavedGarage]:
    return list(
        (
            await db.execute(
                select(SavedGarage)
                .where(SavedGarage.user_id == UUID(user_id))
                .order_by(SavedGarage.created_at.desc())
            )
        ).scalars()
    )
