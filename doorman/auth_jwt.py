"""JWT creation and verification for Doorman."""

import time
from uuid import UUID

import jwt

from config import settings


def create_token(user_id: UUID, email: str) -> str:
    now = int(time.time())
    exp = now + int(settings.doorman_jwt_expiry_hours * 3600)
    payload = {"sub": str(user_id), "email": email, "iat": now, "exp": exp}
    return jwt.encode(
        payload,
        settings.doorman_secret_key,
        algorithm=settings.doorman_jwt_algorithm,
    )


def decode_token(token: str) -> dict | None:
    try:
        return jwt.decode(
            token,
            settings.doorman_secret_key,
            algorithms=[settings.doorman_jwt_algorithm],
        )
    except jwt.InvalidTokenError:
        return None
