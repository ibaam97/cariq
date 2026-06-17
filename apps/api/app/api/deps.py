# FastAPI dependency providers. Verifies Supabase JWTs and enforces ownership.

from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import settings

_bearer = HTTPBearer()


def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials, Depends(_bearer)],
) -> str:
    """Verify the Supabase JWT and return the authenticated user_id (UUID string)."""
    token = credentials.credentials
    try:
        payload = jwt.decode(
            token,
            settings.supabase_jwt_secret,
            algorithms=["HS256"],
            audience="authenticated",
        )
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
        ) from exc

    user_id: str | None = payload.get("sub")
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token missing subject",
        )
    return user_id


# TODO: add get_car_or_404(car_id, user_id, db) → Car ownership dep
# TODO: add get_diagnosis_or_404(diagnosis_id, user_id, db) → Diagnosis ownership dep
# TODO: add requireProTier(user_id, db) → enforces Pro subscription gating
