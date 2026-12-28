"""
Unit tests for GET /api/jobs/{job_id} (S6 — job details + response stats).

Run (inside the backend container):
    docker exec -e PYTHONIOENCODING=utf-8 juniortech_backend python test_job_details.py

Supabase is replaced by a small in-memory fake that understands the query
methods this endpoint uses (select / eq / in_ / limit / execute), so the
tests exercise the real filtering logic in main.py.
"""

import sys
import types
import unittest
from unittest.mock import MagicMock

# ---------------------------------------------------------------------------
# Stubs so main.py can be imported without real env vars / network
# ---------------------------------------------------------------------------
fake_supabase_mod = types.ModuleType("supabase")
fake_client = MagicMock()
fake_client.postgrest = MagicMock()
fake_client.postgrest.session = MagicMock(spec=[])  # not httpx.Client => SSL patch skipped
fake_supabase_mod.create_client = MagicMock(return_value=fake_client)
fake_supabase_mod.Client = MagicMock
sys.modules.setdefault("supabase", fake_supabase_mod)

fake_dotenv = types.ModuleType("dotenv")
fake_dotenv.load_dotenv = lambda: None
sys.modules.setdefault("dotenv", fake_dotenv)

import os
os.environ.setdefault("SUPABASE_URL", "https://fake.supabase.co")
os.environ.setdefault("SUPABASE_KEY", "fake-key")
os.environ.setdefault("JWT_SECRET", "test-secret")

import main as app_module
from fastapi.testclient import TestClient

client = TestClient(app_module.app, raise_server_exceptions=False)


# ---------------------------------------------------------------------------
# In-memory fake Supabase
# ---------------------------------------------------------------------------
class _Result:
    def __init__(self, data):
        self.data = data
        self.count = len(data)


class _Query:
    def __init__(self, db, table):
        self.db, self.table, self.filters, self._limit = db, table, [], None
        self._order = None

    def select(self, *_a, **_k):
        return self

    def eq(self, col, val):
        self.filters.append(lambda r: r.get(col) == val)
        return self

    def in_(self, col, vals):
        vals = set(vals)
        self.filters.append(lambda r: r.get(col) in vals)
        return self

    def limit(self, n):
        self._limit = n
        return self

    def order(self, col, desc=False):
        self._order = (col, desc)
        return self

    def execute(self):
        rows = [dict(r) for r in self.db.tables.get(self.table, [])
                if all(f(r) for f in self.filters)]
        if self.table == "jobs":  # emulate the companies(name) embed
            for r in rows:
                co = next((c for c in self.db.tables["companies"]
                           if c["id"] == r.get("company_id")), None)
                r["companies"] = {"name": co["name"]} if co else None
        if self._order:
            col, desc = self._order
            rows.sort(key=lambda r: r.get(col) or "", reverse=desc)
        if self._limit is not None:
            rows = rows[: self._limit]
        return _Result(rows)


class FakeSupabase:
    def __init__(self):
        self.tables = {"users": [], "jobs": [], "companies": [], "applications": []}

    def table(self, name):
        return _Query(self, name)


# ---------------------------------------------------------------------------
# Test data helpers
# ---------------------------------------------------------------------------
JOB_ID      = "11111111-1111-1111-1111-111111111111"
COMPANY_ID  = "22222222-2222-2222-2222-222222222222"
OTHER_CO_ID = "33333333-3333-3333-3333-333333333333"
JUNIOR_ID   = "aaaaaaaa-0000-0000-0000-000000000001"
MANAGER_ID  = "aaaaaaaa-0000-0000-0000-000000000002"

JOB_ROW = {
    "id": JOB_ID,
    "company_id": COMPANY_ID,
    "title": "Junior Backend Developer",
    "description": "פיתוח שירותי API ב-Python",
    "requirements": "Python, SQL, Git",
    "location": "תל אביב",
    "domain": "backend",
    "scope": "full_time",
    "apply_url": "https://example.com/apply/123",
    "published_at": "2026-12-20T08:00:00+00:00",
    "is_active": True,
}


def _uid(n: int) -> str:
    return f"bbbbbbbb-0000-0000-0000-{n:012d}"


def _headers(user_id=JUNIOR_ID, role="junior"):
    return {"Authorization": f"Bearer {app_module.create_access_token(user_id, role)}"}


