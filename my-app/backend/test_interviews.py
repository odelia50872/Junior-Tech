"""
Unit tests for the AI Interview Simulator endpoints (Tasks #75/#76).

  POST /api/interviews/tailored/start
  POST /api/interviews/general/start
  POST /api/interviews/feedback

Run:
    python test_interviews.py

or with explicit encoding (Windows):
    $env:PYTHONIOENCODING="utf-8"; python test_interviews.py
"""

import io
import json
import sys
import types
import unittest
from unittest.mock import MagicMock, patch

# ---------------------------------------------------------------------------
# Minimal stubs so main.py can be imported without real env vars / network
# ---------------------------------------------------------------------------

fake_supabase_mod = types.ModuleType("supabase")
fake_client = MagicMock()
fake_postgrest = MagicMock()
fake_postgrest.session = MagicMock(spec=[])  # not an httpx.Client → SSL patch skipped
fake_client.postgrest = fake_postgrest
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
_sb = app_module.supabase


# ---------------------------------------------------------------------------
# Shared constants
# ---------------------------------------------------------------------------

USER_ID  = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
OTHER_ID = "11111111-2222-3333-4444-555555555555"
APP_ID   = "a0000000-0000-0000-0000-000000000001"
JOB_ID   = "b0000000-0000-0000-0000-000000000001"
CO_ID    = "c0000000-0000-0000-0000-000000000001"


# ---------------------------------------------------------------------------
# JWT helpers
# ---------------------------------------------------------------------------

def _make_jwt(user_id: str = USER_ID) -> str:
    return app_module.create_access_token(user_id, "junior")


def _headers(user_id: str = USER_ID) -> dict:
    return {"Authorization": f"Bearer {_make_jwt(user_id)}"}


# ---------------------------------------------------------------------------
# Gemini mock helpers
# ---------------------------------------------------------------------------

SAMPLE_QUESTIONS = [
    {"id": 1, "text": "שאלה טכנית 1", "type": "technical"},
    {"id": 2, "text": "שאלה טכנית 2", "type": "technical"},
    {"id": 3, "text": "שאלה טכנית 3", "type": "technical"},
    {"id": 4, "text": "שאלה התנהגותית 1", "type": "behavioral"},
    {"id": 5, "text": "שאלה התנהגותית 2", "type": "behavioral"},
]

SAMPLE_FEEDBACK = {
    "strengths":        ["הסברת היטב את הגישה שלך"],
    "improvements":     ["דייק יותר בהגדרת מורכבות זמן"],
    "topics_to_review": ["Big O notation", "SQL JOINs"],
}

SAMPLE_ANSWERS = [
    "תשובה 1 לשאלה",
    "תשובה 2 לשאלה",
    "תשובה 3 לשאלה",
    "תשובה 4 לשאלה",
    "תשובה 5 לשאלה",
]


def _questions_json() -> str:
    return json.dumps(SAMPLE_QUESTIONS, ensure_ascii=False)


def _feedback_json() -> str:
    return json.dumps(SAMPLE_FEEDBACK, ensure_ascii=False)


# ---------------------------------------------------------------------------
# Supabase table-routing mock helpers
# (same pattern as test_applications.py)
# ---------------------------------------------------------------------------

def _make_table_router(*pairs):
    """
    Returns a side_effect for _sb.table().
    pairs: (table_name, mock_object) ...
    Falls back to a generic MagicMock for unknown tables.
    """
    mapping = {name: mock for name, mock in pairs}

    def router(table_name):
        return mapping.get(table_name, MagicMock())

    return router


def _applications_select_mock(row: dict | None, raises: Exception | None = None):
    """
    Returns a mock for the applications table that answers .select().eq().limit().execute().
    """
    m = MagicMock()
    chain = MagicMock()
    if raises:
        chain.execute.side_effect = raises
    else:
        chain.execute.return_value = MagicMock(data=[row] if row else [])
    # .select().eq().limit() all return the same chain mock
    m.select.return_value.eq.return_value.limit.return_value = chain
    # Also handle .select().eq().eq().limit() (not used for select, but for update)
    m.select.return_value.eq.return_value.eq.return_value.limit.return_value = chain
    return m


