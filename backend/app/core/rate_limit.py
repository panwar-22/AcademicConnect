import threading
import time
from collections import defaultdict, deque
from typing import Protocol

from fastapi import HTTPException, Request, status

from app.core.client_ip import extract_trusted_client_ip
from app.core.config import get_settings


class RateLimiterBackend(Protocol):
    """Pluggable rate limiter interface (in-memory for single-instance; swap to Redis later)."""

    def check(self, key: str, max_requests: int, window_seconds: int) -> None: ...

    def reset(self) -> None: ...


class InMemoryRateLimiter:
    """Sliding-window rate limiter for single-instance deployments."""

    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key: str, max_requests: int, window_seconds: int) -> None:
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            bucket = self._hits[key]
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= max_requests:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Too many requests. Please try again later.",
                )
            bucket.append(now)

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


rate_limiter: RateLimiterBackend = InMemoryRateLimiter()


def rate_limit(scope: str, max_requests: int, window_seconds: int):
    def dependency(request: Request) -> None:
        settings = get_settings()
        if not settings.rate_limit_enabled:
            return
        client_ip = extract_trusted_client_ip(request, settings)
        key = f"{scope}:{client_ip}"
        rate_limiter.check(key, max_requests=max_requests, window_seconds=window_seconds)

    return dependency
