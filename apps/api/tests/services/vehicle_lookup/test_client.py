from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest

from app.core.config import settings
from app.services.vehicle_lookup.client import (
    MotorCheckClientError,
    MotorCheckNotFoundError,
    fetch_identity,
)

NOT_FOUND_FIXTURE_PATH = Path(__file__).parents[2] / "fixtures" / "motorcheck_not_found_404.json"


@pytest.mark.asyncio
async def test_client_builds_correct_url_and_format_query_param(monkeypatch) -> None:
    monkeypatch.setattr(settings, "motorcheck_use_fixture", False)
    monkeypatch.setattr(settings, "motorcheck_base_url", "https://api.motorcheck.ie")
    monkeypatch.setattr(settings, "motorcheck_username", "testuser")
    monkeypatch.setattr(settings, "motorcheck_api_key", "testkey")

    recorded_request: httpx.Request | None = None

    def handle_request(request: httpx.Request) -> httpx.Response:
        nonlocal recorded_request
        recorded_request = request
        return httpx.Response(200, json={"vehicle": {"reg": "07D68055"}})

    transport = httpx.MockTransport(handle_request)
    async with httpx.AsyncClient(transport=transport) as http_client:
        result = await fetch_identity("07D68055", client=http_client)

    assert result == {"vehicle": {"reg": "07D68055"}}
    assert recorded_request is not None
    assert recorded_request.url.path == "/vehicle/reg/07D68055/identity/vin"
    assert recorded_request.url.query.decode("utf-8") == "format=json"


@pytest.mark.asyncio
async def test_client_raises_not_found_error_on_404_no_vehicle_data(monkeypatch) -> None:
    monkeypatch.setattr(settings, "motorcheck_use_fixture", False)
    not_found_body = json.loads(NOT_FOUND_FIXTURE_PATH.read_text())

    def handle_request(request: httpx.Request) -> httpx.Response:
        return httpx.Response(404, json=not_found_body)

    transport = httpx.MockTransport(handle_request)
    async with httpx.AsyncClient(transport=transport) as http_client:
        with pytest.raises(MotorCheckNotFoundError) as exc_info:
            await fetch_identity("NOTAREG", client=http_client)

    assert exc_info.value.status_code == 404


@pytest.mark.asyncio
async def test_client_raises_client_error_on_500(monkeypatch) -> None:
    monkeypatch.setattr(settings, "motorcheck_use_fixture", False)

    def handle_request(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, text="Internal Server Error")

    transport = httpx.MockTransport(handle_request)
    async with httpx.AsyncClient(transport=transport) as http_client:
        with pytest.raises(MotorCheckClientError) as exc_info:
            await fetch_identity("07D68055", client=http_client)

    assert exc_info.value.status_code == 500


@pytest.mark.asyncio
async def test_client_raises_client_error_on_404_with_garbage_body(monkeypatch) -> None:
    monkeypatch.setattr(settings, "motorcheck_use_fixture", False)

    def handle_request(request: httpx.Request) -> httpx.Response:
        return httpx.Response(404, text="Not Found HTML page")

    transport = httpx.MockTransport(handle_request)
    async with httpx.AsyncClient(transport=transport) as http_client:
        with pytest.raises(MotorCheckClientError) as exc_info:
            await fetch_identity("07D68055", client=http_client)

    assert not isinstance(exc_info.value, MotorCheckNotFoundError)
    assert exc_info.value.status_code == 404
