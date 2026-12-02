"""Authentication and token validation domain service."""

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.exceptions import ConflictError, ForbiddenError, UnauthorizedError
from app.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)
from app.models.user import User
from app.repositories.user_repository import UserRepository
from app.schemas.auth import AuthTokenResponse, LoginRequest, RegisterRequest, UserResponse

# Pre-computed dummy Argon2id hash to equalize timing when a login email does not exist
_DUMMY_ARGON2_HASH = hash_password("timing-equalization-placeholder-password")


class AuthService:
    """Handles user registration, login, logout revocation, and JWT authentication."""

    def __init__(self, session: AsyncSession, settings: Settings) -> None:
        self._session = session
        self._settings = settings
        self._users = UserRepository(session)

    async def register(self, payload: RegisterRequest) -> AuthTokenResponse:
        existing = await self._users.get_by_email(str(payload.email))
        if existing is not None:
            raise ConflictError("An account with this email address already exists.")

        user = await self._users.create(
            email=str(payload.email),
            full_name=payload.full_name,
            password_hash=hash_password(payload.password),
        )
        await self._session.commit()

        token, expires_in = create_access_token(
            user_id=user.id,
            token_version=user.token_version,
            settings=self._settings,
        )
        return AuthTokenResponse(
            access_token=token,
            expires_in=expires_in,
            user=UserResponse.model_validate(user),
        )

    async def login(self, payload: LoginRequest) -> AuthTokenResponse:
        user = await self._users.get_by_email(str(payload.email))
        if user is None:
            verify_password(payload.password, _DUMMY_ARGON2_HASH)
            raise UnauthorizedError("Invalid email or password.")

        if not verify_password(payload.password, user.password_hash):
            raise UnauthorizedError("Invalid email or password.")

        if not user.is_active:
            raise ForbiddenError("User account is disabled.")

        token, expires_in = create_access_token(
            user_id=user.id,
            token_version=user.token_version,
            settings=self._settings,
        )
        return AuthTokenResponse(
            access_token=token,
            expires_in=expires_in,
            user=UserResponse.model_validate(user),
        )

    async def logout(self, user: User) -> None:
        await self._users.increment_token_version(user)
        await self._session.commit()

    async def authenticate_token(self, raw_token: str) -> User:
        decoded = decode_access_token(raw_token, self._settings)
        user = await self._users.get_by_id(decoded.user_id)
        if user is None:
            raise UnauthorizedError("Invalid authentication credentials.")
        if not user.is_active:
            raise ForbiddenError("User account is disabled.")
        if user.token_version != decoded.token_version:
            raise UnauthorizedError("Authentication session has been logged out.")
        return user