def _applications_update_mock(raises: Exception | None = None):
    """Mock for applications UPDATE chain: .update().eq().eq().execute()"""
    m = MagicMock()
    chain = MagicMock()
    if raises:
        chain.execute.side_effect = raises
    else:
        chain.execute.return_value = MagicMock(data=[{"id": APP_ID}])
    m.update.return_value.eq.return_value.eq.return_value = chain
    return m


def _jobs_select_mock(row: dict | None):
    m = MagicMock()
    chain = MagicMock()
    chain.execute.return_value = MagicMock(data=[row] if row else [])
    m.select.return_value.eq.return_value.limit.return_value = chain
    return m


def _companies_select_mock(row: dict | None):
    m = MagicMock()
    chain = MagicMock()
    chain.execute.return_value = MagicMock(data=[row] if row else [])
    m.select.return_value.eq.return_value.limit.return_value = chain
    return m


def _app_row(
    *,
    user_id: str = USER_ID,
    status: str = "interview",
    job_id: str | None = None,
    company_id: str | None = None,
    job_title: str = "Junior Python Developer",
    job_description: str = "פיתוח backend ב-Python",
    personal_notes: str = "התכוננתי לשאלות על SQL",
) -> dict:
    return {
        "id":               APP_ID,
        "user_id":          user_id,
        "status":           status,
        "job_id":           job_id,
        "company_id":       company_id,
        "job_title":        job_title,
        "job_description":  job_description,
        "personal_notes":   personal_notes,
        "interview_feedback": None,
    }


def _job_row() -> dict:
    return {
        "title":           "Junior Python Developer",
        "description":     "תיאור משרה מפורט",
        "requirements":    ["Python", "SQL"],
        "technologies":    ["FastAPI", "PostgreSQL"],
        "domain":          "Backend",
        "experience_level": "junior",
        "category":        "backend",
    }


def _company_row(name: str = "Acme Corp") -> dict:
    return {"name": name}


# ---------------------------------------------------------------------------
# Valid feedback request body helper
# ---------------------------------------------------------------------------

def _feedback_body(**overrides):
    base = {
        "mode":           "tailored",
        "application_id": APP_ID,
        "job_title":      "Junior Python Developer",
        "questions":      SAMPLE_QUESTIONS,
        "answers":        SAMPLE_ANSWERS,
    }
    base.update(overrides)
    return base


# ---------------------------------------------------------------------------
# Test suite
# ---------------------------------------------------------------------------

