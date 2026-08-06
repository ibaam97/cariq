"""Shared pytest fixtures for the CarIQ API test suite."""

from __future__ import annotations

from collections.abc import AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text

from app.core.security import create_access_token, hash_password
from app.db.session import AsyncSessionLocal
from app.main import app
from app.models import User


@pytest.fixture
async def authenticated_client() -> AsyncIterator[AsyncClient]:
    """Yield an httpx AsyncClient with a valid access token for a test user."""
    test_email = "catalogue-test@cariq.test"

    async with AsyncSessionLocal() as session:
        await session.execute(text("delete from users where email = :email"), {"email": test_email})
        await session.commit()
        user = User(email=test_email, country="GB", password_hash=hash_password("test-password"))
        session.add(user)
        await session.commit()
        await session.refresh(user)
        user_id = str(user.id)

    token = create_access_token(user_id)

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
        headers={"Authorization": f"Bearer {token}"},
    ) as client:
        yield client

    async with AsyncSessionLocal() as session:
        await session.execute(text("delete from users where email = :email"), {"email": test_email})
        await session.commit()
