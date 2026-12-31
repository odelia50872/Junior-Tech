"""
Unit tests for the daily response-rate job and the company response-rate API.

Run:
    python test_response_rates.py
"""

import sys
import types
import unittest
from unittest.mock import MagicMock

# ---------------------------------------------------------------------------
# Minimal stubs so main.py can be imported without real env vars / network
# ---------------------------------------------------------------------------
fake_supabase_mod = types.ModuleType("supabase")
fake_client = MagicMock()
fake_client.postgrest = MagicMock()
fake_client.postgrest.session = MagicMock(spec=[])  # not an httpx.Client => SSL patch skipped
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
from services import response_rate_job as job  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

client = TestClient(app_module.app, raise_server_exceptions=False)  # no `with`: startup (scheduler) not run
_sb = app_module.supabase

ROW = {
    "id": "co-1",
    "name": "Acme",
    "total_applications": 8,
    "total_interviews": 2,
    "response_rate": 25.0,
    "stats_updated_at": "2026-12-28T07:00:00+00:00",
}


def _query_returning(data):
    q = MagicMock()
    for m in ("select", "gte", "eq", "order", "limit"):
        getattr(q, m).return_value = q
    q.execute.return_value = MagicMock(data=data)
    return q


class TestJob(unittest.TestCase):
    def test_calls_single_db_function_with_30_days_and_min_5(self):
        sb = MagicMock()
        sb.rpc.return_value.execute.return_value = MagicMock(
            data={"marked_no_response": 3, "companies_with_stats": 2, "ran_at": "x"}
        )
        summary = job.run_response_rate_job(sb)
        sb.rpc.assert_called_once_with(
            "run_daily_response_rate_job", {"p_days": 30, "p_min_applications": 5}
        )
        self.assertEqual(summary["marked_no_response"], 3)
        # The backend never reads the applications table itself (no user_id leaves the DB).
        sb.table.assert_not_called()

    def test_failed_run_does_not_raise(self):
        sb = MagicMock()
        sb.rpc.side_effect = RuntimeError("db down")
        job._safe_run(sb)  # must not raise

    def test_scheduler_disabled_with_off(self):
        self.assertIsNone(job.start_response_rate_scheduler(MagicMock(), cron="off"))
        self.assertIsNone(job.start_response_rate_scheduler(MagicMock(), cron=""))


class TestApi(unittest.TestCase):
    def setUp(self):
        _sb.reset_mock()

    def test_list_returns_rates_without_user_data(self):
        q = _query_returning([ROW])
        _sb.table.return_value = q
        res = client.get("/api/companies/response-rates")
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertEqual(body["min_applications"], 5)
        c = body["companies"][0]
        self.assertEqual(c["company_name"], "Acme")
        self.assertEqual(c["response_rate_pct"], 25.0)
        self.assertNotIn("user_id", res.text)
        _sb.table.assert_called_with("companies")
        q.gte.assert_called_with("total_applications", 5)
        self.assertNotIn("user", q.select.call_args[0][0])

    def test_single_company_404_when_under_threshold(self):
        _sb.table.return_value = _query_returning([])
        res = client.get("/api/companies/co-2/response-rate")
        self.assertEqual(res.status_code, 404)

    def test_single_company_ok(self):
        _sb.table.return_value = _query_returning([ROW])
        res = client.get("/api/companies/co-1/response-rate")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["company"]["total_interviews"], 2)

    def test_db_error_returns_500(self):
        q = _query_returning([])
        q.execute.side_effect = RuntimeError("boom")
        _sb.table.return_value = q
        self.assertEqual(client.get("/api/companies/response-rates").status_code, 500)


if __name__ == "__main__":
    unittest.main(verbosity=2)
