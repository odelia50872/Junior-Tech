"""
Unit tests for login (POST /api/auth/login) and role-based access to the
content-management endpoints S12/S13 (/api/content*).

Acceptance criteria covered:
  1. Valid email + password → JWT with the user's role (junior / content_manager).
  2. Wrong details → one identical 401 "אימייל או סיסמה שגויים" response,
     whether the email is unknown or the password is wrong.
  3. A junior calling S12/S13 endpoints → 403; no/invalid/expired token → 401.

Runs without a real Supabase connection: the supabase client is stubbed and
only fake test users (defined below) are used.

Run (inside the backend container):
    python test_auth.py
"""

import sys
import types
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, patch
import httpx  # noqa: F401  (must be imported before main.py so TestClient works)

# ---------------------------------------------------------------------------
# Minimal stubs so main.py can be imported without real env vars / network
# ---------------------------------------------------------------------------
fake_supabase_mod = types.ModuleType("supabase")
fake_client = MagicMock()
fake_postgrest = MagicMock()
fake_postgrest.session = MagicMock(spec=[])  # isinstance(x, httpx.Client) → False
fake_client.postgrest = fake_postgrest
fake_supabase_mod.create_client = MagicMock(return_value=fake_client)
fake_supabase_mod.Client = MagicMock
sys.modules.setdefault("supabase", fake_supabase_mod)

fake_dotenv = types.ModuleType("dotenv")
fake_dotenv.load_dotenv = lambda: None
sys.modules.setdefault("dotenv", fake_dotenv)

import os  # noqa: E402
os.environ.setdefault("SUPABASE_URL", "https://fake.supabase.co")
os.environ.setdefault("SUPABASE_KEY", "fake-key")
os.environ.setdefault("JWT_SECRET", "test-secret")

import main as app_module  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from jose import jwt  # noqa: E402

client = TestClient(app_module.app, raise_server_exceptions=False)
_sb = app_module.supabase

INVALID_MSG = "אימייל או סיסמה שגויים"

# ---------------------------------------------------------------------------
# Fake test users (never real accounts)
# ---------------------------------------------------------------------------
JUNIOR_PASSWORD = "JuniorPass123"
MANAGER_PASSWORD = "ManagerPass123"

JUNIOR_ROW = {
    "id": "test-junior-0001",
    "full_name": "Test Junior",
    "email": "junior@example.com",
    "hashed_password": app_module.pwd_context.hash(JUNIOR_PASSWORD),
    "role": "junior",
}
MANAGER_ROW = {
    "id": "test-manager-0001",
    "full_name": "Test Manager",
    "email": "manager@example.com",
    "hashed_password": app_module.pwd_context.hash(MANAGER_PASSWORD),
    "role": "content_manager",
}


def _users_table(rows):
    """Mock for supabase.table("users").select(...).eq(...).execute() → rows."""
    table = MagicMock()
    table.select.return_value.eq.return_value.execute.return_value = MagicMock(data=rows)
    return table


def _login(email, password, rows):
    _sb.table.return_value = _users_table(rows)
    return client.post("/api/auth/login", json={"email": email, "password": password})


def _token(sub="test-junior-0001", role="junior", secret=None, exp_delta=timedelta(hours=1), **extra):
    payload = {"exp": datetime.now(timezone.utc) + exp_delta, **extra}
    if sub is not None:
        payload["sub"] = sub
    if role is not None:
        payload["role"] = role
    return jwt.encode(payload, secret or app_module.JWT_SECRET, algorithm="HS256")


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


CONTENT_ENDPOINTS = [
    ("get", "/api/content"),           # S12 — list
    ("post", "/api/content"),          # S13 — create
    ("put", "/api/content/item-1"),    # S13 — edit
]


