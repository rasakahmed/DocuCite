"""Dependency-free sliding-window rate limiter for auth, upload, and chat routes."""

import math
import threading
import time
from collections import deque
from typing import Annotated

from fastapi import Depends, Request

from app.core.config import Settings, get_settings
from app.core.exceptions import RateLimitExceededError


class SlidingWindowRateLimiter:
    """Thread-safe in-memory sliding-window rate limiter keyed by scope and client identifier."""

    def __init__(self, *, max_tracked_keys: int = 10_000) -> None:
        self._buckets: dict[str, deque[float]] = {}
        self._lock = threading.Lock()
        self._max_tracked_keys = max_tracked_keys

    def check_or_raise(
        self,
        *,
        scope: str,
        client_key: str,
        limit: int,
        window_seconds: float = 60.0,
    ) -> None:
        """Record a request in the sliding window or raise HTTP 429 with Retry-After."""
        now = time.monotonic()
        cutoff = now - window_seconds
        bucket_key = f"{scope}:{client_key}"

        with self._lock:
            if len(self._buckets) >= self._max_tracked_keys and bucket_key not in self._buckets:
                self._evict_expired_unlocked(cutoff)

            timestamps = self._buckets.get(bucket_key)
            if timestamps is None:
                timestamps = deque()
                self._buckets[bucket_key] = timestamps

            while timestamps and timestamps[0] <= cutoff:
                timestamps.popleft()

            if len(timestamps) >= limit:
                oldest = timestamps[0]
                retry_after = max(1, math.ceil((oldest + window_seconds) - now))
                raise RateLimitExceededError(
                    f"Rate limit exceeded for {scope} ({limit} requests per "
                    f"{int(window_seconds)}s). Please retry in {retry_after}s.",
                    retry_after_seconds=retry_after,
                )

            timestamps.append(now)

    def _evict_expired_unlocked(self, cutoff: float) -> None:
        stale_keys = [
            key for key, q in self._buckets.items() if not q or q[-1] <= cutoff
        ]
        for key in stale_keys:
            self._buckets.pop(key, None)


def _extract_client_identifier(request: Request) -> str:
    """Resolve client IP from X-Forwarded-For first hop or direct socket peer."""
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        first_hop = forwarded.split(",")[0].strip()
        if first_hop:
            return first_hop
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


def _get_limiter_from_request(request: Request) -> SlidingWindowRateLimiter:
    limiter = getattr(request.app.state, "rate_limiter", None)
    if isinstance(limiter, SlidingWindowRateLimiter):
        return limiter
    fallback = SlidingWindowRateLimiter()
    request.app.state.rate_limiter = fallback
    return fallback


async def enforce_auth_rate_limit(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
) -> None:
    """Enforce per-IP rate limit on authentication endpoints (/register, /login)."""
    if not settings.rate_limit_enabled:
        return
    limiter = _get_limiter_from_request(request)
    limiter.check_or_raise(
        scope="auth",
        client_key=_extract_client_identifier(request),
        limit=settings.rate_limit_auth_per_minute,
        window_seconds=60.0,
    )


async def enforce_upload_rate_limit(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
) -> None:
    """Enforce per-IP rate limit on document upload and reprocess endpoints."""
    if not settings.rate_limit_enabled:
        return
    limiter = _get_limiter_from_request(request)
    limiter.check_or_raise(
        scope="upload",
        client_key=_extract_client_identifier(request),
        limit=settings.rate_limit_upload_per_minute,
        window_seconds=60.0,
    )


async def enforce_chat_rate_limit(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
) -> None:
    """Enforce per-IP rate limit on RAG chat and retrieval search endpoints."""
    if not settings.rate_limit_enabled:
        return
    limiter = _get_limiter_from_request(request)
    limiter.check_or_raise(
        scope="chat",
        client_key=_extract_client_identifier(request),
        limit=settings.rate_limit_chat_per_minute,
        window_seconds=60.0,
    )
