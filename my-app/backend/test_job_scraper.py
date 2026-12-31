"""
Unit tests for the external job scraper (Task #84), offline.
Run:
    python test_job_scraper.py
"""
import sys
import types
import unittest
from unittest.mock import MagicMock

fake_supabase_mod = types.ModuleType("supabase")
fake_client = MagicMock()
fake_client.postgrest = MagicMock()
fake_client.postgrest.session = MagicMock(spec=[])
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
from services import job_scraper as scraper  # noqa: E402


class _Response:
    def __init__(self, status_code=200, payload=None):
        self.status_code = status_code
        self._payload = payload

    def json(self):
        if self._payload is None:
            raise ValueError("not json")
        return self._payload


class _Http:
    def __init__(self, response=None, error=None):
        self._response = response
        self._error = error

    def get(self, url):
        if self._error is not None:
            raise self._error
        return self._response


class FailingSource:
    name = "broken"
    url = "https://broken.invalid/api"

    def fetch(self, client):
        raise scraper.SourceUnavailable(self.name, "network error: connection refused")


class HealthySource:
    name = "healthy"
    url = "https://healthy.invalid/api"

    def __init__(self, jobs):
        self.jobs = jobs

    def fetch(self, client):
        return self.jobs


class _CompanyQuery:
    def __init__(self, existing):
        self.existing = existing
        self.ilike_args = None

    def select(self, *_):
        return self

    def ilike(self, column, pattern):
        self.ilike_args = (column, pattern)
        return self

    def limit(self, *_):
        return self

    def execute(self):
        return MagicMock(data=[{"id": "c-1"}] if self.existing else [])


class _InsertQuery:
    def __init__(self):
        self.payload = None

    def insert(self, payload):
        self.payload = payload
        return self

    def execute(self):
        return MagicMock(data=[{"id": "c-new"}])


class _UpsertQuery:
    def __init__(self):
        self.calls = []

    def upsert(self, rows, on_conflict=None, ignore_duplicates=False):
        self.calls.append({"rows": rows, "on_conflict": on_conflict,
                           "ignore_duplicates": ignore_duplicates})
        return self

    def execute(self):
        return MagicMock(data=self.calls[-1]["rows"])


class FakeSupabase:
    """Records jobs upserts; company lookups always hit then insert."""

    def __init__(self, existing_company=True):
        self.existing_company = existing_company
        self.tables = {}
        self.company_inserts = []
        self.company_queries = []

    def table(self, name):
        if name not in self.tables:
            if name == "companies":
                holder = self

                class _Companies:
                    def select(self, *_a, **_k):
                        q = _CompanyQuery(holder.existing_company)
                        holder.company_queries.append(q)
                        return q

                    def insert(self, payload):
                        iq = _InsertQuery()
                        iq.insert(payload)
                        holder.company_inserts.append(iq)
                        return iq

                self.tables[name] = _Companies()
            else:
                self.tables[name] = _UpsertQuery()
        return self.tables[name]

    @property
    def job_upserts(self):
        query = self.tables.get("jobs")
        return query.calls if query else []


def _job(title="Junior React Developer", company="Acme", url="https://x/1",
         description="Junior frontend role using React and TypeScript.",
         job_types=("full-time",), tags=("react",)):
    return scraper.ScrapedJob(
        title=title, company=company, location="Berlin", description=description,
        apply_url=url, job_types=list(job_types), tags=list(tags),
        published_at="2026-01-01T00:00:00+00:00",
    )


class TestClassification(unittest.TestCase):
    def test_domain_scope_and_experience(self):
        row_context = dict(
            title="Junior React Developer", tags=["react"], description="React + TypeScript")
        self.assertEqual(scraper.classify_domain(**row_context), "frontend")
        self.assertEqual(
            scraper.classify_domain(title="Junior Python Backend Engineer"), "backend")
        self.assertEqual(
            scraper.classify_domain(title="DevOps Engineer", tags=["kubernetes"]), "devops")
        self.assertEqual(scraper.classify_domain(title="Office Manager"), "other")

    def test_scope(self):
        self.assertEqual(scraper.classify_scope(["part-time"]), "part_time")
        self.assertEqual(scraper.classify_scope(["internship"]), "internship")
        self.assertEqual(scraper.classify_scope([], "Freelance project"), "contract")
        self.assertEqual(scraper.classify_scope([]), "full_time")

    def test_experience(self):
        self.assertEqual(scraper.classify_experience("Junior Developer"), "junior")
        self.assertEqual(scraper.classify_experience("Internship position"), "intern")
        self.assertEqual(scraper.classify_experience("Senior Staff Engineer"), "senior")
        self.assertEqual(scraper.classify_experience("Developer"), "other")

    def test_technologies(self):
        techs = scraper.classify_technologies(
            "Full Stack Developer", ["node.js", "react"],
            "Work with Python and Docker daily.")
        self.assertIn("react", techs)
        self.assertIn("python", techs)
        self.assertIn("docker", techs)
        self.assertNotIn("kafka", techs)