# ===========================================================================
# Criterion 1 — valid login issues a JWT with the right role
# ===========================================================================
class TestLoginSuccess(unittest.TestCase):

    def test_junior_login_returns_jwt_with_junior_role(self):
        res = _login("junior@example.com", JUNIOR_PASSWORD, [JUNIOR_ROW])
        self.assertEqual(res.status_code, 200, res.text)
        data = res.json()
        self.assertEqual(data["token_type"], "bearer")
        self.assertEqual(data["user"]["role"], "junior")  # frontend → /dashboard (S3)
        claims = jwt.decode(data["access_token"], app_module.JWT_SECRET, algorithms=["HS256"])
        self.assertEqual(claims["sub"], "test-junior-0001")
        self.assertEqual(claims["role"], "junior")
        print("✅  junior login → 200 + JWT(role=junior)")

    def test_content_manager_login_returns_jwt_with_manager_role(self):
        res = _login("manager@example.com", MANAGER_PASSWORD, [MANAGER_ROW])
        self.assertEqual(res.status_code, 200, res.text)
        data = res.json()
        self.assertEqual(data["user"]["role"], "content_manager")  # frontend → /content (S12)
        claims = jwt.decode(data["access_token"], app_module.JWT_SECRET, algorithms=["HS256"])
        self.assertEqual(claims["role"], "content_manager")
        print("✅  content_manager login → 200 + JWT(role=content_manager)")

    def test_token_has_limited_lifetime(self):
        res = _login("junior@example.com", JUNIOR_PASSWORD, [JUNIOR_ROW])
        claims = jwt.decode(res.json()["access_token"], app_module.JWT_SECRET, algorithms=["HS256"])
        exp = datetime.fromtimestamp(claims["exp"], tz=timezone.utc)
        expected = datetime.now(timezone.utc) + app_module.JWT_EXPIRES_DELTA
        self.assertLess(abs((exp - expected).total_seconds()), 60)
        self.assertLessEqual(app_module.JWT_EXPIRES_DELTA, timedelta(days=30))
        print("✅  JWT has an exp claim matching JWT_EXPIRES_IN")

    def test_password_hash_not_returned(self):
        res = _login("junior@example.com", JUNIOR_PASSWORD, [JUNIOR_ROW])
        self.assertNotIn("hashed_password", res.text)
        self.assertNotIn(JUNIOR_ROW["hashed_password"], res.text)
        print("✅  hashed_password is not in the login response")

    def test_email_is_normalised_like_registration(self):
        table = _users_table([JUNIOR_ROW])
        _sb.table.return_value = table
        res = client.post("/api/auth/login",
                          json={"email": "  Junior@Example.COM ", "password": JUNIOR_PASSWORD})
        self.assertEqual(res.status_code, 200, res.text)
        table.select.return_value.eq.assert_called_with("email", "junior@example.com")
        print("✅  login email is trimmed + lower-cased (matches registration)")

    def test_issued_token_works_on_protected_endpoint(self):
        res = _login("manager@example.com", MANAGER_PASSWORD, [MANAGER_ROW])
        token = res.json()["access_token"]
        self.assertEqual(client.get("/api/content", headers=_auth(token)).status_code, 200)
        print("✅  token from login is accepted by GET /api/content")


# ===========================================================================
# Criterion 2 — wrong details → one identical 401 response
# ===========================================================================
class TestLoginFailure(unittest.TestCase):

    def test_wrong_password_returns_401_unified_message(self):
        res = _login("junior@example.com", "WrongPass999", [JUNIOR_ROW])
        self.assertEqual(res.status_code, 401)
        self.assertEqual(res.json(), {"detail": INVALID_MSG})
        print("✅  wrong password → 401 + unified message")

    def test_unknown_email_returns_401_unified_message(self):
        res = _login("nobody@example.com", JUNIOR_PASSWORD, [])
        self.assertEqual(res.status_code, 401)
        self.assertEqual(res.json(), {"detail": INVALID_MSG})
        print("✅  unknown email → 401 + unified message")

    def test_unknown_email_and_wrong_password_responses_are_identical(self):
        wrong_pw = _login("junior@example.com", "WrongPass999", [JUNIOR_ROW])
        no_user = _login("nobody@example.com", "WrongPass999", [])
        self.assertEqual(wrong_pw.status_code, no_user.status_code)
        self.assertEqual(wrong_pw.content, no_user.content)
        self.assertEqual(wrong_pw.headers.get("content-type"), no_user.headers.get("content-type"))
        self.assertEqual(wrong_pw.headers.get("content-length"), no_user.headers.get("content-length"))
        print("✅  unknown email and wrong password give byte-identical responses")

    def test_unknown_email_still_runs_bcrypt(self):
        """Similar response time: bcrypt runs even when the email does not exist."""
        with patch.object(app_module.pwd_context, "verify",
                          wraps=app_module.pwd_context.verify) as spy:
            _login("nobody@example.com", JUNIOR_PASSWORD, [])
            self.assertEqual(spy.call_count, 1)
        print("✅  bcrypt verify runs also for an unknown email")

    def test_user_without_hash_or_bad_hash_returns_same_401(self):
        for bad_hash in (None, "", "not-a-bcrypt-hash"):
            row = {**JUNIOR_ROW, "hashed_password": bad_hash}
            res = _login("junior@example.com", JUNIOR_PASSWORD, [row])
            self.assertEqual(res.status_code, 401, bad_hash)
            self.assertEqual(res.json(), {"detail": INVALID_MSG})
        print("✅  missing/corrupt hash → same 401 (never 500)")

    def test_password_from_other_user_fails(self):
        res = _login("junior@example.com", MANAGER_PASSWORD, [JUNIOR_ROW])
        self.assertEqual(res.status_code, 401)
        print("✅  another user's password → 401")