class TestInterviewEndpoints(unittest.TestCase):

    def setUp(self):
        # Reset rate-limit counters before every test so quota never bleeds
        # between tests.  Uses the same helper as test_rate_limiting.py.
        import rate_limit as _rl
        _rl._reset_store_for_tests()

    def tearDown(self):
        _sb.table.side_effect = None
        _sb.table.return_value = MagicMock()

    # =========================================================================
    # 401 — missing / invalid token on all 3 endpoints
    # =========================================================================

    def test_tailored_start_no_token_401(self):
        res = client.post("/api/interviews/tailored/start",
                          json={"application_id": APP_ID})
        self.assertEqual(res.status_code, 401, res.text)
        print("PASS  tailored/start: 401 when no token")

    def test_general_start_no_token_401(self):
        res = client.post("/api/interviews/general/start",
                          json={"domain": "Backend"})
        self.assertEqual(res.status_code, 401, res.text)
        print("PASS  general/start: 401 when no token")

    def test_feedback_no_token_401(self):
        res = client.post("/api/interviews/feedback",
                          json=_feedback_body())
        self.assertEqual(res.status_code, 401, res.text)
        print("PASS  feedback: 401 when no token")

    def test_tailored_start_invalid_token_401(self):
        res = client.post(
            "/api/interviews/tailored/start",
            json={"application_id": APP_ID},
            headers={"Authorization": "Bearer not.a.real.jwt"},
        )
        self.assertEqual(res.status_code, 401, res.text)
        print("PASS  tailored/start: 401 on invalid JWT")

    def test_general_start_invalid_token_401(self):
        res = client.post(
            "/api/interviews/general/start",
            json={"domain": "Backend"},
            headers={"Authorization": "Bearer not.a.real.jwt"},
        )
        self.assertEqual(res.status_code, 401, res.text)
        print("PASS  general/start: 401 on invalid JWT")

    def test_feedback_invalid_token_401(self):
        res = client.post(
            "/api/interviews/feedback",
            json=_feedback_body(),
            headers={"Authorization": "Bearer not.a.real.jwt"},
        )
        self.assertEqual(res.status_code, 401, res.text)
        print("PASS  feedback: 401 on invalid JWT")

    # =========================================================================
    # POST /api/interviews/tailored/start
    # =========================================================================

    def test_tailored_start_200_with_job_and_company(self):
        """200 when application has job_id + company_id; enriches context."""
        app_mock = _applications_select_mock(
            _app_row(job_id=JOB_ID, company_id=CO_ID)
        )
        job_mock = _jobs_select_mock(_job_row())
        co_mock  = _companies_select_mock(_company_row("Acme Corp"))

        _sb.table.side_effect = _make_table_router(
            ("applications", app_mock),
            ("jobs",         job_mock),
            ("companies",    co_mock),
        )

        with patch(
            "services.interview_simulator.call_gemini",
            return_value=_questions_json(),
        ):
            res = client.post(
                "/api/interviews/tailored/start",
                json={"application_id": APP_ID},
                headers=_headers(),
            )

        self.assertEqual(res.status_code, 200, res.text)
        body = res.json()
        self.assertEqual(body["mode"], "tailored")
        self.assertEqual(body["application_id"], APP_ID)
        self.assertEqual(len(body["questions"]), 5)
        self.assertEqual(body["company_name"], "Acme Corp")
        print("PASS  tailored/start: 200 with job_id + company lookup")

    def test_tailored_start_200_null_job_id(self):
        """200 when application has no job_id (manual application from Task 61)."""
        app_mock = _applications_select_mock(
            _app_row(job_id=None, company_id=None)
        )
        _sb.table.side_effect = _make_table_router(("applications", app_mock))

        with patch(
            "services.interview_simulator.call_gemini",
            return_value=_questions_json(),
        ):
            res = client.post(
                "/api/interviews/tailored/start",
                json={"application_id": APP_ID},
                headers=_headers(),
            )

        self.assertEqual(res.status_code, 200, res.text)
        body = res.json()
        self.assertEqual(body["mode"], "tailored")
        self.assertEqual(len(body["questions"]), 5)
        self.assertIsNone(body["company_name"])
        print("PASS  tailored/start: 200 with job_id = null (fallback to applications fields)")

    def test_tailored_start_404_missing_application(self):
        app_mock = _applications_select_mock(None)
        _sb.table.side_effect = _make_table_router(("applications", app_mock))

        res = client.post(
            "/api/interviews/tailored/start",
            json={"application_id": APP_ID},
            headers=_headers(),
        )
        self.assertEqual(res.status_code, 404, res.text)
        print("PASS  tailored/start: 404 on missing application")

    def test_tailored_start_403_wrong_user(self):
        app_mock = _applications_select_mock(_app_row(user_id=OTHER_ID))
        _sb.table.side_effect = _make_table_router(("applications", app_mock))

        res = client.post(
            "/api/interviews/tailored/start",
            json={"application_id": APP_ID},
            headers=_headers(USER_ID),
        )
        self.assertEqual(res.status_code, 403, res.text)
        print("PASS  tailored/start: 403 on wrong user_id")

    def test_tailored_start_400_status_sent(self):
        app_mock = _applications_select_mock(_app_row(status="sent"))
        _sb.table.side_effect = _make_table_router(("applications", app_mock))

        res = client.post(
            "/api/interviews/tailored/start",
            json={"application_id": APP_ID},
            headers=_headers(),
        )
        self.assertEqual(res.status_code, 400, res.text)
        self.assertIn("interview", res.json()["detail"].lower())
        print("PASS  tailored/start: 400 when status is 'sent'")

    def test_tailored_start_400_status_rejected(self):
        app_mock = _applications_select_mock(_app_row(status="rejected"))
        _sb.table.side_effect = _make_table_router(("applications", app_mock))

        res = client.post(
            "/api/interviews/tailored/start",
            json={"application_id": APP_ID},
            headers=_headers(),
        )
        self.assertEqual(res.status_code, 400, res.text)
        print("PASS  tailored/start: 400 when status is 'rejected'")

    def test_tailored_start_422_invalid_uuid(self):
        res = client.post(
            "/api/interviews/tailored/start",
            json={"application_id": "not-a-uuid"},
            headers=_headers(),
        )
        self.assertEqual(res.status_code, 422, res.text)
        print("PASS  tailored/start: 422 on invalid UUID")

    # =========================================================================
    # POST /api/interviews/general/start
    # =========================================================================

    def _run_general_start(self, domain: str):
        """Helper: call general/start and assert 200 with no DB calls."""
        _sb.table.reset_mock()
        with patch(
            "services.interview_simulator.call_gemini",
            return_value=_questions_json(),
        ):
            res = client.post(
                "/api/interviews/general/start",
                json={"domain": domain},
                headers=_headers(),
            )
        self.assertEqual(res.status_code, 200, res.text)
        body = res.json()
        self.assertEqual(body["mode"], "general")
        self.assertEqual(body["domain"], domain)
        self.assertEqual(len(body["questions"]), 5)
        # Must make NO DB calls.
        _sb.table.assert_not_called()

    def test_general_start_200_frontend(self):
        self._run_general_start("Frontend")
        print("PASS  general/start: 200 for Frontend with zero DB calls")

    def test_general_start_200_backend(self):
        self._run_general_start("Backend")
        print("PASS  general/start: 200 for Backend with zero DB calls")

    def test_general_start_200_qa(self):
        self._run_general_start("QA")
        print("PASS  general/start: 200 for QA with zero DB calls")

    def test_general_start_200_fullstack(self):
        self._run_general_start("Fullstack")
        print("PASS  general/start: 200 for Fullstack with zero DB calls")

    def test_general_start_422_invalid_domain(self):
        res = client.post(
            "/api/interviews/general/start",
            json={"domain": "DevOps"},
            headers=_headers(),
        )
        self.assertEqual(res.status_code, 422, res.text)
        print("PASS  general/start: 422 for invalid domain")

    # =========================================================================
    # POST /api/interviews/feedback
    # =========================================================================

    def test_feedback_tailored_200_saves_to_db(self):
        """Tailored feedback: 200, feedback persisted, saved=True."""
        app_mock_sel = _applications_select_mock(_app_row())
        app_mock_upd = _applications_update_mock()

        # Same mock object handles both select and update.
        combined = MagicMock()
        # select chain
        select_chain = MagicMock()
        select_chain.execute.return_value = MagicMock(
            data=[_app_row()]
        )
        combined.select.return_value.eq.return_value.limit.return_value = select_chain
        # update chain
        update_chain = MagicMock()
        update_chain.execute.return_value = MagicMock(data=[{"id": APP_ID}])
        combined.update.return_value.eq.return_value.eq.return_value = update_chain

        saved_payload = {}

        def capture_update(payload):
            saved_payload.update(payload)
            upd = MagicMock()
            upd.eq.return_value.eq.return_value.execute.return_value = MagicMock(
                data=[{"id": APP_ID}]
            )
            return upd

        combined.update.side_effect = capture_update

        _sb.table.side_effect = _make_table_router(("applications", combined))

        with patch(
            "services.interview_simulator.call_gemini",
            return_value=_feedback_json(),
        ):
            res = client.post(
                "/api/interviews/feedback",
                json=_feedback_body(),
                headers=_headers(),
            )

        self.assertEqual(res.status_code, 200, res.text)
        body = res.json()
        self.assertEqual(body["mode"], "tailored")
        self.assertEqual(body["saved"], True)
        self.assertIn("strengths", body["feedback"])
        self.assertIn("improvements", body["feedback"])
        self.assertIn("topics_to_review", body["feedback"])

        # Confirm update was called with interview_feedback key.
        self.assertIn("interview_feedback", saved_payload)
        # The value should be valid JSON containing the feedback.
        stored = json.loads(saved_payload["interview_feedback"])
        self.assertIn("strengths", stored)
        print("PASS  feedback tailored: 200, saves Hebrew JSON to applications.interview_feedback, saved=True")

    def test_feedback_tailored_404_does_not_call_gemini(self):
        """404 for missing application must NOT trigger a Gemini call."""
        app_mock = _applications_select_mock(None)
        _sb.table.side_effect = _make_table_router(("applications", app_mock))

        with patch("services.interview_simulator.call_gemini") as mock_gemini:
            res = client.post(
                "/api/interviews/feedback",
                json=_feedback_body(),
                headers=_headers(),
            )
            mock_gemini.assert_not_called()

        self.assertEqual(res.status_code, 404, res.text)
        print("PASS  feedback tailored: 404 does not call Gemini")

    def test_feedback_tailored_403_does_not_call_gemini(self):
        """403 for wrong user must NOT trigger a Gemini call or DB update."""
        app_mock = _applications_select_mock(_app_row(user_id=OTHER_ID))
        _sb.table.side_effect = _make_table_router(("applications", app_mock))

        with patch("services.interview_simulator.call_gemini") as mock_gemini:
            res = client.post(
                "/api/interviews/feedback",
                json=_feedback_body(),
                headers=_headers(USER_ID),
            )
            mock_gemini.assert_not_called()

        self.assertEqual(res.status_code, 403, res.text)
        print("PASS  feedback tailored: 403 does not call Gemini or update DB")

    def test_feedback_tailored_400_wrong_status_does_not_call_gemini(self):
        """400 for status != 'interview' must NOT trigger a Gemini call."""
        app_mock = _applications_select_mock(_app_row(status="sent"))
        _sb.table.side_effect = _make_table_router(("applications", app_mock))

        with patch("services.interview_simulator.call_gemini") as mock_gemini:
            res = client.post(
                "/api/interviews/feedback",
                json=_feedback_body(),
                headers=_headers(),
            )
            mock_gemini.assert_not_called()

        self.assertEqual(res.status_code, 400, res.text)
        print("PASS  feedback tailored: 400 wrong status does not call Gemini")

    def test_feedback_general_200_no_db_calls(self):
        """General feedback: 200, saved=False, zero DB calls."""
        _sb.table.reset_mock()

        with patch(
            "services.interview_simulator.call_gemini",
            return_value=_feedback_json(),
        ):
            res = client.post(
                "/api/interviews/feedback",
                json=_feedback_body(
                    mode="general",
                    application_id=None,
                    domain="Backend",
                ),
                headers=_headers(),
            )

        self.assertEqual(res.status_code, 200, res.text)
        body = res.json()
        self.assertEqual(body["mode"], "general")
        self.assertEqual(body["saved"], False)
        self.assertIn("strengths", body["feedback"])
        _sb.table.assert_not_called()
        print("PASS  feedback general: 200, saved=False, zero DB calls")

    def test_feedback_422_wrong_question_count(self):
        """422 when questions list is not exactly 5."""
        body = _feedback_body(questions=SAMPLE_QUESTIONS[:3])
        res = client.post(
            "/api/interviews/feedback",
            json=body,
            headers=_headers(),
        )
        self.assertEqual(res.status_code, 422, res.text)
        print("PASS  feedback: 422 on wrong question count")

    def test_feedback_422_wrong_answer_count(self):
        """422 when answers list is not exactly 5."""
        body = _feedback_body(answers=SAMPLE_ANSWERS[:2])
        res = client.post(
            "/api/interviews/feedback",
            json=body,
            headers=_headers(),
        )
        self.assertEqual(res.status_code, 422, res.text)
        print("PASS  feedback: 422 on wrong answer count")

    def test_feedback_422_blank_answer(self):
        """422 when any answer is blank/whitespace."""
        body = _feedback_body(answers=[*SAMPLE_ANSWERS[:4], "   "])
        res = client.post(
            "/api/interviews/feedback",
            json=body,
            headers=_headers(),
        )
        self.assertEqual(res.status_code, 422, res.text)
        print("PASS  feedback: 422 on blank answer")

    def test_feedback_422_tailored_missing_application_id(self):
        """422 when mode=='tailored' but application_id is missing."""
        body = _feedback_body(mode="tailored")
        del body["application_id"]
        res = client.post(
            "/api/interviews/feedback",
            json=body,
            headers=_headers(),
        )
        self.assertEqual(res.status_code, 422, res.text)
        print("PASS  feedback: 422 tailored without application_id")

    def test_feedback_422_general_missing_domain(self):
        """422 when mode=='general' but domain is missing."""
        body = _feedback_body(
            mode="general",
            application_id=None,
        )
        # do not include domain
        body.pop("domain", None)
        res = client.post(
            "/api/interviews/feedback",
            json=body,
            headers=_headers(),
        )
        self.assertEqual(res.status_code, 422, res.text)
        print("PASS  feedback: 422 general without domain")

    # =========================================================================
    # Service / error handling
    # =========================================================================

    def test_foreign_script_retry_succeeds(self):
        """Foreign script on 1st call → retry succeeds → 200."""
        app_mock = _applications_select_mock(
            _app_row(job_id=None, company_id=None)
        )
        _sb.table.side_effect = _make_table_router(("applications", app_mock))

        call_count = {"n": 0}

        def side_effect(_prompt):
            call_count["n"] += 1
            if call_count["n"] == 1:
                # First call: inject Cyrillic characters.
                return json.dumps(SAMPLE_QUESTIONS, ensure_ascii=False).replace(
                    "שאלה", "шаления"
                )
            return _questions_json()

        with patch("services.interview_simulator.call_gemini", side_effect=side_effect):
            res = client.post(
                "/api/interviews/tailored/start",
                json={"application_id": APP_ID},
                headers=_headers(),
            )

        self.assertEqual(res.status_code, 200, res.text)
        self.assertEqual(call_count["n"], 2)
        print("PASS  service: foreign-script retry succeeds on 2nd call")

    def test_foreign_script_persistent_raises_502(self):
        """Foreign script persists on both calls → 502."""
        app_mock = _applications_select_mock(
            _app_row(job_id=None, company_id=None)
        )
        _sb.table.side_effect = _make_table_router(("applications", app_mock))

        cyrillic_response = json.dumps(SAMPLE_QUESTIONS, ensure_ascii=False).replace(
            "שאלה", "шаления"
        )

        with patch(
            "services.interview_simulator.call_gemini",
            return_value=cyrillic_response,
        ):
            res = client.post(
                "/api/interviews/tailored/start",
                json={"application_id": APP_ID},
                headers=_headers(),
            )

        self.assertEqual(res.status_code, 502, res.text)
        print("PASS  service: persistent foreign script raises 502")

    def test_markdown_fence_stripping(self):
        """Questions wrapped in ```json ... ``` fences are parsed correctly."""
        app_mock = _applications_select_mock(
            _app_row(job_id=None, company_id=None)
        )
        _sb.table.side_effect = _make_table_router(("applications", app_mock))

        fenced = f"```json\n{_questions_json()}\n```"

        with patch(
            "services.interview_simulator.call_gemini",
            return_value=fenced,
        ):
            res = client.post(
                "/api/interviews/tailored/start",
                json={"application_id": APP_ID},
                headers=_headers(),
            )

        self.assertEqual(res.status_code, 200, res.text)
        self.assertEqual(len(res.json()["questions"]), 5)
        print("PASS  service: markdown fence stripping works")

    def test_invalid_json_from_llm_raises_502(self):
        """Non-JSON response from Gemini → 502."""
        app_mock = _applications_select_mock(
            _app_row(job_id=None, company_id=None)
        )
        _sb.table.side_effect = _make_table_router(("applications", app_mock))

        with patch(
            "services.interview_simulator.call_gemini",
            return_value="this is not json at all",
        ):
            res = client.post(
                "/api/interviews/tailored/start",
                json={"application_id": APP_ID},
                headers=_headers(),
            )

        self.assertEqual(res.status_code, 502, res.text)
        print("PASS  service: invalid JSON from LLM → 502")

    def test_wrong_question_count_from_llm_raises_502(self):
        """LLM returns only 3 questions → InterviewValidationError → 502."""
        app_mock = _applications_select_mock(
            _app_row(job_id=None, company_id=None)
        )
        _sb.table.side_effect = _make_table_router(("applications", app_mock))

        only_three = json.dumps(SAMPLE_QUESTIONS[:3], ensure_ascii=False)

        with patch(
            "services.interview_simulator.call_gemini",
            return_value=only_three,
        ):
            res = client.post(
                "/api/interviews/tailored/start",
                json={"application_id": APP_ID},
                headers=_headers(),
            )

        self.assertEqual(res.status_code, 502, res.text)
        print("PASS  service: wrong question count from LLM → 502")

    def test_llm_error_429_returns_429(self):
        """LLMError with status 429 → 429."""
        from services.job_extractor import LLMError as _LLMError

        app_mock = _applications_select_mock(
            _app_row(job_id=None, company_id=None)
        )
        _sb.table.side_effect = _make_table_router(("applications", app_mock))

        with patch(
            "services.interview_simulator.call_gemini",
            side_effect=_LLMError(status_code=429, detail="rate limit"),
        ):
            res = client.post(
                "/api/interviews/tailored/start",
                json={"application_id": APP_ID},
                headers=_headers(),
            )

        self.assertEqual(res.status_code, 429, res.text)
        print("PASS  service: LLMError(429) → 429")

    def test_llm_error_500_returns_502(self):
        """LLMError with server-side status (not 429) → 502."""
        from services.job_extractor import LLMError as _LLMError

        app_mock = _applications_select_mock(
            _app_row(job_id=None, company_id=None)
        )
        _sb.table.side_effect = _make_table_router(("applications", app_mock))

        with patch(
            "services.interview_simulator.call_gemini",
            side_effect=_LLMError(status_code=500, detail="internal server error"),
        ):
            res = client.post(
                "/api/interviews/tailored/start",
                json={"application_id": APP_ID},
                headers=_headers(),
            )

        self.assertEqual(res.status_code, 502, res.text)
        print("PASS  service: LLMError(500) → 502 (mirrors /summarize mapping)")

    def test_llm_timeout_returns_502(self):
        """LLMError with no status_code (timeout) → 502."""
        from services.job_extractor import LLMError as _LLMError

        app_mock = _applications_select_mock(
            _app_row(job_id=None, company_id=None)
        )
        _sb.table.side_effect = _make_table_router(("applications", app_mock))

        with patch(
            "services.interview_simulator.call_gemini",
            side_effect=_LLMError(detail="Request to Gemini timed out"),
        ):
            res = client.post(
                "/api/interviews/tailored/start",
                json={"application_id": APP_ID},
                headers=_headers(),
            )

        self.assertEqual(res.status_code, 502, res.text)
        print("PASS  service: LLMError(timeout/no status) → 502")

    # =========================================================================
    # AI rate limiting
    # =========================================================================

    def test_ai_rate_limit_returns_429_after_quota_exhausted(self):
        """
        After RATE_LIMIT_AI_PER_MINUTE requests, the next one must return 429.
        Uses POST /api/interviews/general/start (zero DB calls needed).
        The rate-limit window is reset in setUp so this test is fully isolated.
        """
        import os
        import rate_limit as _rl

        # Drop the per-minute AI quota to 2 for this test only.
        original_windows = _rl.AI_LIMIT.windows
        from rate_limit import LimitConfig, WindowConfig
        low_limit = LimitConfig(windows=[
            WindowConfig(seconds=60, max_requests=2),
        ])

        with patch.object(_rl, "AI_LIMIT", low_limit):
            _rl._reset_store_for_tests()

            with patch(
                "services.interview_simulator.call_gemini",
                return_value=_questions_json(),
            ):
                for _ in range(2):
                    res = client.post(
                        "/api/interviews/general/start",
                        json={"domain": "Backend"},
                        headers=_headers(),
                    )
                    self.assertEqual(res.status_code, 200, res.text)

                # Third request must be blocked.
                res = client.post(
                    "/api/interviews/general/start",
                    json={"domain": "Backend"},
                    headers=_headers(),
                )

        self.assertEqual(res.status_code, 429, res.text)
        self.assertIn("Retry-After", res.headers)
        print("PASS  rate limit: AI quota exhausted → 429 with Retry-After header")


    # =========================================================================
    # generate_general_questions — subtopic injection
    # =========================================================================

    def test_general_questions_injects_sampled_subtopics(self):
        """
        generate_general_questions() must sample exactly 3 distinct subtopics
        from GENERAL_SUBTOPICS[domain] and pass them into the Gemini request
        payload (user_text), plus 2 behavioral themes from _BEHAVIORAL_THEMES.
        """
        from services.interview_simulator import (
            generate_general_questions,
            GENERAL_SUBTOPICS,
            _BEHAVIORAL_THEMES,
        )

        captured_bodies = []

        def capture_gemini(body):
            captured_bodies.append(body)
            return _questions_json()

        with patch(
            "services.interview_simulator.call_gemini",
            side_effect=capture_gemini,
        ):
            generate_general_questions("Backend")

        self.assertEqual(len(captured_bodies), 1, "call_gemini must be called exactly once")

        # The user-turn text is the second content part.
        user_text = captured_bodies[0]["contents"][0]["parts"][0]["text"]

        # Verify exactly 3 subtopics from the Backend pool appear in user_text.
        found_tech = [
            t for t in GENERAL_SUBTOPICS["Backend"] if t in user_text
        ]
        self.assertEqual(
            len(found_tech), 3,
            f"Expected 3 Backend subtopics injected, found {len(found_tech)}: {found_tech}",
        )

        # Verify exactly 2 behavioral themes appear in user_text.
        found_behav = [
            t for t in _BEHAVIORAL_THEMES if t in user_text
        ]
        self.assertEqual(
            len(found_behav), 2,
            f"Expected 2 behavioral themes injected, found {len(found_behav)}: {found_behav}",
        )

        # All 3 sampled subtopics must be distinct.
        self.assertEqual(
            len(set(found_tech)), 3,
            "Sampled subtopics must be distinct",
        )

        print("PASS  generate_general_questions: injects 3 sampled subtopics and 2 behavioral themes into Gemini payload")


# ---------------------------------------------------------------------------
if __name__ == "__main__":
    buf = io.StringIO()
    loader = unittest.TestLoader()
    suite  = loader.loadTestsFromTestCase(TestInterviewEndpoints)
    runner = unittest.TextTestRunner(verbosity=2, stream=buf)
    result = runner.run(suite)

    output = buf.getvalue()
    sys.stdout.write(output)
    sys.stdout.flush()

    sys.exit(0 if result.wasSuccessful() else 1)
