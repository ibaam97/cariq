"""Server-owned radius policy and one-time rural-area widening."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.schemas.garages import GarageResult, GarageSearchUnavailable
from app.services.garages.provider import GarageProvider
from app.services.garages.store import find_garages

DEFAULT_RADIUS_M = 15_000
WIDEN_RADIUS_M = 40_000


async def search_nearby_garages(
    db: AsyncSession,
    *,
    lat: float,
    lng: float,
    provider: GarageProvider,
) -> tuple[list[GarageResult] | GarageSearchUnavailable, int]:
    results = await find_garages(db, lat, lng, DEFAULT_RADIUS_M, provider=provider)
    if isinstance(results, GarageSearchUnavailable) or results:
        return results, DEFAULT_RADIUS_M

    # Rural Ireland can legitimately have no garage within 15km; one widening to
    # 40km is a product decision, not an error path. Never widen further.
    widened = await find_garages(db, lat, lng, WIDEN_RADIUS_M, provider=provider)
    return widened, WIDEN_RADIUS_M