# ===========================================================================
# Criterion 3 — S12/S13 endpoints: junior → 403, no/bad token → 401
# ===========================================================================
class TestContentRBAC(unittest.TestCase):

    def _call(self, method, path, headers=None):
        return getattr(client, method)(path, headers=headers or {})

    def test_junior_gets_403_on_all_content_endpoints(self):
        token = _token(role="junior")
        for method, path in CONTENT_ENDPOINTS:
            res = self._call(method, path, _auth(token))
            self.assertEqual(res.status_code, 403, f"{method.upper()} {path}")
        print("✅  junior → 403 on GET/POST/PUT /api/content (S12/S13)")

    def test_junior_token_from_real_login_gets_403(self):
        token = _login("junior@example.com", JUNIOR_PASSWORD, [JUNIOR_ROW]).json()["access_token"]
        self.assertEqual(client.get("/api/content", headers=_auth(token)).status_code, 403)
        print("✅  junior token issued by login → 403 on S12")

    def test_no_token_gets_401(self):
        for method, path in CONTENT_ENDPOINTS:
            self.assertEqual(self._call(method, path).status_code, 401, f"{method.upper()} {path}")
        print("✅  no token → 401")

    def test_invalid_tokens_get_401(self):
        bad_tokens = {
            "garbage": "not.a.jwt",
            "wrong secret": _token(role="content_manager", secret="another-secret"),
            "expired": _token(role="content_manager", exp_delta=timedelta(seconds=-10)),
            "missing role": _token(role=None),
            "missing sub": _token(sub=None, role="content_manager"),
        }
        for name, token in bad_tokens.items():
            for method, path in CONTENT_ENDPOINTS:
                res = self._call(method, path, _auth(token))
                self.assertEqual(res.status_code, 401, f"{name}: {method.upper()} {path}")
        print("✅  garbage / wrong-secret / expired / incomplete token → 401")

    def test_content_manager_passes_role_check(self):
        token = _token(sub="test-manager-0001", role="content_manager")
        self.assertEqual(client.get("/api/content", headers=_auth(token)).status_code, 200)
        # S13 handlers are placeholders (501) — what matters is they are not 401/403.
        self.assertEqual(client.post("/api/content", headers=_auth(token)).status_code, 501)
        self.assertEqual(client.put("/api/content/item-1", headers=_auth(token)).status_code, 501)
        print("✅  content_manager passes the role check on S12/S13")

    def test_every_content_route_requires_content_manager(self):
        """Guard: any future /api/content* route must keep the server-side role check."""
        routes = [r for r in app_module.app.routes if getattr(r, "path", "").startswith("/api/content")]
        self.assertGreaterEqual(len(routes), 3)
        for route in routes:
            calls = [d.call for d in route.dependant.dependencies]
            self.assertIn(app_module.require_content_manager, calls, route.path)
        print("✅  every /api/content* route depends on require_content_manager")


if __name__ == "__main__":
    unittest.main(verbosity=1)
