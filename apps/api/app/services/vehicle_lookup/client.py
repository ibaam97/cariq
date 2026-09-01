from __future__ import annotations

import json
import logging
from pathlib import Path
from urllib.parse import quote

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)
FIXTURE_PATH = (
    Path(__file__).parents[3] / "tests" / "fixtures" / "motorcheck_identity_sample.json"
)


class MotorCheckClientError(RuntimeError):
    def __init__(self, message: str, *, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


async def fetch_identity(reg: str) -> dict[str, object]:
    if settings.motorcheck_use_fixture:
        logger.info("MotorCheck fixture mode is active; no lookup will be spent")
        return json.loads(FIXTURE_PATH.read_text())

    url = (
        f"{settings.motorcheck_base_url.rstrip('/')}/vehicle/identity/nvdf/reg/"
        f"{quote(reg, safe='')}"
    )
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(
                url,
                params={"format": "json"},
                auth=(settings.motorcheck_username, settings.motorcheck_api_key),
            )
    except httpx.HTTPError as exc:
        # A retry could consume an irreplaceable lookup, so this deliberately fails once.
        raise MotorCheckClientError("MotorCheck request failed") from exc

    if response.is_error:
        raise MotorCheckClientError(
            f"MotorCheck returned HTTP {response.status_code}",
            status_code=response.status_code,
        )
    try:
        payload = response.json()
    except json.JSONDecodeError as exc:
        raise MotorCheckClientError(
            "MotorCheck returned invalid JSON", status_code=response.status_code
        ) from exc
    if not isinstance(payload, dict):
        raise MotorCheckClientError(
            "MotorCheck returned an invalid payload", status_code=response.status_code
        )
    return payload