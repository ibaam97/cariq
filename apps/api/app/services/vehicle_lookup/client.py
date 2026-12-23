from __future__ import annotations

import json
import logging
from pathlib import Path
from urllib.parse import quote

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)
FIXTURE_PATH = Path(__file__).parents[3] / "tests" / "fixtures" / "motorcheck_identity_vin_ie.json"


class MotorCheckClientError(RuntimeError):
    def __init__(self, message: str, *, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


class MotorCheckNotFoundError(MotorCheckClientError):
    pass


async def fetch_identity(
    reg: str,
    *,
    client: httpx.AsyncClient | None = None,
) -> dict[str, object]:
    if settings.motorcheck_use_fixture:
        logger.info("MotorCheck fixture mode is active; no lookup will be spent")
        fixture: dict[str, object] = json.loads(FIXTURE_PATH.read_text())
        return fixture

    # only /identity/vin is available on our account.
    url = (
        f"{settings.motorcheck_base_url.rstrip('/')}/vehicle/reg/{quote(reg, safe='')}/identity/vin"
    )

    async def _make_request(http_client: httpx.AsyncClient) -> httpx.Response:
        return await http_client.get(
            url,
            params={"format": "json"},
            auth=(settings.motorcheck_username, settings.motorcheck_api_key),
        )

    try:
        if client is not None:
            response = await _make_request(client)
        else:
            async with httpx.AsyncClient(timeout=10.0) as http_client:
                response = await _make_request(http_client)
    except httpx.HTTPError as exc:
        # A retry could consume an irreplaceable lookup, so this deliberately fails once.
        raise MotorCheckClientError("MotorCheck request failed") from exc

    if response.status_code == 404:
        try:
            payload = response.json()
            if isinstance(payload, dict):
                errors = payload.get("errors")
                if isinstance(errors, list) and any(
                    isinstance(e, dict) and e.get("name") == "NO_VEHICLE_DATA" for e in errors
                ):
                    raise MotorCheckNotFoundError(
                        "Vehicle not found in database",
                        status_code=404,
                    )
        except json.JSONDecodeError:
            pass
        raise MotorCheckClientError(
            "MotorCheck returned HTTP 404",
            status_code=404,
        )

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
