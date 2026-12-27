"""
Unit tests for POST /api/applications (Task 61 - US 3.1.1).

Run:
    python test_applications.py

or with explicit encoding (Windows):
    $env:PYTHONIOENCODING="utf-8"; python test_applications.py
"""

import sys
import types
import unittest
from unittest.mock import MagicMock
import httpx

# ---------------------------------------------------------------------------
# Minimal stubs so main.py can be imported without real env vars / network
# ---------------------------------------------------------------------------

fake_supabase_mod = types.ModuleType("supabase")
fake_client = MagicMock()

fake_postgrest = MagicMock()
fake_postgrest.session = MagicMock(spec=[])  # not an httpx.Client => SSL patch skipped
fake_client.postgrest = fake_postgrest

fake_supabase_mod.create_client = MagicMock(return_value=fake_client)
fake_supabase_mod.Client = MagicMock
sys.modules.setdefault("supabase", fake_supabase_mod)

fake_dotenv = types.ModuleType("dotenv")
fake_dotenv.load_dotenv = lambda: None
sys.modules.setdefault("dotenv", fake_dotenv)

# ---------------------------------------------------------------------------
# Import app after stubs
# ---------------------------------------------------------------------------
import os
os.environ.setdefault("SUPABASE_URL", "https://fake.supabase.co")
os.environ.setdefault("SUPABASE_KEY", "fake-key")
os.environ.setdefault("JWT_SECRET", "test-secret")

import main as app_module

from fastapi.testclient import TestClient

client = TestClient(app_module.app, raise_server_exceptions=False)
_sb = app_module.supabase


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------

COMPANY_ID   = "co-uuid-0001"
COMPANY_NAME = "Acme Corp"
APP_ID       = "app-uuid-0001"
USER_ID      = "user-uuid-9999"


def _valid_body(**overrides):
    """Minimal valid request body using company_name."""
    base = {
        "job_title":    "Junior Backend Developer",
        "company_name": COMPANY_NAME,
        "applied_at":   "2026-12-27",
        "status":       "sent",
        "notes":        "Sent via LinkedIn",
    }
    base.update(overrides)
    return base


def _app_row(**overrides):
    """Realistic row as Supabase returns after applications INSERT."""
    base = {
        "id":             APP_ID,
        "user_id":        USER_ID,
        "company_id":     COMPANY_ID,
        "job_id":         None,
        "job_title":      "Junior Backend Developer",
        "applied_at":     "2026-12-27",
        "status":         "sent",
        "personal_notes": "Sent via LinkedIn",
        "created_at":     "2026-12-27T12:00:00Z",
    }
    base.update(overrides)
    return base


def _make_valid_jwt(user_id: str = USER_ID) -> str:
    return app_module.create_access_token(user_id, "junior")


def _headers(user_id: str = USER_ID) -> dict:
    return {"Authorization": f"Bearer {_make_valid_jwt(user_id)}"}


def _make_table_router(companies_mock, applications_mock):
    """
    Returns a side_effect function for _sb.table() that dispatches to the
    correct mock based on the table name.
    """
    def router(table_name):
        if table_name == "companies":
            return companies_mock
        return applications_mock
    return router


def _companies_mock_found(company_id=COMPANY_ID, company_name=COMPANY_NAME):
    """companies table mock: ilike returns one existing row."""
    m = MagicMock()
    select_chain = MagicMock()
    ilike_chain  = MagicMock()
    limit_chain  = MagicMock()
    limit_chain.execute.return_value = MagicMock(data=[{"id": company_id, "name": company_name}])
    ilike_chain.limit.return_value  = limit_chain
    select_chain.ilike.return_value = ilike_chain
    m.select.return_value = select_chain
    return m


def _companies_mock_not_found(insert_data=None, insert_raises=None):
    """companies table mock: ilike returns empty, insert creates new company."""
    m = MagicMock()
    # select -> ilike -> limit -> execute  (empty)
    select_chain = MagicMock()
    ilike_chain  = MagicMock()
    limit_chain  = MagicMock()
    limit_chain.execute.return_value = MagicMock(data=[])
    ilike_chain.limit.return_value  = limit_chain
    select_chain.ilike.return_value = ilike_chain
    m.select.return_value = select_chain
    # insert -> execute
    insert_chain = MagicMock()
    if insert_raises:
        insert_chain.execute.side_effect = insert_raises
    else:
        insert_chain.execute.return_value = MagicMock(
            data=insert_data or [{"id": COMPANY_ID, "name": COMPANY_NAME}]
        )
    m.insert.return_value = insert_chain
    return m


