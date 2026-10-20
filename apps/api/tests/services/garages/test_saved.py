from __future__ import annotations

from uuid import uuid4

import pytest
from sqlalchemy import delete, text
from sqlalchemy.exc import IntegrityError

from app.db.session import AsyncSessionLocal
from app.models import Diagnosis, SavedGarage, User
from app.services.garages.saved import (
    GarageDiagnosisNotFoundError,
    get_saved_garage,
    list_saved_garages,
    save_garage,
)


async def _create_user(email: str) -> User:
    async with AsyncSessionLocal() as session:
        user = User(
            email=email,
            country="IE",
            password_hash="test-hash",
        )
        session.add(user)
        await session.commit()
        await session.refresh(user)
        return user


async def _delete_users(*emails: str) -> None:
    async with AsyncSessionLocal() as session:
        await session.execute(delete(User).where(User.email.in_(emails)))
        await session.commit()


async def test_saved_garage_is_inserted_and_fetched_for_owner() -> None:
    email = f"saved-garage-{uuid4()}@test.local"
    user = await _create_user(email)
    place_id = f"place-{uuid4()}"
    try:
        async with AsyncSessionLocal() as session:
            saved = await save_garage(
                session,
                user_id=str(user.id),
                place_id=place_id,
                provider="google_places",
            )
            assert saved.user_id == user.id
            assert saved.place_id == place_id
            assert saved.provider == "google_places"

        async with AsyncSessionLocal() as session:
            fetched = await get_saved_garage(session, user_id=str(user.id), place_id=place_id)
            assert fetched is not None
            assert fetched.id == saved.id
            listed = await list_saved_garages(session, user_id=str(user.id))
            assert [row.id for row in listed] == [saved.id]
    finally:
        await _delete_users(email)


async def test_duplicate_user_place_id_is_rejected() -> None:
    email = f"saved-garage-duplicate-{uuid4()}@test.local"
    user = await _create_user(email)
    place_id = f"place-{uuid4()}"
    try:
        async with AsyncSessionLocal() as session:
            await save_garage(
                session,
                user_id=str(user.id),
                place_id=place_id,
                provider="google_places",
            )

        async with AsyncSessionLocal() as session:
            with pytest.raises(IntegrityError):
                await save_garage(
                    session,
                    user_id=str(user.id),
                    place_id=place_id,
                    provider="google_places",
                )
    finally:
        await _delete_users(email)


async def test_saved_garage_is_not_visible_to_another_user() -> None:
    owner_email = f"saved-garage-owner-{uuid4()}@test.local"
    other_email = f"saved-garage-other-{uuid4()}@test.local"
    owner, other = await _create_user(owner_email), await _create_user(other_email)
    place_id = f"place-{uuid4()}"
    try:
        async with AsyncSessionLocal() as session:
            await save_garage(
                session,
                user_id=str(owner.id),
                place_id=place_id,
                provider="google_places",
            )
        async with AsyncSessionLocal() as session:
            assert await get_saved_garage(session, user_id=str(other.id), place_id=place_id) is None
            assert await list_saved_garages(session, user_id=str(other.id)) == []
    finally:
        await _delete_users(owner_email, other_email)


async def test_cannot_attach_another_users_diagnosis() -> None:
    owner_email = f"saved-garage-diagnosis-owner-{uuid4()}@test.local"
    other_email = f"saved-garage-diagnosis-other-{uuid4()}@test.local"
    owner, other = await _create_user(owner_email), await _create_user(other_email)
    try:
        async with AsyncSessionLocal() as session:
            diagnosis = Diagnosis(
                user_id=owner.id,
                prompt_version="v1",
                prompt_hash="test-hash",
            )
            session.add(diagnosis)
            await session.commit()
            await session.refresh(diagnosis)

        async with AsyncSessionLocal() as session:
            with pytest.raises(GarageDiagnosisNotFoundError):
                await save_garage(
                    session,
                    user_id=str(other.id),
                    place_id=f"place-{uuid4()}",
                    provider="google_places",
                    diagnosis_id=str(diagnosis.id),
                )
    finally:
        await _delete_users(owner_email, other_email)


def test_saved_garages_persists_only_place_id_provider_and_ownership_metadata() -> None:
    columns = set(SavedGarage.__table__.columns.keys())
    assert columns == {
        "id",
        "user_id",
        "place_id",
        "provider",
        "diagnosis_id",
        "created_at",
    }
    assert not columns.intersection(
        {"name", "address", "rating", "lat", "lng", "phone", "website", "open_now"}
    )


async def test_response_cache_table_is_absent() -> None:
    async with AsyncSessionLocal() as session:
        table_name = await session.execute(text("select to_regclass('public.garage_searches')"))
    assert table_name.scalar_one() is None