class JobDetailsTestBase(unittest.TestCase):
    def setUp(self):
        self.db = FakeSupabase()
        self.db.tables["users"] = [
            {"id": JUNIOR_ID,  "role": "junior",          "allow_anonymous_data": True},
            {"id": MANAGER_ID, "role": "content_manager", "allow_anonymous_data": False},
        ]
        self.db.tables["companies"] = [
            {"id": COMPANY_ID,  "name": "Acme Tech"},
            {"id": OTHER_CO_ID, "name": "Other Co"},
        ]
        self.db.tables["jobs"] = [dict(JOB_ROW)]
        self._orig = app_module.supabase
        app_module.supabase = self.db

    def tearDown(self):
        app_module.supabase = self._orig

    def add_applicant(self, n, status="sent", consent=True, company_id=COMPANY_ID):
        uid = _uid(n)
        if not any(u["id"] == uid for u in self.db.tables["users"]):
            self.db.tables["users"].append(
                {"id": uid, "role": "junior", "allow_anonymous_data": consent})
        self.db.tables["applications"].append(
            {"id": f"app-{len(self.db.tables['applications'])}", "user_id": uid,
             "company_id": company_id, "status": status})
        return uid

    def get(self, job_id=JOB_ID, **kw):
        return client.get(f"/api/jobs/{job_id}", headers=_headers(**kw))


# ---------------------------------------------------------------------------
# Criterion 1 — job details fields
# ---------------------------------------------------------------------------
class TestJobDetailsFields(JobDetailsTestBase):
    def test_returns_all_s6_fields(self):
        res = self.get()
        self.assertEqual(res.status_code, 200, res.text)
        job = res.json()["job"]
        self.assertEqual(job["company_name"], "Acme Tech")
        self.assertEqual(job["title"], JOB_ROW["title"])
        self.assertEqual(job["description"], JOB_ROW["description"])
        self.assertEqual(job["requirements"], JOB_ROW["requirements"])
        self.assertEqual(job["location"], JOB_ROW["location"])
        self.assertEqual(job["scope"], "full_time")
        self.assertEqual(job["published_at"], JOB_ROW["published_at"])
        self.assertEqual(job["apply_url"], JOB_ROW["apply_url"])
        self.assertNotIn("companies", job)

    def test_unknown_job_returns_404(self):
        res = self.get(job_id="99999999-9999-9999-9999-999999999999")
        self.assertEqual(res.status_code, 404)

    def test_non_uuid_job_id_returns_404_not_500(self):
        res = self.get(job_id="1")
        self.assertEqual(res.status_code, 404)

    def test_fixed_job_routes_still_win(self):
        # /api/jobs/categories and /api/jobs/preview must not be captured by {job_id}
        self.assertEqual(client.get("/api/jobs/categories").status_code, 200)
        self.assertEqual(client.get("/api/jobs/summarize").status_code, 405)


# ---------------------------------------------------------------------------
# Server-side authorization (logged-in junior or content manager)
# ---------------------------------------------------------------------------
class TestAuthorization(JobDetailsTestBase):
    def test_no_token_401(self):
        self.assertEqual(client.get(f"/api/jobs/{JOB_ID}").status_code, 401)

    def test_bad_token_401(self):
        res = client.get(f"/api/jobs/{JOB_ID}", headers={"Authorization": "Bearer nope"})
        self.assertEqual(res.status_code, 401)

    def test_junior_200(self):
        self.assertEqual(self.get().status_code, 200)

    def test_content_manager_200(self):
        res = self.get(user_id=MANAGER_ID, role="content_manager")
        self.assertEqual(res.status_code, 200, res.text)
        self.assertIn("response_stats", res.json())

    def test_unknown_role_403(self):
        self.db.tables["users"].append(
            {"id": _uid(500), "role": "guest", "allow_anonymous_data": False})
        self.assertEqual(self.get(user_id=_uid(500)).status_code, 403)

    def test_role_is_read_from_db_not_token(self):
        # A token that claims "junior" for a user whose DB role is not allowed is refused
        self.db.tables["users"].append(
            {"id": _uid(501), "role": "guest", "allow_anonymous_data": False})
        self.assertEqual(self.get(user_id=_uid(501), role="junior").status_code, 403)

    def test_deleted_user_401(self):
        self.assertEqual(self.get(user_id=_uid(999)).status_code, 401)


