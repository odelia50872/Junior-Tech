"""
Unit tests for the rate limiting module (rate_limit.py).

Covers:
- Requests below the limit pass through.
- Exceeding the limit returns HTTP 429 with Retry-After.
- Different users / IPs are isolated from one another.
- Resetting a window (quota reset) works correctly.
- Rate limiting can be disabled via RATE_LIMIT_ENABLED=false.
"""

import os
import time
import importlib
import threading
from unittest.mock import patch, MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_app(ai_per_minute: int = 3, api_per_minute: int = 5, enabled: str = "true"):
    """
    Returns a fresh TestClient backed by a minimal FastAPI app whose
    rate-limit counters are reset and limits overridden.
    """
    env_patch = {
        "RATE_LIMIT_AI_PER_MINUTE":  str(ai_per_minute),
        "RATE_LIMIT_AI_PER_HOUR":    "1000",
        "RATE_LIMIT_AI_PER_DAY":     "10000",
        "RATE_LIMIT_API_PER_MINUTE": str(api_per_minute),
        "RATE_LIMIT_API_PER_HOUR":   "10000",
        "RATE_LIMIT_ENABLED":        enabled,
        "JWT_SECRET":                "test-secret-not-for-production",
    }
    with patch.dict(os.environ, env_patch):
        import rate_limit as rl
        importlib.reload(rl)
        rl._reset_store_for_tests()

        app = FastAPI()

        @app.get("/ai-endpoint")
        def ai_endpoint(_rl=__import__("fastapi").Depends(rl.ai_rate_limit)):
            return {"ok": True}

        @app.get("/api-endpoint")
        def api_endpoint(_rl=__import__("fastapi").Depends(rl.api_rate_limit)):
            return {"ok": True}

        return TestClient(app, raise_server_exceptions=False), rl


def _auth_header(user_id: str, secret: str = "test-secret-not-for-production") -> dict:
    from jose import jwt as _jwt
    from datetime import datetime, timedelta, timezone
    token = _jwt.encode(
        {"sub": user_id, "role": "junior",
         "exp": datetime.now(timezone.utc) + timedelta(hours=1)},
        secret, algorithm="HS256",
    )
    return {"Authorization": f"Bearer {token}"}


# ---------------------------------------------------------------------------
# 1. Requests below the limit pass
# ---------------------------------------------------------------------------

class TestBelowLimit:
    def test_ai_requests_below_limit_all_pass(self):
        client, rl = _make_app(ai_per_minute=3)
        headers = _auth_header("user-below-limit")
        for _ in range(3):
            resp = client.get("/ai-endpoint", headers=headers)
            assert resp.status_code == 200

    def test_api_requests_below_limit_all_pass(self):
        client, rl = _make_app(api_per_minute=5)
        headers = _auth_header("user-below-api-limit")
        for _ in range(5):
            resp = client.get("/api-endpoint", headers=headers)
            assert resp.status_code == 200


# ---------------------------------------------------------------------------
# 2. Exceeding the limit returns 429 with Retry-After
# ---------------------------------------------------------------------------

class TestLimitExceeded:
    def test_ai_exceeds_returns_429(self):
        client, rl = _make_app(ai_per_minute=2)
        headers = _auth_header("user-ai-exceed")
        for _ in range(2):
            assert client.get("/ai-endpoint", headers=headers).status_code == 200
        resp = client.get("/ai-endpoint", headers=headers)
        assert resp.status_code == 429

    def test_429_includes_retry_after_header(self):
        client, rl = _make_app(ai_per_minute=1)
        headers = _auth_header("user-retry-header")
        client.get("/ai-endpoint", headers=headers)
        resp = client.get("/ai-endpoint", headers=headers)
        assert resp.status_code == 429
        assert "Retry-After" in resp.headers
        retry_after = int(resp.headers["Retry-After"])
        assert retry_after >= 1

    def test_429_body_contains_message(self):
        client, rl = _make_app(ai_per_minute=1)
        headers = _auth_header("user-body-message")
        client.get("/ai-endpoint", headers=headers)
        resp = client.get("/ai-endpoint", headers=headers)
        assert resp.status_code == 429
        body = resp.json()
        assert "detail" in body
        assert len(body["detail"]) > 0

    def test_api_exceeds_returns_429(self):
        client, rl = _make_app(api_per_minute=3)
        headers = _auth_header("user-api-exceed")
        for _ in range(3):
            assert client.get("/api-endpoint", headers=headers).status_code == 200
        resp = client.get("/api-endpoint", headers=headers)
        assert resp.status_code == 429


# ---------------------------------------------------------------------------
# 3. Isolation between different users / IPs
# ---------------------------------------------------------------------------