class TestScraperRun(unittest.TestCase):
    def test_unavailable_source_does_not_stop_healthy_one(self):
        sb = FakeSupabase()
        healthy = HealthySource([_job()])
        summary = scraper.run_job_scraper(
            sb, sources=[FailingSource(), healthy], junior_only=True)
        self.assertEqual(summary["sources"]["broken"]["status"], "failed")
        self.assertIn("connection refused", summary["sources"]["broken"]["error"])
        self.assertEqual(summary["sources"]["healthy"]["status"], "ok")
        self.assertEqual(summary["inserted"], 1)
        self.assertEqual(len(sb.job_upserts), 1)

    def test_upsert_dedupes_on_source_url(self):
        sb = FakeSupabase()
        jobs = [_job(url="https://x/1"), _job(url="https://x/1"),
                _job(title="Junior Python Developer", url="https://x/2")]
        scraper.run_job_scraper(sb, sources=[HealthySource(jobs)], junior_only=True)
        upserted = sb.job_upserts[0]["rows"]
        self.assertEqual(len(upserted), 2)
        self.assertEqual({r["source_url"] for r in upserted}, {"https://x/1", "https://x/2"})

    def test_rows_are_classified_into_existing_fields(self):
        sb = FakeSupabase()
        scraper.run_job_scraper(
            sb, sources=[HealthySource([_job(job_types=["part-time"])])])
        row = sb.job_upserts[0]["rows"][0]
        self.assertEqual(row["domain"], "frontend")
        self.assertEqual(row["category"], "frontend")
        self.assertEqual(row["scope"], "part_time")
        self.assertEqual(row["experience_level"], "junior")
        self.assertIn("react", row["technologies"])
        self.assertEqual(row["source"], "healthy")
        self.assertEqual(row["company_id"], "c-1")
        self.assertTrue(row["is_active"])

    def test_company_created_when_missing(self):
        sb = FakeSupabase(existing_company=False)
        scraper.run_job_scraper(sb, sources=[HealthySource([_job()])])
        self.assertEqual(len(sb.company_inserts), 1)
        self.assertEqual(sb.company_inserts[0].payload, {"name": "Acme"})
        self.assertEqual(sb.job_upserts[0]["rows"][0]["company_id"], "c-new")

    def test_senior_jobs_skipped_when_junior_only(self):
        sb = FakeSupabase()
        jobs = [_job(title="Senior Staff Engineer", url="https://x/s"),
                _job(title="Junior Developer", url="https://x/j")]
        summary = scraper.run_job_scraper(sb, sources=[HealthySource(jobs)],
                                         junior_only=True)
        self.assertEqual(summary["sources"]["healthy"]["skipped_not_junior"], 1)
        self.assertEqual(len(sb.job_upserts[0]["rows"]), 1)

    def test_dry_run_writes_nothing(self):
        sb = FakeSupabase()
        summary = scraper.run_job_scraper(sb, sources=[HealthySource([_job()])],
                                          dry_run=True)
        self.assertTrue(summary["dry_run"])
        self.assertEqual(summary["inserted"], 0)
        self.assertEqual(sb.job_upserts, [])
        self.assertEqual(sb.company_inserts, [])

    def test_http_source_maps_network_and_structure_errors(self):
        source = scraper.ArbeitnowSource()
        with self.assertRaises(scraper.SourceUnavailable):
            source.fetch(_Http(error=scraper.httpx.ConnectError("connection refused")))
        with self.assertRaises(scraper.SourceUnavailable):
            source.fetch(_Http(error=scraper.httpx.ReadTimeout("timed out")))
        with self.assertRaises(scraper.SourceUnavailable):
            source.fetch(_Http(response=_Response(status_code=403, payload={})))
        with self.assertRaises(scraper.SourceUnavailable):
            source.fetch(_Http(response=_Response(status_code=200, payload={"data": "oops"})))

    def test_arbeitnow_payload_is_normalized(self):
        source = scraper.ArbeitnowSource()
        payload = {"data": [{
            "title": "Junior Frontend Developer",
            "company_name": "Acme",
            "location": "Berlin",
            "description": "<p>React <b>role</b></p>",
            "url": "https://x/1",
            "job_types": ["full-time"],
            "tags": ["react"],
            "created_at": 1767225600,
        }]}
        jobs = source.fetch(_Http(response=_Response(payload=payload)))
        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0].description, "React role")
        self.assertTrue(jobs[0].published_at.startswith("2026-01-01"))

    def test_scheduler_disabled_with_off(self):
        self.assertIsNone(scraper.start_job_scraper_scheduler(MagicMock(), cron="off"))
        self.assertIsNone(scraper.start_job_scraper_scheduler(MagicMock(), cron=""))

    def test_failed_run_does_not_raise(self):
        previous = os.environ.get("JOB_SCRAPE_SOURCES")
        os.environ["JOB_SCRAPE_SOURCES"] = "unknown-source"
        try:
            scraper._safe_run(MagicMock())  # must not raise
        finally:
            if previous is None:
                del os.environ["JOB_SCRAPE_SOURCES"]
            else:
                os.environ["JOB_SCRAPE_SOURCES"] = previous


class TestSchedulerWiring(unittest.TestCase):
    def test_startup_starts_both_schedulers(self):
        app_module.start_response_rate_scheduler = MagicMock(name="rr_start")
        app_module.stop_response_rate_scheduler = MagicMock(name="rr_stop")
        app_module.start_job_scraper_scheduler = MagicMock(name="js_start")
        app_module.stop_job_scraper_scheduler = MagicMock(name="js_stop")
        try:
            app_module._start_scheduled_jobs()
            app_module._stop_scheduled_jobs()
            app_module.start_response_rate_scheduler.assert_called_once()
            app_module.start_job_scraper_scheduler.assert_called_once()
            app_module.stop_response_rate_scheduler.assert_called_once()
            app_module.stop_job_scraper_scheduler.assert_called_once()
        finally:
            import importlib
            importlib.reload(app_module)


if __name__ == "__main__":
    unittest.main(verbosity=2)