# ---------------------------------------------------------------------------
# Criteria 3 + 4 — response stats and the 5-applicant threshold
# ---------------------------------------------------------------------------
class TestResponseStats(JobDetailsTestBase):
    def stats(self):
        res = self.get()
        self.assertEqual(res.status_code, 200, res.text)
        return res.json()["response_stats"]

    def test_no_applications_not_enough_data(self):
        s = self.stats()
        self.assertFalse(s["enough_data"])
        self.assertNotIn("applicants", s)

    def test_exactly_4_applicants_not_enough_data(self):
        for n in range(4):
            self.add_applicant(n, status="interview")
        s = self.stats()
        self.assertFalse(s["enough_data"])
        self.assertNotIn("applicants", s)   # numbers are hidden below the threshold
        self.assertNotIn("interviewed", s)

    def test_exactly_5_applicants_shows_stats(self):
        for n in range(3):
            self.add_applicant(n, status="sent")
        self.add_applicant(3, status="interview")
        self.add_applicant(4, status="rejected")
        s = self.stats()
        self.assertTrue(s["enough_data"])
        self.assertEqual(s["applicants"], 5)
        self.assertEqual(s["interviewed"], 1)

    def test_example_12_applicants_3_interviewed(self):
        statuses = ["interview", "offer", "interview"] + ["sent"] * 5 + ["rejected"] * 2 + ["no_response"] * 2
        for n, st in enumerate(statuses):
            self.add_applicant(n, status=st)
        s = self.stats()
        self.assertEqual((s["applicants"], s["interviewed"]), (12, 3))

    def test_offer_counts_as_interviewed(self):
        for n in range(5):
            self.add_applicant(n, status="offer" if n == 0 else "sent")
        self.assertEqual(self.stats()["interviewed"], 1)

    def test_same_user_counted_once(self):
        # 4 distinct users, one of them applied 3 times => still 4 => not enough
        for n in range(4):
            self.add_applicant(n)
        self.add_applicant(0, status="interview")
        self.add_applicant(0, status="interview")
        self.assertFalse(self.stats()["enough_data"])
        # 5th distinct user => 5 applicants, user 0 counted once as interviewed
        self.add_applicant(4)
        s = self.stats()
        self.assertEqual((s["applicants"], s["interviewed"]), (5, 1))

    def test_users_without_consent_are_excluded(self):
        for n in range(4):
            self.add_applicant(n)
        self.add_applicant(10, status="interview", consent=False)
        s = self.stats()
        self.assertFalse(s["enough_data"])
        self.add_applicant(11, consent=True)
        s = self.stats()
        self.assertEqual((s["applicants"], s["interviewed"]), (5, 0))

    def test_other_company_applications_ignored(self):
        for n in range(4):
            self.add_applicant(n)
        for n in range(20, 30):
            self.add_applicant(n, status="interview", company_id=OTHER_CO_ID)
        self.assertFalse(self.stats()["enough_data"])

    def test_response_contains_no_user_identifiers(self):
        ids = [self.add_applicant(n, status="interview") for n in range(6)]
        body = self.get().text
        for uid in ids + [JUNIOR_ID]:
            self.assertNotIn(uid, body)
        self.assertEqual(set(self.stats().keys()),
                         {"enough_data", "min_required", "applicants", "interviewed"})


# ---------------------------------------------------------------------------
# GET /api/jobs — jobs board list (real jobs from the DB)
# ---------------------------------------------------------------------------
class TestJobsList(JobDetailsTestBase):
    def setUp(self):
        super().setUp()
        self.db.tables["jobs"] += [
            dict(JOB_ROW, id="44444444-4444-4444-4444-444444444444", title="Newer job",
                 company_id=OTHER_CO_ID, published_at="2026-12-25T08:00:00+00:00"),
            dict(JOB_ROW, id="55555555-5555-5555-5555-555555555555", title="Inactive job",
                 is_active=False, published_at="2026-12-27T08:00:00+00:00"),
        ]

    def list(self, **kw):
        return client.get("/api/jobs", headers=_headers(**kw))

    def test_returns_only_active_jobs_newest_first(self):
        res = self.list()
        self.assertEqual(res.status_code, 200, res.text)
        titles = [j["title"] for j in res.json()["jobs"]]
        self.assertEqual(titles, ["Newer job", JOB_ROW["title"]])

    def test_each_job_has_id_and_company_name(self):
        jobs = self.list().json()["jobs"]
        by_id = {j["id"]: j for j in jobs}
        self.assertEqual(by_id[JOB_ID]["company_name"], "Acme Tech")
        self.assertEqual(by_id["44444444-4444-4444-4444-444444444444"]["company_name"], "Other Co")
        for j in jobs:
            self.assertNotIn("companies", j)
            for key in ("id", "title", "location", "domain", "scope", "published_at"):
                self.assertIn(key, j)

    def test_list_ids_open_in_details(self):
        # Every id from the board must open in S6 (the click-through)
        for j in self.list().json()["jobs"]:
            self.assertEqual(self.get(job_id=j["id"]).status_code, 200)

    def test_no_token_401(self):
        self.assertEqual(client.get("/api/jobs").status_code, 401)

    def test_unknown_role_403(self):
        self.db.tables["users"].append({"id": _uid(600), "role": "guest", "allow_anonymous_data": False})
        self.assertEqual(self.list(user_id=_uid(600)).status_code, 403)

    def test_empty_db_returns_empty_list(self):
        self.db.tables["jobs"] = []
        res = self.list()
        self.assertEqual((res.status_code, res.json()), (200, {"jobs": []}))


if __name__ == "__main__":
    unittest.main(verbosity=2)
