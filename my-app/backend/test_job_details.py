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
    def __init__(self, data, count=None):
        self.data = data
        self.count = len(data) if count is None else count


class _Query:
    def __init__(self, db, table):
        self.db, self.table, self.filters, self._limit = db, table, [], None
        self._order, self._range = [], None

    def select(self, *_columns, count=None):  # same arguments as postgrest 0.16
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
        self._order.append((col, desc))
        return self

    def range(self, start, end):
        self._range = (start, end)
        return self

    def ilike(self, col, pattern):
        text = pattern.strip("*").lower()
        self.filters.append(lambda r: text in (r.get(col) or "").lower())
        return self

    def execute(self):
        rows = [dict(r) for r in self.db.tables.get(self.table, [])
                if all(f(r) for f in self.filters)]
        if self.table == "jobs":  # emulate the companies(name) embed
            for r in rows:
                co = next((c for c in self.db.tables["companies"]
                           if c["id"] == r.get("company_id")), None)
                r["companies"] = dict(co) if co else None
        for col, desc in reversed(self._order):
            rows.sort(key=lambda r: r.get(col) or "", reverse=desc)
        if self._limit is not None:
            rows, total = rows[: self._limit], len(rows)
            return _Result(rows, total)
        total = len(rows)
        if self._range is not None:
            start, end = self._range
            if start and start >= total:  # what PostgREST answers past the end
                raise Exception("{'code': 'PGRST103', 'message': 'Requested range not satisfiable'}")
            rows = rows[start:end + 1]
        return _Result(rows, total)


class FakeSupabase:
    def __init__(self):
        self.tables = {"users": [], "jobs": [], "companies": [], "applications": []}
        self.accessed = []

    def table(self, name):
        self.accessed.append(name)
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
        app_module._board_cache.clear()
        app_module._viewer_cache.clear()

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
    """S6 shows the numbers the daily job stored on the companies row."""

    def set_stats(self, total, interviews, rate=None, company_id=COMPANY_ID):
        co = next(c for c in self.db.tables["companies"] if c["id"] == company_id)
        co.update({
            "total_applications": total,
            "total_interviews":   interviews,
            "response_rate":      rate,
            "stats_updated_at":   "2026-12-28T07:00:00+00:00" if total is not None else None,
        })

    def stats(self):
        res = self.get()
        self.assertEqual(res.status_code, 200, res.text)
        return res.json()["response_stats"]

    def test_job_not_run_yet_not_enough_data(self):
        s = self.stats()
        self.assertFalse(s["enough_data"])
        self.assertEqual(s["min_required"], 5)
        self.assertNotIn("applications", s)

    def test_under_threshold_hides_numbers(self):
        # The job stores NULL below 5; a stray low value must be hidden too.
        self.set_stats(4, 4, 100.0)
        s = self.stats()
        self.assertFalse(s["enough_data"])
        self.assertNotIn("applications", s)
        self.assertNotIn("interviewed", s)

    def test_exactly_5_shows_stats(self):
        self.set_stats(5, 1, 20.0)
        s = self.stats()
        self.assertTrue(s["enough_data"])
        self.assertEqual((s["applications"], s["interviewed"], s["response_rate_pct"]), (5, 1, 20.0))

    def test_example_12_applications_3_interviewed(self):
        self.set_stats(12, 3, 25.0)
        s = self.stats()
        self.assertEqual((s["applications"], s["interviewed"]), (12, 3))
        self.assertEqual(s["updated_at"], "2026-12-28T07:00:00+00:00")

    def test_other_company_stats_not_used(self):
        self.set_stats(30, 10, 33.33, company_id=OTHER_CO_ID)
        self.assertFalse(self.stats()["enough_data"])

    def test_never_reads_applications_or_other_users(self):
        # Even with applications in the DB, S6 only reads jobs (+ embedded company)
        # and the caller's own users row for the role check.
        for n in range(6):
            self.add_applicant(n, status="interview")
        self.set_stats(6, 6, 100.0)
        self.db.accessed.clear()
        self.stats()
        self.assertNotIn("applications", self.db.accessed)
        self.assertEqual(self.db.accessed.count("users"), 1)

    def test_response_contains_no_user_identifiers(self):
        ids = [self.add_applicant(n, status="interview") for n in range(6)]
        self.set_stats(6, 6, 100.0)
        body = self.get().text
        for uid in ids + [JUNIOR_ID]:
            self.assertNotIn(uid, body)
        self.assertEqual(set(self.stats().keys()),
                         {"enough_data", "min_required", "applications", "interviewed",
                          "response_rate_pct", "updated_at"})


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
        self.assertEqual((res.status_code, res.json()), (200, {
            "jobs": [],
            "pagination": {"page": 1, "page_size": 20, "total": 0, "total_pages": 0},
        }))


