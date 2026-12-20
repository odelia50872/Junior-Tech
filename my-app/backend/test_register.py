"""
Local unit tests for POST /api/auth/register (Task 50).

These tests run without a real Supabase connection by patching the
supabase client, so they work offline and in CI.

Run:
    python test_register.py
"""

import sys
import types
import unittest
from unittest.mock import MagicMock, patch
import httpx  # must be imported before main.py so TestClient works

# ---------------------------------------------------------------------------
# Minimal stubs so main.py can be imported without real env vars / network
# ---------------------------------------------------------------------------

# Stub supabase module
fake_supabase_mod = types.ModuleType("supabase")
fake_client = MagicMock()

# Make postgrest.session look like a real httpx.Client so the isinstance()
# check in main.py evaluates to False → SSL patch is skipped cleanly.
fake_postgrest = MagicMock()
fake_postgrest.session = MagicMock(spec=[])  # spec=[] means isinstance(x, httpx.Client) → False
fake_client.postgrest = fake_postgrest

fake_supabase_mod.create_client = MagicMock(return_value=fake_client)
fake_supabase_mod.Client = MagicMock
sys.modules.setdefault("supabase", fake_supabase_mod)

# Stub dotenv
fake_dotenv = types.ModuleType("dotenv")
fake_dotenv.load_dotenv = lambda: None
sys.modules.setdefault("dotenv", fake_dotenv)

# ---------------------------------------------------------------------------
# Import the app AFTER stubs are in place
# ---------------------------------------------------------------------------
import os
os.environ.setdefault("SUPABASE_URL", "https://fake.supabase.co")
os.environ.setdefault("SUPABASE_KEY", "fake-key")

import main as app_module  # noqa: E402

from fastapi.testclient import TestClient  # noqa: E402

client = TestClient(app_module.app, raise_server_exceptions=False)

# Convenience: grab the supabase mock used inside main
_sb = app_module.supabase


def _make_table_mock(existing_data, insert_data=None, insert_raises=None):
    """
    Returns a mock that satisfies:
        supabase.table(...).select(...).eq(...).execute()
        supabase.table(...).insert(...).execute()

    insert_raises: if set, insert().execute() raises this exception instead.
    """
    table_mock = MagicMock()

    # .select().eq().execute() — for the duplicate-check query
    eq_chain = MagicMock()
    eq_chain.execute.return_value = MagicMock(data=existing_data)
    select_chain = MagicMock()
    select_chain.eq.return_value = eq_chain
    table_mock.select.return_value = select_chain

    # .insert().execute() — for the actual INSERT
    insert_chain = MagicMock()
    if insert_raises:
        insert_chain.execute.side_effect = insert_raises
    else:
        insert_chain.execute.return_value = MagicMock(data=insert_data or [])
    table_mock.insert.return_value = insert_chain

    return table_mock


# ---------------------------------------------------------------------------
# Test cases
# ---------------------------------------------------------------------------

