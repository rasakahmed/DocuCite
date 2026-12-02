"""Common API schemas including the standard error envelope."""

from typing import Any

from pydantic import BaseModel


class ErrorDetail(BaseModel):
    """Structured error body returned on all 4xx/5xx responses."""

    code: str
    message: str
    details: Any = None


class ErrorResponse(BaseModel):
    """Top-level error envelope."""

    error: ErrorDetail