# ---------------------------------------------------------------------------
# Pagination — 20 rows per page at most
# ---------------------------------------------------------------------------
class TestJobsPagination(JobDetailsTestBase):
    def setUp(self):
        super().setUp()
        # Same published_at for all: the order must still be stable.
        self.db.tables["jobs"] = [
            dict(JOB_ROW, id=_uid(n), domain="qa" if n % 5 == 0 else "backend",
                 location="חיפה" if n % 9 == 0 else "תל אביב")
            for n in range(1, 46)
        ]

    def list(self, **params):
        return client.get("/api/jobs", params=params, headers=_headers())

    def test_pages_hold_20_and_cover_every_job_once(self):
        pages = [self.list(page=p).json() for p in (1, 2, 3)]
        self.assertEqual([len(p["jobs"]) for p in pages], [20, 20, 5])
        self.assertEqual(len({j["id"] for p in pages for j in p["jobs"]}), 45)
        self.assertEqual(pages[0]["pagination"],
                         {"page": 1, "page_size": 20, "total": 45, "total_pages": 3})

    def test_page_past_the_end_is_empty_with_the_real_total(self):
        body = self.list(page=9).json()
        self.assertEqual((body["jobs"], body["pagination"]["total"]), ([], 45))

    def test_more_than_20_or_bad_values_are_rejected(self):
        for params in ({"page_size": 21}, {"page": 0}, {"domain": "cooking"}, {"scope": "x"}):
            self.assertEqual(self.list(**params).status_code, 422, params)

    def test_filters_apply_before_paging(self):
        self.assertEqual(self.list(domain="qa").json()["pagination"]["total"], 9)
        self.assertEqual(self.list(domain="qa", location="חיפה").json()["pagination"]["total"], 1)

    def test_same_page_is_served_from_the_cache(self):
        self.list()
        self.db.accessed.clear()
        self.assertEqual(len(self.list().json()["jobs"]), 20)
        self.assertEqual(self.db.accessed, [])
        self.assertEqual(len(self.list(page=3).json()["jobs"]), 5)  # other page, other entry

    def test_cache_does_not_bypass_authorization(self):
        self.list()
        self.db.tables["users"].append({"id": _uid(600), "role": "guest"})
        for _ in range(2):
            res = client.get("/api/jobs", headers=_headers(user_id=_uid(600)))
            self.assertEqual(res.status_code, 403)
        self.assertEqual(client.get("/api/jobs").status_code, 401)


class TestSearchFilter(JobDetailsTestBase):
    def test_user_text_stays_inside_the_quotes(self):
        f = app_module._jobs_search_filter('a",is_active.eq.false,(b')
        self.assertTrue(f.startswith('title.ilike."*a\\",is\\\\_active.eq.false,(b*",description.ilike.'), f)

    def test_company_name_matches_become_ids(self):
        self.assertIn(f"company_id.in.({COMPANY_ID})", app_module._jobs_search_filter("acme"))

    def test_wildcards_typed_by_the_user_are_neutralised(self):
        self.assertEqual(app_module._contains_pattern("50%*a_b"), "*50__a\\_b*")


class TestApplicationsPagination(JobDetailsTestBase):
    def setUp(self):
        super().setUp()
        self.db.tables["applications"] = [
            {"id": _uid(n), "user_id": JUNIOR_ID, "job_title": f"Job {n}",
             "applied_at": "2026-12-01", "status": "interview" if n <= 3 else "sent"}
            for n in range(1, 26)
        ] + [{"id": _uid(99), "user_id": MANAGER_ID, "job_title": "Not mine",
              "applied_at": "2026-12-02", "status": "sent"}]

    def list(self, **params):
        return client.get("/api/applications", params=params, headers=_headers())

    def test_paged_and_only_my_own(self):
        pages = [self.list(page=p).json() for p in (1, 2)]
        self.assertEqual([len(p["applications"]) for p in pages], [20, 5])
        self.assertNotIn("Not mine", [a["job_title"] for p in pages for a in p["applications"]])
        self.assertEqual(pages[0]["pagination"]["total"], 25)

    def test_status_filter_and_limits(self):
        self.assertEqual(self.list(status="interview").json()["pagination"]["total"], 3)
        self.assertEqual(self.list(status="applied").status_code, 422)
        self.assertEqual(self.list(page_size=100).status_code, 422)
        self.assertEqual(client.get("/api/applications").status_code, 401)

    def test_summary_counts_all_pages(self):
        body = client.get("/api/applications/summary", headers=_headers()).json()
        self.assertEqual(body["total"], 25)
        self.assertEqual((body["by_status"]["sent"], body["by_status"]["interview"]), (22, 3))


if __name__ == "__main__":
    unittest.main(verbosity=2)
