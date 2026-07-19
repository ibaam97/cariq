# FastAPI dependency providers. Verifies our JWTs and enforces ownership.

from typing import Annotated

from uuid import UUID

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import decode_token
from app.db.session import get_db
from app.models import Car, Diagnosis
from app.services.cars import get_car_for_user
from app.services.diagnosis.store import get_diagnosis_for_user

_bearer = HTTPBearer()


def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials, Depends(_bearer)],
) -> str:
    """Verify the access token and return the authenticated user_id (UUID string)."""
    try:
        return decode_token(credentials.credentials, expected_type="access")
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
        ) from exc


async def get_car_or_404(
    car_id: UUID,
    user_id: Annotated[str, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> Car:
    # Ownership rule: missing and not-owned both return 404 so we never leak existence.
    car = await get_car_for_user(db, car_id, user_id)
    if car is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Car not found")
    return car


async def get_diagnosis_or_404(
    diagnosis_id: UUID,
    user_id: Annotated[str, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> Diagnosis:
    diagnosis = await get_diagnosis_for_user(db, diagnosis_id, user_id)
    if diagnosis is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Diagnosis not found")
    return diagnosis


# TODO: add requireProTier(user_id, db) → enforces Pro subscription gating
