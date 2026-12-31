"""
Rate limiting middleware and dependency for JuniorTech API.

Implements a fixed-window counter per key (user_id or IP address).
Configuration is entirely via environment variables — no code changes needed
to adjust limits.

Environment variables
---------------------
RATE_LIMIT_AI_PER_MINUTE   : max requests to AI endpoints per minute  (default 5)
RATE_LIMIT_AI_PER_HOUR     : max requests to AI endpoints per hour     (default 20)
RATE_LIMIT_AI_PER_DAY      : max requests to AI endpoints per day      (default 50)
RATE_LIMIT_API_PER_MINUTE  : max requests to other guarded endpoints per minute (default 60)
RATE_LIMIT_API_PER_HOUR    : max requests to other guarded endpoints per hour   (default 500)
RATE_LIMIT_ENABLED         : set to "false" to disable entirely (default true)
"""

from __future__ import annotations

import logging
import os
import threading
import time
from dataclasses import dataclass, field
from typing import Optional

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

def _env_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except ValueError:
        return default


RATE_LIMIT_ENABLED = os.getenv("RATE_LIMIT_ENABLED", "true").lower() != "false"

@dataclass(frozen=True)
class WindowConfig:
    seconds: int
    max_requests: int


@dataclass(frozen=True)
class LimitConfig:
    windows: list[WindowConfig]


AI_LIMIT = LimitConfig(windows=[
    WindowConfig(seconds=60,    max_requests=_env_int("RATE_LIMIT_AI_PER_MINUTE", 5)),
    WindowConfig(seconds=3600,  max_requests=_env_int("RATE_LIMIT_AI_PER_HOUR",   20)),
    WindowConfig(seconds=86400, max_requests=_env_int("RATE_LIMIT_AI_PER_DAY",    50)),
])

API_LIMIT = LimitConfig(windows=[
    WindowConfig(seconds=60,    max_requests=_env_int("RATE_LIMIT_API_PER_MINUTE", 60)),
    WindowConfig(seconds=3600,  max_requests=_env_int("RATE_LIMIT_API_PER_HOUR",   500)),
])

# ---------------------------------------------------------------------------
# In-memory fixed-window counter store
# ---------------------------------------------------------------------------

@dataclass
class _Window:
    start: float
    count: int = 0


class _RateLimitStore:
    """
    Thread-safe in-memory store for fixed-window counters.

    Keys are strings of the form "<user_key>|<window_seconds>".
    Old windows are evicted lazily on each write when the store exceeds
    max_entries, keeping memory bounded without a background thread.
    """

    def __init__(self, max_entries: int = 50_000):
        self._data: dict[str, _Window] = {}
        self._lock = threading.Lock()
        self._max = max_entries

    def check_and_increment(self, key: str, window_seconds: int, max_requests: int) -> tuple[bool, int]:
        """
        Atomically checks whether the key is within its limit and increments
        the counter if so.

        Returns (allowed, retry_after_seconds).
        retry_after_seconds is 0 when allowed is True.
        """
        now = time.time()
        store_key = f"{key}|{window_seconds}"

        with self._lock:
            win = self._data.get(store_key)
            if win is None or now - win.start >= window_seconds:
                win = _Window(start=now, count=0)
                self._data[store_key] = win
                self._evict_if_needed()

            if win.count >= max_requests:
                retry_after = int(win.start + window_seconds - now) + 1
                return False, max(retry_after, 1)

            win.count += 1
            return True, 0

    def reset(self, key: str, window_seconds: int) -> None:
        store_key = f"{key}|{window_seconds}"
        with self._lock:
            self._data.pop(store_key, None)

    def _evict_if_needed(self) -> None:
        if len(self._data) >= self._max:
            now = time.time()
            expired = [k for k, w in self._data.items()
                       if now - w.start >= int(k.rsplit("|", 1)[-1])]
            for k in expired:
                del self._data[k]
            if len(self._data) >= self._max:
                self._data.clear()


_store = _RateLimitStore()


# ---------------------------------------------------------------------------
# Key extraction helpers
# ---------------------------------------------------------------------------

_bearer_scheme = HTTPBearer(auto_error=False)

JWT_SECRET = os.getenv("JWT_SECRET", "")
JWT_ALGORITHM = "HS256"


def _extract_user_id(request: Request) -> Optional[str]:
    """Returns the user_id from a valid Bearer JWT, or None if absent/invalid."""
    auth = request.headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        return None
    token = auth[7:]
    if not JWT_SECRET:
        return None
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        return payload.get("sub")
    except JWTError:
        return None


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def _rate_limit_key(request: Request) -> str:
    user_id = _extract_user_id(request)
    if user_id:
        return f"user:{user_id}"
    return f"ip:{_client_ip(request)}"


# ---------------------------------------------------------------------------
# Core enforcement
# ---------------------------------------------------------------------------

def _enforce(key: str, config: LimitConfig, label: str) -> None:
    """
    Checks all windows in config for key. Raises HTTP 429 on first violation.
    Logs every blocked request.
    """
    if not RATE_LIMIT_ENABLED:
        return

    for window in config.windows:
        allowed, retry_after = _store.check_and_increment(
            key, window.seconds, window.max_requests
        )
        if not allowed:
            logger.warning(
                "rate_limit_blocked key=%s label=%s window=%ds limit=%d retry_after=%ds",
                key, label, window.seconds, window.max_requests, retry_after,
            )
            raise HTTPException(
                status_code=429,
                detail=(
                    f"יותר מדי בקשות. נסי שוב בעוד {retry_after} שניות."
                    f" (מגבלה: {window.max_requests} בקשות ל-{window.seconds} שניות)"
                ),
                headers={"Retry-After": str(retry_after)},
            )


# ---------------------------------------------------------------------------
# FastAPI dependencies
# ---------------------------------------------------------------------------

def ai_rate_limit(request: Request) -> None:
    """
    Dependency for AI / expensive endpoints.
    Apply with: `Depends(ai_rate_limit)`
    """
    key = _rate_limit_key(request)
    _enforce(key, AI_LIMIT, label="ai")


def api_rate_limit(request: Request) -> None:
    """
    Dependency for general API endpoints.
    Apply with: `Depends(api_rate_limit)`
    """
    key = _rate_limit_key(request)
    _enforce(key, API_LIMIT, label="api")


# ---------------------------------------------------------------------------
# Test helpers (not used in production paths)
# ---------------------------------------------------------------------------

def _reset_store_for_tests() -> None:
    """Clears all counters. For use in tests only."""
    with _store._lock:
        _store._data.clear()