def _applications_mock(insert_data=None, insert_raises=None):
    """applications table mock: insert returns data or raises."""
    m = MagicMock()
    insert_chain = MagicMock()
    if insert_raises:
        insert_chain.execute.side_effect = insert_raises
    else:
        insert_chain.execute.return_value = MagicMock(
            data=insert_data if insert_data is not None else [_app_row()]
        )
    m.insert.return_value = insert_chain
    return m


# ---------------------------------------------------------------------------
# Test suite
# ---------------------------------------------------------------------------

class TestCreateApplicationEndpoint(unittest.TestCase):

    def tearDown(self):
        # Reset any side_effect set during a test so it does not leak.
        _sb.table.side_effect = None
        _sb.table.return_value = MagicMock()

    # ── Authentication ───────────────────────────────────────────────────────

    def test_no_token_returns_401(self):
        res = client.post("/api/applications", json=_valid_body())
        self.assertEqual(res.status_code, 401, res.text)
        print("PASS  401 when no Authorization header")

    def test_invalid_token_returns_401(self):
        res = client.post(
            "/api/applications",
            json=_valid_body(),
            headers={"Authorization": "Bearer this.is.not.a.valid.jwt"},
        )
        self.assertEqual(res.status_code, 401, res.text)
        print("PASS  401 on invalid JWT")

    # ── user_id source ───────────────────────────────────────────────────────

    def test_user_id_taken_from_token_not_body(self):
        """Backend must ignore user_id in the body and use the JWT sub instead."""
        apps_captured = {}

        co_mock  = _companies_mock_found()
        app_mock = MagicMock()

        def fake_app_insert(payload):
            apps_captured.update(payload)
            ins = MagicMock()
            ins.execute.return_value = MagicMock(data=[{**payload, "id": APP_ID, "created_at": "2026-12-27T12:00:00Z"}])
            return ins

        app_mock.insert.side_effect = fake_app_insert
        _sb.table.side_effect = _make_table_router(co_mock, app_mock)

        res = client.post(
            "/api/applications",
            json={**_valid_body(), "user_id": "attacker-id"},
            headers=_headers("correct-user-id"),
        )

        self.assertEqual(res.status_code, 201, res.text)
        self.assertEqual(apps_captured.get("user_id"), "correct-user-id")
        self.assertNotEqual(apps_captured.get("user_id"), "attacker-id")
        print("PASS  user_id sourced from JWT, not from request body")

    # ── Input validation ─────────────────────────────────────────────────────

    def test_missing_job_title_returns_422(self):
        body = _valid_body()
        del body["job_title"]
        res = client.post("/api/applications", json=body, headers=_headers())
        self.assertEqual(res.status_code, 422, res.text)
        print("PASS  422 when job_title is missing")

    def test_whitespace_job_title_returns_422(self):
        res = client.post("/api/applications", json=_valid_body(job_title="   "), headers=_headers())
        self.assertEqual(res.status_code, 422, res.text)
        print("PASS  422 on whitespace-only job_title")

    def test_non_string_job_title_returns_422(self):
        res = client.post("/api/applications", json=_valid_body(job_title=12345), headers=_headers())
        self.assertEqual(res.status_code, 422, res.text)
        print("PASS  422 on non-string job_title (integer)")

    def test_missing_applied_at_returns_422(self):
        body = _valid_body()
        del body["applied_at"]
        res = client.post("/api/applications", json=body, headers=_headers())
        self.assertEqual(res.status_code, 422, res.text)
        print("PASS  422 when applied_at is missing")

    def test_bad_date_format_returns_422(self):
        res = client.post("/api/applications", json=_valid_body(applied_at="27/12/2026"), headers=_headers())
        self.assertEqual(res.status_code, 422, res.text)
        print("PASS  422 on invalid date format (not YYYY-MM-DD)")

    def test_missing_both_company_fields_returns_422(self):
        """Neither company_id nor company_name provided => 422."""
        body = _valid_body()
        del body["company_name"]
        res = client.post("/api/applications", json=body, headers=_headers())
        self.assertEqual(res.status_code, 422, res.text)
        print("PASS  422 when both company_id and company_name are absent")

    def test_whitespace_company_name_no_company_id_returns_422(self):
        """company_name is all whitespace and company_id absent => 422."""
        res = client.post(
            "/api/applications",
            json=_valid_body(company_name="   "),
            headers=_headers(),
        )
        self.assertEqual(res.status_code, 422, res.text)
        print("PASS  422 when company_name is whitespace-only and no company_id")

    def test_status_applied_rejected_by_enum(self):
        """'applied' is no longer a valid status."""
        res = client.post("/api/applications", json=_valid_body(status="applied"), headers=_headers())
        self.assertEqual(res.status_code, 422, res.text)
        print("PASS  422 on status='applied' (removed from enum)")

    def test_status_withdrawn_rejected_by_enum(self):
        """'withdrawn' is no longer a valid status."""
        res = client.post("/api/applications", json=_valid_body(status="withdrawn"), headers=_headers())
        self.assertEqual(res.status_code, 422, res.text)
        print("PASS  422 on status='withdrawn' (removed from enum)")

    def test_invalid_status_returns_422(self):
        res = client.post("/api/applications", json=_valid_body(status="pending"), headers=_headers())
        self.assertEqual(res.status_code, 422, res.text)
        print("PASS  422 on completely invalid status value")

    # ── Default status ───────────────────────────────────────────────────────

    def test_default_status_is_sent(self):
        """When status is omitted the payload stored must be 'sent'."""
        apps_captured = {}
        co_mock  = _companies_mock_found()
        app_mock = MagicMock()

        def fake_insert(payload):
            apps_captured.update(payload)
            ins = MagicMock()
            ins.execute.return_value = MagicMock(data=[{**payload, "id": APP_ID, "created_at": "2026-12-27T12:00:00Z"}])
            return ins

        app_mock.insert.side_effect = fake_insert
        _sb.table.side_effect = _make_table_router(co_mock, app_mock)

        body = _valid_body()
        del body["status"]
        res = client.post("/api/applications", json=body, headers=_headers())

        self.assertEqual(res.status_code, 201, res.text)
        self.assertEqual(apps_captured.get("status"), "sent")
        print("PASS  default status 'sent' stored when status omitted")

    # ── notes -> personal_notes mapping ──────────────────────────────────────

    def test_notes_stored_as_personal_notes(self):
        """Body field 'notes' must be stored in column 'personal_notes'."""
        apps_captured = {}
        co_mock  = _companies_mock_found()
        app_mock = MagicMock()

        def fake_insert(payload):
            apps_captured.update(payload)
            ins = MagicMock()
            ins.execute.return_value = MagicMock(data=[{**payload, "id": APP_ID, "created_at": "2026-12-27T12:00:00Z"}])
            return ins

        app_mock.insert.side_effect = fake_insert
        _sb.table.side_effect = _make_table_router(co_mock, app_mock)

        res = client.post(
            "/api/applications",
            json=_valid_body(notes="My cover letter notes"),
            headers=_headers(),
        )

        self.assertEqual(res.status_code, 201, res.text)
        self.assertIn("personal_notes", apps_captured)
        self.assertEqual(apps_captured["personal_notes"], "My cover letter notes")
        self.assertNotIn("notes", apps_captured)
        print("PASS  notes field stored as personal_notes in DB payload")

    # ── Company resolution: existing company (by name) ────────────────────────

    def test_company_name_existing_no_insert_to_companies(self):
        """When company exists, no INSERT to companies must occur."""
        co_mock  = _companies_mock_found()
        app_mock = _applications_mock()
        _sb.table.side_effect = _make_table_router(co_mock, app_mock)

        res = client.post("/api/applications", json=_valid_body(), headers=_headers())

        self.assertEqual(res.status_code, 201, res.text)
        # companies mock must NOT have had insert() called
        co_mock.insert.assert_not_called()
        print("PASS  existing company: no INSERT to companies table")

    def test_company_name_existing_uses_found_company_id(self):
        """The resolved company_id from lookup is passed to applications INSERT."""
        apps_captured = {}
        co_mock  = _companies_mock_found(company_id="found-co-id")
        app_mock = MagicMock()

        def fake_insert(payload):
            apps_captured.update(payload)
            ins = MagicMock()
            ins.execute.return_value = MagicMock(data=[{**payload, "id": APP_ID, "created_at": "2026-12-27T12:00:00Z"}])
            return ins

        app_mock.insert.side_effect = fake_insert
        _sb.table.side_effect = _make_table_router(co_mock, app_mock)

        res = client.post("/api/applications", json=_valid_body(), headers=_headers())

        self.assertEqual(res.status_code, 201, res.text)
        self.assertEqual(apps_captured.get("company_id"), "found-co-id")
        print("PASS  existing company: found company_id used in applications INSERT")

    # ── Company resolution: new company (by name) ─────────────────────────────

    def test_company_name_new_inserts_to_companies(self):
        """Unknown company_name triggers INSERT to companies with {name: ...}."""
        co_insert_captured = {}
        co_mock = MagicMock()

        # select -> ilike -> limit -> execute  (empty)
        ilike_chain = MagicMock()
        ilike_chain.limit.return_value.execute.return_value = MagicMock(data=[])
        co_mock.select.return_value.ilike.return_value = ilike_chain.limit.return_value.execute.return_value and ilike_chain

        # rebuild properly
        select_chain = MagicMock()
        ilike_m      = MagicMock()
        limit_m      = MagicMock()
        limit_m.execute.return_value = MagicMock(data=[])
        ilike_m.limit.return_value   = limit_m
        select_chain.ilike.return_value = ilike_m
        co_mock.select.return_value  = select_chain

        def fake_co_insert(payload):
            co_insert_captured.update(payload)
            ins = MagicMock()
            ins.execute.return_value = MagicMock(data=[{"id": "new-co-id", "name": payload["name"]}])
            return ins

        co_mock.insert.side_effect = fake_co_insert

        app_mock = _applications_mock()
        _sb.table.side_effect = _make_table_router(co_mock, app_mock)

        res = client.post(
            "/api/applications",
            json=_valid_body(company_name="Brand New Startup"),
            headers=_headers(),
        )

        self.assertEqual(res.status_code, 201, res.text)
        self.assertIn("name", co_insert_captured)
        self.assertEqual(co_insert_captured["name"], "Brand New Startup")
        print("PASS  new company: INSERT to companies with {name: company_name}")

    def test_company_name_new_uses_new_company_id(self):
        """After creating a new company, its id is passed to applications INSERT."""
        apps_captured = {}

        co_mock = MagicMock()
        select_chain = MagicMock()
        ilike_m = MagicMock()
        limit_m = MagicMock()
        limit_m.execute.return_value = MagicMock(data=[])
        ilike_m.limit.return_value   = limit_m
        select_chain.ilike.return_value = ilike_m
        co_mock.select.return_value  = select_chain
        co_mock.insert.return_value.execute.return_value = MagicMock(
            data=[{"id": "new-co-id", "name": "Brand New Startup"}]
        )

        app_mock = MagicMock()

        def fake_app_insert(payload):
            apps_captured.update(payload)
            ins = MagicMock()
            ins.execute.return_value = MagicMock(data=[{**payload, "id": APP_ID, "created_at": "2026-12-27T12:00:00Z"}])
            return ins

        app_mock.insert.side_effect = fake_app_insert
        _sb.table.side_effect = _make_table_router(co_mock, app_mock)

        res = client.post(
            "/api/applications",
            json=_valid_body(company_name="Brand New Startup"),
            headers=_headers(),
        )

        self.assertEqual(res.status_code, 201, res.text)
        self.assertEqual(apps_captured.get("company_id"), "new-co-id")
        print("PASS  new company: new company_id used in applications INSERT")

    # ── Company resolution: direct company_id ────────────────────────────────

    def test_company_id_direct_skips_lookup(self):
        """When company_id is provided no DB call to companies must be made."""
        apps_captured = {}
        co_mock  = MagicMock()   # should never be called
        app_mock = MagicMock()

        def fake_app_insert(payload):
            apps_captured.update(payload)
            ins = MagicMock()
            ins.execute.return_value = MagicMock(data=[{**payload, "id": APP_ID, "created_at": "2026-12-27T12:00:00Z"}])
            return ins

        app_mock.insert.side_effect = fake_app_insert
        _sb.table.side_effect = _make_table_router(co_mock, app_mock)

        body = {
            "job_title":  "Junior Backend Developer",
            "company_id": "direct-co-id",
            "applied_at": "2026-12-27",
            "status":     "sent",
        }
        res = client.post("/api/applications", json=body, headers=_headers())

        self.assertEqual(res.status_code, 201, res.text)
        self.assertEqual(apps_captured.get("company_id"), "direct-co-id")
        co_mock.select.assert_not_called()
        co_mock.insert.assert_not_called()
        print("PASS  company_id direct: no lookup or insert to companies")

    # ── 201 response shape ───────────────────────────────────────────────────

    def test_success_returns_201_with_application(self):
        co_mock  = _companies_mock_found()
        app_mock = _applications_mock()
        _sb.table.side_effect = _make_table_router(co_mock, app_mock)

        res = client.post("/api/applications", json=_valid_body(), headers=_headers())

        self.assertEqual(res.status_code, 201, res.text)
        body = res.json()
        self.assertIn("application", body)
        self.assertEqual(body["application"]["id"], APP_ID)
        # company_name should be attached for frontend convenience
        self.assertEqual(body["application"].get("company_name"), COMPANY_NAME)
        print("PASS  201 with application record and company_name attached")

    def test_optional_job_id_accepted(self):
        co_mock  = _companies_mock_found()
        app_mock = _applications_mock(insert_data=[_app_row(job_id="job-uuid-555")])
        _sb.table.side_effect = _make_table_router(co_mock, app_mock)

        res = client.post(
            "/api/applications",
            json=_valid_body(job_id="job-uuid-555"),
            headers=_headers(),
        )

        self.assertEqual(res.status_code, 201, res.text)
        self.assertEqual(res.json()["application"]["job_id"], "job-uuid-555")
        print("PASS  201 when optional job_id is provided")

    # ── DB errors ────────────────────────────────────────────────────────────

    def test_applications_db_error_returns_500(self):
        co_mock  = _companies_mock_found()
        app_mock = _applications_mock(insert_raises=Exception("connection timeout"))
        _sb.table.side_effect = _make_table_router(co_mock, app_mock)

        res = client.post("/api/applications", json=_valid_body(), headers=_headers())
        self.assertEqual(res.status_code, 500, res.text)
        print("PASS  500 on generic DB error in applications INSERT")

    def test_applications_fk_error_returns_400(self):
        co_mock  = _companies_mock_found()
        app_mock = _applications_mock(insert_raises=Exception("23503: foreign key violation"))
        _sb.table.side_effect = _make_table_router(co_mock, app_mock)

        res = client.post("/api/applications", json=_valid_body(), headers=_headers())
        self.assertEqual(res.status_code, 400, res.text)
        print("PASS  400 on FK violation in applications INSERT")

    def test_applications_invalid_syntax_returns_422(self):
        co_mock  = _companies_mock_found()
        app_mock = _applications_mock(insert_raises=Exception("22P02: invalid input syntax for type uuid"))
        _sb.table.side_effect = _make_table_router(co_mock, app_mock)

        res = client.post("/api/applications", json=_valid_body(), headers=_headers())
        self.assertEqual(res.status_code, 422, res.text)
        print("PASS  422 on invalid input syntax error in applications INSERT")


# ---------------------------------------------------------------------------
if __name__ == "__main__":
    import io

    buf = io.StringIO()
    loader = unittest.TestLoader()
    suite  = loader.loadTestsFromTestCase(TestCreateApplicationEndpoint)
    runner = unittest.TextTestRunner(verbosity=2, stream=buf)
    result = runner.run(suite)

    output = buf.getvalue()
    sys.stdout.write(output)
    sys.stdout.flush()

    sys.exit(0 if result.wasSuccessful() else 1)
