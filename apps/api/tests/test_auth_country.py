from __future__ import annotations

from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text

from app.core.security import create_access_token
from app.db.session import AsyncSessionLocal
from app.main import app
from app.models import User
from app.services.user_context import build_user_context


@pytest.mark.asyncio
async def test_signup_requires_country() -> None:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(
            "/auth/signup",
            json={
                "email": f"signup-missing-{uuid4()}@example.com",
                "password": "password123",
            },
        )

    assert response.status_code == 422


@pytest.mark.asyncio
async def test_signup_rejects_invalid_country_code() -> None:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(
            "/auth/signup",
            json={
                "email": f"signup-invalid-{uuid4()}@example.com",
                "password": "password123",
                "country": "FR",
            },
        )

    assert response.status_code == 422


@pytest.mark.asyncio
async def test_signup_persists_country_and_me_returns_it() -> None:
    email = f"signup-country-{uuid4()}@example.com"
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(
            "/auth/signup",
            json={
                "email": email,
                "password": "password123",
                "country": "IE",
            },
        )

        assert response.status_code == 201
        token = response.json()["access_token"]

        me = await client.get(
            "/auth/me",
            headers={"Authorization": f"Bearer {token}"},
        )

    assert me.status_code == 200
    assert me.json()["country"] == "IE"

    async with AsyncSessionLocal() as session:
        await session.execute(text("delete from users where email = :email"), {"email": email})
        await session.commit()


@pytest.mark.asyncio
async def test_patch_me_updates_country() -> None:
    email = f"patch-country-{uuid4()}@example.com"

    async with AsyncSessionLocal() as session:
        user = User(email=email, country="GB", password_hash="hash")
        session.add(user)
        await session.commit()
        await session.refresh(user)
        token = create_access_token(str(user.id))

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
        headers={"Authorization": f"Bearer {token}"},
    ) as client:
        response = await client.patch("/auth/me", json={"country": "IE"})

    assert response.status_code == 200
    assert response.json()["country"] == "IE"

    async with AsyncSessionLocal() as session:
        await session.execute(text("delete from users where email = :email"), {"email": email})
        await session.commit()


def test_build_user_context_renders_gb_and_ie() -> None:
    user_gb = User(email="gb@example.com", country="GB", password_hash="hash")
    user_ie = User(email="ie@example.com", country="IE", password_hash="hash")

    assert build_user_context(user_gb) == "Country: United Kingdom"
    assert build_user_context(user_ie) == "Country: Ireland"