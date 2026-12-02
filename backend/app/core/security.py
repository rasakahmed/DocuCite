"""Password hashing (Argon2id) and JWT token creation/verification utilities."""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import jwt
from pwdlib import PasswordHash

from app.core.config import Settings
from app.core.exceptions import UnauthorizedError

password_hasher = PasswordHash.recommended()

AUTH_COOKIE_NAME = "docucite_access_token"


@dataclass(frozen=True)
class DecodedToken:
    """Validated JWT claims for an authenticated user."""

    user_id: uuid.UUID
    token_version: int
    expires_at: datetime


def hash_password(plain_password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    return password_hasher.hash(plain_password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a plaintext password against an Argon2id hash in constant time."""
    return password_hasher.verify(plain_password, hashed_password)


def create_access_token(
    *,
    user_id: uuid.UUID,
    token_version: int,
    settings: Settings,
    expires_delta: timedelta | None = None,
) -> tuple[str, int]:
    """Create a signed JWT containing user subject and revocation token_version."""
    now = datetime.now(UTC)
    ttl = expires_delta or timedelta(minutes=settings.access_token_expire_minutes)
    expire = now + ttl
    payload = {
        "sub": str(user_id),
        "tv": token_version,
        "iat": int(now.timestamp()),
        "exp": int(expire.timestamp()),
    }
    encoded = jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)
    return encoded, int(ttl.total_seconds())


def decode_access_token(token: str, settings: Settings) -> DecodedToken:
    """Decode and validate a JWT signature, expiration, and required claims."""
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
            options={"require": ["sub", "tv", "exp"]},
        )
        user_id = uuid.UUID(str(payload["sub"]))
        token_version = int(payload["tv"])
        expires_at = datetime.fromtimestamp(int(payload["exp"]), tz=UTC)
    except (jwt.PyJWTError, ValueError, KeyError, TypeError) as exc:
        raise UnauthorizedError("Invalid or expired authentication token.") from exc

    return DecodedToken(
        user_id=user_id,
        token_version=token_version,
        expires_at=expires_at,
    )
