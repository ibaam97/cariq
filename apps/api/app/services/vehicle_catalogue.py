"""Vehicle catalogue service layer. Reference data, not user-scoped."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import VehicleCatalogueEntry


async def list_makes(session: AsyncSession) -> list[str]:
    stmt = (
        select(VehicleCatalogueEntry.make)
        .distinct()
        .order_by(VehicleCatalogueEntry.make.asc())
    )
    result = await session.execute(stmt)
    return list(result.scalars().all())


async def list_models_for_make(session: AsyncSession, make: str) -> list[str]:
    stmt = (
        select(VehicleCatalogueEntry.model)
        .where(VehicleCatalogueEntry.make == make)
        .order_by(VehicleCatalogueEntry.model.asc())
    )
    result = await session.execute(stmt)
    return list(result.scalars().all())


async def get_model_details(
    session: AsyncSession, make: str, model: str
) -> VehicleCatalogueEntry | None:
    stmt = select(VehicleCatalogueEntry).where(
        VehicleCatalogueEntry.make == make,
        VehicleCatalogueEntry.model == model,
    )
    result = await session.execute(stmt)
    return result.scalar_one_or_none()