class TestIsolation:
    def test_different_users_isolated(self):
        client, rl = _make_app(ai_per_minute=2)
        headers_a = _auth_header("user-a-isolation")
        headers_b = _auth_header("user-b-isolation")

        # Exhaust user A
        client.get("/ai-endpoint", headers=headers_a)
        client.get("/ai-endpoint", headers=headers_a)
        assert client.get("/ai-endpoint", headers=headers_a).status_code == 429

        # User B is unaffected
        assert client.get("/ai-endpoint", headers=headers_b).status_code == 200

    def test_different_ips_isolated(self):
        client, rl = _make_app(ai_per_minute=2)
        # Simulate different IPs via X-Forwarded-For (no auth = IP-based key)
        for _ in range(2):
            assert client.get(
                "/ai-endpoint", headers={"X-Forwarded-For": "10.0.0.1"}
            ).status_code == 200
        assert client.get(
            "/ai-endpoint", headers={"X-Forwarded-For": "10.0.0.1"}
        ).status_code == 429

        # Different IP is fine
        assert client.get(
            "/ai-endpoint", headers={"X-Forwarded-For": "10.0.0.2"}
        ).status_code == 200

    def test_authenticated_and_anonymous_isolated(self):
        client, rl = _make_app(ai_per_minute=1)
        headers_auth = _auth_header("user-auth-vs-anon")

        # Anonymous request uses IP key — exhausts that bucket
        client.get("/ai-endpoint", headers={"X-Forwarded-For": "1.2.3.4"})
        assert client.get(
            "/ai-endpoint", headers={"X-Forwarded-For": "1.2.3.4"}
        ).status_code == 429

        # Authenticated user has a separate bucket
        assert client.get("/ai-endpoint", headers=headers_auth).status_code == 200


# ---------------------------------------------------------------------------
# 4. Window reset
# ---------------------------------------------------------------------------

class TestWindowReset:
    def test_reset_clears_counter(self):
        client, rl = _make_app(ai_per_minute=1)
        headers = _auth_header("user-reset-test")
        # Exhaust
        client.get("/ai-endpoint", headers=headers)
        assert client.get("/ai-endpoint", headers=headers).status_code == 429

        # Manually reset the window
        rl._store.reset("user:user-reset-test", 60)

        # Now the request should pass again
        assert client.get("/ai-endpoint", headers=headers).status_code == 200

    def test_window_expires_naturally(self):
        """Uses a 1-second window to verify natural expiry without real sleep."""
        env_patch = {
            "RATE_LIMIT_AI_PER_MINUTE": "1000",
            "RATE_LIMIT_AI_PER_HOUR":   "1000",
            "RATE_LIMIT_AI_PER_DAY":    "1000",
            "RATE_LIMIT_API_PER_MINUTE": "1000",
            "RATE_LIMIT_API_PER_HOUR":   "1000",
            "RATE_LIMIT_ENABLED": "true",
            "JWT_SECRET": "test-secret-not-for-production",
        }
        with patch.dict(os.environ, env_patch):
            import rate_limit as rl
            importlib.reload(rl)
            rl._reset_store_for_tests()

        key = "user:window-expiry-user"
        # Inject a window that started 2 seconds ago (already expired for a 1 s window)
        from rate_limit import _store, _Window
        with _store._lock:
            _store._data[f"{key}|1"] = _Window(start=time.time() - 2, count=999)

        allowed, _ = _store.check_and_increment(key, 1, 10)
        assert allowed, "Expired window should reset and allow the request"


# ---------------------------------------------------------------------------
# 5. Rate limiting disabled
# ---------------------------------------------------------------------------

class TestDisabled:
    def test_disabled_allows_unlimited_requests(self):
        client, rl = _make_app(ai_per_minute=1, enabled="false")
        headers = _auth_header("user-unlimited")
        for _ in range(10):
            resp = client.get("/ai-endpoint", headers=headers)
            assert resp.status_code == 200


# ---------------------------------------------------------------------------
# 6. Store internals
# ---------------------------------------------------------------------------

class TestStore:
    def test_concurrent_increments_are_safe(self):
        """Multiple threads incrementing the same key should not exceed the limit."""
        import rate_limit as rl
        importlib.reload(rl)
        rl._reset_store_for_tests()

        store = rl._RateLimitStore()
        successes = []
        lock = threading.Lock()

        def _do():
            allowed, _ = store.check_and_increment("concurrent-key", 60, 10)
            if allowed:
                with lock:
                    successes.append(1)

        threads = [threading.Thread(target=_do) for _ in range(50)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert len(successes) == 10, f"Expected exactly 10 successes, got {len(successes)}"

    def test_eviction_does_not_raise(self):
        """Store eviction under heavy load should not raise an exception."""
        import rate_limit as rl
        importlib.reload(rl)
        store = rl._RateLimitStore(max_entries=5)
        for i in range(20):
            store.check_and_increment(f"evict-key-{i}", 60, 100)