class TestRegisterEndpoint(unittest.TestCase):

    # ── 1. Successful registration → 201 ─────────────────────────────────────
    def test_successful_registration_returns_201(self):
        new_user = {
            "id": "uuid-1234",
            "email": "test@example.com",
            "full_name": "Test User",
            "role": "junior",
            "allow_anonymous_data": True,
        }
        _sb.table.return_value = _make_table_mock(
            existing_data=[],
            insert_data=[new_user],
        )

        res = client.post("/api/auth/register", json={
            "email": "test@example.com",
            "password": "SecurePass1",
            "full_name": "Test User",
        })

        self.assertEqual(res.status_code, 201, res.text)
        body = res.json()
        self.assertEqual(body["user"]["email"], "test@example.com")
        self.assertNotIn("hashed_password", body["user"])
        self.assertNotIn("password", body["user"])
        print("✅  201 on valid registration")

    # ── 2. bcrypt hash stored + role + allow_anonymous_data ──────────────────
    def test_insert_uses_real_bcrypt_hash(self):
        from passlib.context import CryptContext
        ctx = CryptContext(schemes=["bcrypt"], deprecated="auto")
        captured_insert = {}

        def fake_table(name):
            m = MagicMock()
            sel = MagicMock()
            sel.eq.return_value.execute.return_value = MagicMock(data=[])
            m.select.return_value = sel

            def fake_insert(payload):
                captured_insert.update(payload)
                ins = MagicMock()
                ins.execute.return_value = MagicMock(data=[{
                    "id": "uuid-5678",
                    "email": payload["email"],
                    "full_name": payload["full_name"],
                }])
                return ins
            m.insert.side_effect = fake_insert
            return m

        _sb.table.side_effect = fake_table

        client.post("/api/auth/register", json={
            "email": "hash@example.com",
            "password": "GoodPass99",
            "full_name": "Hash Tester",
        })

        self.assertIn("hashed_password", captured_insert)
        hp = captured_insert["hashed_password"]
        self.assertTrue(hp.startswith("$2b$"), f"Not a bcrypt hash: {hp}")
        self.assertTrue(ctx.verify("GoodPass99", hp))
        self.assertEqual(captured_insert["role"], "junior")
        self.assertTrue(captured_insert["allow_anonymous_data"])
        print("✅  bcrypt hash stored correctly, role='junior', allow_anonymous_data=True")

        _sb.table.side_effect = None

    # ── 3. Invalid email format → 422 ────────────────────────────────────────
    def test_invalid_email_returns_422(self):
        res = client.post("/api/auth/register", json={
            "email": "not-an-email",
            "password": "ValidPass1",
            "full_name": "Bad Email",
        })
        self.assertEqual(res.status_code, 422, res.text)
        print("✅  422 on bad email format")

    # ── 4. Duplicate email (pre-check) → 409 ─────────────────────────────────
    def test_duplicate_email_returns_409(self):
        _sb.table.return_value = _make_table_mock(
            existing_data=[{"id": "existing-uuid"}],
        )
        res = client.post("/api/auth/register", json={
            "email": "taken@example.com",
            "password": "ValidPass1",
            "full_name": "Existing User",
        })
        self.assertEqual(res.status_code, 409, res.text)
        print("✅  409 on duplicate email (pre-check)")

    # ── 5. DB unique constraint "UNIQUE" (uppercase) → 409 ───────────────────
    def test_db_unique_constraint_uppercase_returns_409(self):
        """DB raises 'UNIQUE constraint failed' with uppercase — must still be 409."""
        _sb.table.return_value = _make_table_mock(
            existing_data=[],  # pre-check passes
            insert_raises=Exception("UNIQUE constraint failed: users.email"),
        )
        res = client.post("/api/auth/register", json={
            "email": "race@example.com",
            "password": "ValidPass1",
            "full_name": "Race Condition",
        })
        self.assertEqual(res.status_code, 409, res.text)
        print("✅  409 on DB UNIQUE constraint violation (uppercase)")

    # ── 6. DB error 23505 → 409 ───────────────────────────────────────────────
    def test_db_error_23505_returns_409(self):
        _sb.table.return_value = _make_table_mock(
            existing_data=[],
            insert_raises=Exception("ERROR 23505: duplicate key value"),
        )
        res = client.post("/api/auth/register", json={
            "email": "pg@example.com",
            "password": "ValidPass1",
            "full_name": "PG User",
        })
        self.assertEqual(res.status_code, 409, res.text)
        print("✅  409 on DB error code 23505")

    # ── 7. Generic DB error → 500 ────────────────────────────────────────────
    def test_generic_db_error_returns_500(self):
        _sb.table.return_value = _make_table_mock(
            existing_data=[],
            insert_raises=Exception("connection timeout"),
        )
        res = client.post("/api/auth/register", json={
            "email": "timeout@example.com",
            "password": "ValidPass1",
            "full_name": "Timeout User",
        })
        self.assertEqual(res.status_code, 500, res.text)
        print("✅  500 on generic DB error")

    # ── 8. Password too short → 422 ──────────────────────────────────────────
    def test_short_password_returns_422(self):
        res = client.post("/api/auth/register", json={
            "email": "short@example.com",
            "password": "abc",
            "full_name": "Short Pass",
        })
        self.assertEqual(res.status_code, 422, res.text)
        print("✅  422 on password shorter than 8 chars")

    # ── 9. Password over 72 bytes → 422 ──────────────────────────────────────
    def test_password_over_72_bytes_returns_422(self):
        long_pass = "A" * 73
        res = client.post("/api/auth/register", json={
            "email": "long@example.com",
            "password": long_pass,
            "full_name": "Long Pass",
        })
        self.assertEqual(res.status_code, 422, res.text)
        print("✅  422 on password exceeding 72 bytes")

    # ── 10. Email normalisation: mixed case → stored as lowercase ────────────
    def test_email_normalised_to_lowercase(self):
        """Test@Mail.COM must be stored as test@mail.com."""
        captured = {}

        def fake_table(name):
            m = MagicMock()
            sel = MagicMock()
            sel.eq.return_value.execute.return_value = MagicMock(data=[])
            m.select.return_value = sel

            def fake_insert(payload):
                captured.update(payload)
                ins = MagicMock()
                ins.execute.return_value = MagicMock(data=[{
                    "id": "uuid-norm",
                    "email": payload["email"],
                    "full_name": payload["full_name"],
                }])
                return ins
            m.insert.side_effect = fake_insert
            return m

        _sb.table.side_effect = fake_table

        client.post("/api/auth/register", json={
            "email": "Test@Mail.COM",
            "password": "NormPass1",
            "full_name": "Norm User",
        })

        self.assertEqual(captured.get("email"), "test@mail.com")
        print("✅  Email normalised to lowercase before INSERT")

        _sb.table.side_effect = None

    # ── 11. Duplicate email different case → 409 ─────────────────────────────
    def test_duplicate_email_different_case_returns_409(self):
        """Test@mail.com must match test@mail.com already in DB."""
        _sb.table.return_value = _make_table_mock(
            existing_data=[{"id": "existing-uuid"}],
        )
        res = client.post("/api/auth/register", json={
            "email": "Test@mail.com",   # mixed case — normalised → test@mail.com
            "password": "ValidPass1",
            "full_name": "Case User",
        })
        self.assertEqual(res.status_code, 409, res.text)
        print("✅  409 on duplicate email with different case")

    # ── 12. hashed_password never in response ────────────────────────────────
    def test_hashed_password_not_in_response(self):
        new_user = {
            "id": "uuid-9999",
            "email": "safe@example.com",
            "full_name": "Safe User",
            "hashed_password": "$2b$12$fakehash",
            "role": "junior",
        }
        _sb.table.return_value = _make_table_mock(
            existing_data=[],
            insert_data=[new_user],
        )
        res = client.post("/api/auth/register", json={
            "email": "safe@example.com",
            "password": "SafePass1",
            "full_name": "Safe User",
        })
        self.assertEqual(res.status_code, 201, res.text)
        self.assertNotIn("hashed_password", res.text)
        self.assertNotIn("$2b$", res.text)
        print("✅  hashed_password not present in response body")


# ---------------------------------------------------------------------------
if __name__ == "__main__":
    loader = unittest.TestLoader()
    suite = loader.loadTestsFromTestCase(TestRegisterEndpoint)
    runner = unittest.TextTestRunner(verbosity=0)
    result = runner.run(suite)
    sys.exit(0 if result.wasSuccessful() else 1)
