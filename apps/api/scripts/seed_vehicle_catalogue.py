"""Seed the vehicle_catalogue table from seed_data/vehicle_catalogue.json.

Idempotent: rows are upserted via INSERT ... ON CONFLICT (make, model) DO NOTHING.
Running the script twice in a row will insert zero new rows on the second run.

Usage:
    uv run python scripts/seed_vehicle_catalogue.py
"""

from __future__ import annotations

import asyncio
import json
import logging
import sys
from pathlib import Path
from typing import TypedDict

_API_ROOT = Path(__file__).resolve().parent.parent
if str(_API_ROOT) not in sys.path:
    sys.path.insert(0, str(_API_ROOT))

from sqlalchemy import case, func, select  # noqa: E402
from sqlalchemy.dialects.postgresql import insert as pg_insert  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession  # noqa: E402

from app.db.session import AsyncSessionLocal, engine  # noqa: E402
from app.models import VehicleCatalogueEntry  # noqa: E402

logger = logging.getLogger("seed_vehicle_catalogue")

SEED_FILE = Path(__file__).resolve().parent.parent / "seed_data" / "vehicle_catalogue.json"


class SeedRow(TypedDict):
    make: str
    model: str
    body_type: str | None
    vehicle_category: str | None
    fuel_types: list[str]
    transmission_options: list[str]
    drivetrain_options: list[str]
    production_start_year: int | None
    production_end_year: int | None
    country_of_origin: str | None


def _load_seed_rows() -> list[SeedRow]:
    raw = json.loads(SEED_FILE.read_text(encoding="utf-8"))
    if not isinstance(raw, dict) or "brands" not in raw:
        raise ValueError(f"{SEED_FILE} must be an object with a 'brands' array")
    rows: list[SeedRow] = []
    for brand in raw["brands"]:
        make = brand["make"]
        country = brand.get("country_of_origin")
        if not isinstance(make, str):
            raise ValueError(f"invalid brand: {brand!r}")
        for model_entry in brand.get("models", []):
            model = model_entry["model"]
            if not isinstance(model, str):
                raise ValueError(f"invalid model under {make}: {model_entry!r}")
            rows.append(
                {
                    "make": make,
                    "model": model,
                    "body_type": model_entry.get("body_type"),
                    "vehicle_category": model_entry.get("vehicle_category"),
                    "fuel_types": list(model_entry.get("fuel_types") or []),
                    "transmission_options": list(model_entry.get("transmission_options") or []),
                    "drivetrain_options": list(model_entry.get("drivetrain_options") or []),
                    "production_start_year": model_entry.get("production_start_year"),
                    "production_end_year": model_entry.get("production_end_year"),
                    "country_of_origin": country,
                }
            )
    return rows


async def seed_catalogue(session: AsyncSession) -> tuple[int, int, int]:
    """Upsert all seed rows. Returns (inserted, backfilled, unchanged)."""
    rows = _load_seed_rows()
    before = await session.scalar(select(func.count()).select_from(VehicleCatalogueEntry))
    before_count = int(before or 0)

    insert_stmt = pg_insert(VehicleCatalogueEntry).values(rows)
    table = VehicleCatalogueEntry.__table__
    excluded = insert_stmt.excluded

    def _coalesce_scalar(col_name: str):
        col = table.c[col_name]
        return func.coalesce(col, excluded[col_name])

    def _coalesce_array(col_name: str):
        col = table.c[col_name]
        return case(
            (func.cardinality(col) > 0, col),
            else_=excluded[col_name],
        )

    stmt = insert_stmt.on_conflict_do_update(
        constraint="vehicle_catalogue_make_model_key",
        set_={
            "body_type": _coalesce_scalar("body_type"),
            "vehicle_category": _coalesce_scalar("vehicle_category"),
            "fuel_types": _coalesce_array("fuel_types"),
            "transmission_options": _coalesce_array("transmission_options"),
            "drivetrain_options": _coalesce_array("drivetrain_options"),
            "production_start_year": _coalesce_scalar("production_start_year"),
            "production_end_year": _coalesce_scalar("production_end_year"),
            "country_of_origin": _coalesce_scalar("country_of_origin"),
        },
        where=(
            (table.c.body_type.is_(None))
            | (table.c.vehicle_category.is_(None))
            | (func.cardinality(table.c.fuel_types) == 0)
            | (func.cardinality(table.c.transmission_options) == 0)
            | (func.cardinality(table.c.drivetrain_options) == 0)
            | (table.c.production_start_year.is_(None))
            | (table.c.production_end_year.is_(None))
            | (table.c.country_of_origin.is_(None))
        ),
    )
    result = await session.execute(stmt)
    await session.commit()

    after = await session.scalar(select(func.count()).select_from(VehicleCatalogueEntry))
    after_count = int(after or 0)
    inserted = after_count - before_count
    touched = result.rowcount or 0
    backfilled = max(touched - inserted, 0)
    unchanged = len(rows) - inserted - backfilled
    return inserted, backfilled, unchanged


async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    async with AsyncSessionLocal() as session:
        inserted, backfilled, unchanged = await seed_catalogue(session)
    await engine.dispose()
    logger.info(
        "vehicle_catalogue seed complete: inserted=%d backfilled=%d unchanged=%d",
        inserted,
        backfilled,
        unchanged,
    )


if __name__ == "__main__":
    asyncio.run(main())
