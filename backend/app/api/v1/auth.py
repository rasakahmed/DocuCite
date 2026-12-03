"""Authentication HTTP endpoints: register, login, logout, and current user."""

from typing import Annotated

from fastapi import APIRouter, Depends, Response, status

from app.api.deps import CurrentUser, get_auth_service
from app.core.config import Settings, get_settings
from app.core.rate_limit import enforce_auth_rate_limit
from app.core.security import AUTH_COOKIE_NAME
from app.schemas.auth import (
    AuthTokenResponse,
    LoginRequest,
    LogoutResponse,
    RegisterRequest,
    UserResponse,
)
from app.services.auth_service import AuthService

router = APIRouter(prefix="/auth", tags=["auth"])


def _set_auth_cookie(response: Response, token: str, max_age: int, settings: Settings) -> None:
    response.set_cookie(
        key=AUTH_COOKIE_NAME,
        value=token,
        max_age=max_age,
        httponly=True,
        samesite="lax",
        secure=settings.app_env == "production",
        path="/",
    )


@router.post(
    "/register",
    response_model=AuthTokenResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(enforce_auth_rate_limit)],
    summary="Register a new user account",
)
async def register_user(
    payload: RegisterRequest,
    response: Response,
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AuthTokenResponse:
    result = await auth_service.register(payload)
    _set_auth_cookie(response, result.access_token, result.expires_in, settings)
    return result


@router.post(
    "/login",
    response_model=AuthTokenResponse,
    dependencies=[Depends(enforce_auth_rate_limit)],
    summary="Authenticate and issue an access token",
)
async def login_user(
    payload: LoginRequest,
    response: Response,
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AuthTokenResponse:
    result = await auth_service.login(payload)
    _set_auth_cookie(response, result.access_token, result.expires_in, settings)
    return result


@router.post(
    "/logout",
    response_model=LogoutResponse,
    summary="Log out and revoke active tokens for current user",
)
async def logout_user(
    response: Response,
    current_user: CurrentUser,
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
) -> LogoutResponse:
    await auth_service.logout(current_user)
    response.delete_cookie(key=AUTH_COOKIE_NAME, path="/")
    return LogoutResponse(message="Logged out successfully.")


@router.get(
    "/me",
    response_model=UserResponse,
    summary="Get profile of currently authenticated user",
)
async def get_me(current_user: CurrentUser) -> UserResponse:
    return UserResponse.model_validate(current_user)
