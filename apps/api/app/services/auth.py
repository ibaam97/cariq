"""Auth service: user creation and credential verification."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import hash_password, verify_password
from app.models import User


class EmailAlreadyRegistered(Exception):
    pass


class InvalidCredentials(Exception):
    pass


async def create_user(session: AsyncSession, email: str, password: str, country: str) -> User:
    user = User(email=email.lower(), country=country, password_hash=hash_password(password))
    session.add(user)
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise EmailAlreadyRegistered() from exc
    await session.refresh(user)
    return user


async def authenticate(session: AsyncSession, email: str, password: str) -> User:
    stmt = select(User).where(User.email == email.lower())
    result = await session.execute(stmt)
    user = result.scalar_one_or_none()
    if user is None or not verify_password(password, user.password_hash):
        raise InvalidCredentials()
    return user


async def get_user(session: AsyncSession, user_id: UUID) -> User | None:
    return await session.get(User, user_id)


async def update_user_country(session: AsyncSession, user_id: UUID, country: str) -> User | None:
    user = await session.get(User, user_id)
    if user is None:
        return None
    user.country = country
    await session.commit()
    await session.refresh(user)
    return user
