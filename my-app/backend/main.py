from fastapi import FastAPI, HTTPException, Depends, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse, Response
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from rate_limit import ai_rate_limit, api_rate_limit
from dotenv import load_dotenv
from supabase import create_client, Client
from pydantic import BaseModel, EmailStr, HttpUrl, field_validator, model_validator
from passlib.context import CryptContext
from jose import jwt, JWTError
from datetime import datetime, timedelta, timezone
from concurrent.futures import ThreadPoolExecutor
from typing import Optional, Literal, get_args
import os
import json
import threading
import time
import uuid

import anyio.to_thread

from services.job_extractor import (
    extract_job_details,
    JobDetails,
    ExtractionError,
    ScrapingError,
    InsufficientContentError,
    LLMError,
    ParseError,
    ValidationError,
)
from services.job_scraper import (
    start_job_scraper_scheduler,
    stop_job_scraper_scheduler,
)
from services.response_rate_job import (
    MIN_APPLICATIONS_FOR_STATS,
    start_response_rate_scheduler,
    stop_response_rate_scheduler,
)
from services.interview_simulator import (
    generate_tailored_questions,
    generate_general_questions,
    generate_interview_feedback,
    InterviewQuestion,
    InterviewFeedback,
    InterviewParseError,
    InterviewValidationError,
    ALLOWED_DOMAINS,
)

load_dotenv()

app = FastAPI(title="JuniorTech API")

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:3000", "http://localhost:8001"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Supabase client
# The backend always uses the service-role key so it can bypass RLS and
# INSERT / SELECT on protected tables (users, jobs, etc.).
# The anon key is for the browser client only (via VITE_SUPABASE_ANON_KEY).
SUPABASE_URL: str = os.getenv("SUPABASE_URL", "")
SUPABASE_KEY: str = os.getenv("SUPABASE_SERVICE_ROLE_KEY") or os.getenv("SUPABASE_KEY", "")

supabase: Client = create_client(SUPABASE_URL, SUPABASE_KEY)

# How many requests are served at the same time. An endpoint spends almost all
# of its time waiting for Supabase (~290 ms per call), so the defaults (40
# worker threads) make requests queue long before the CPU or the database is
# busy. See loadtest/.
API_CONCURRENCY = int(os.getenv("API_CONCURRENCY", "100"))

import httpx


class _PerThreadTransport(httpx.BaseTransport):
    """
    Gives every worker thread its own kept-alive connection to Supabase.

    One connection pool shared by all threads scans all of its connections
    under a lock on every request, so with hundreds of threads the API spent
    its time in the pool (15 s responses in the load test) and not on work.
    """

    def __init__(self):
        self._local = threading.local()

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        transport = getattr(self._local, "transport", None)
        if transport is None:
            # verify=False: fix SSL for NetFree / corporate proxy
            transport = self._local.transport = httpx.HTTPTransport(
                verify=False,
                limits=httpx.Limits(max_connections=2, max_keepalive_connections=1,
                                    keepalive_expiry=60),
            )
        return transport.handle_request(request)


if SUPABASE_URL and isinstance(supabase.postgrest.session, httpx.Client):
    supabase.postgrest.session = httpx.Client(
        base_url=str(supabase.postgrest.session.base_url),
        headers=dict(supabase.postgrest.session.headers),
        transport=_PerThreadTransport(),
        timeout=httpx.Timeout(10.0),
    )


@app.on_event("startup")
async def _set_api_concurrency():
    # Sync endpoints run in this thread pool.
    anyio.to_thread.current_default_thread_limiter().total_tokens = API_CONCURRENCY

# Password hashing
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# JWT config (task 55)
# The secret must come from the environment only — no hard-coded fallback.
JWT_SECRET = os.getenv("JWT_SECRET", "")
if not JWT_SECRET:
    raise RuntimeError("JWT_SECRET environment variable is not set")
JWT_ALGORITHM = "HS256"


def _parse_expires_in(value: str) -> timedelta:
    """Parses JWT_EXPIRES_IN values like '7d', '12h' or '30m' (default: days)."""
    value = (value or "7d").strip().lower()
    units = {"d": "days", "h": "hours", "m": "minutes"}
    unit = units.get(value[-1])
    amount = int(value[:-1]) if unit else int(value)
    return timedelta(**{unit or "days": amount})


JWT_EXPIRES_DELTA = _parse_expires_in(os.getenv("JWT_EXPIRES_IN", "7d"))


def create_access_token(user_id: str, role: str) -> str:
    payload = {
        "sub":  user_id,
        "role": role,
        "exp":  datetime.now(timezone.utc) + JWT_EXPIRES_DELTA,
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)


# ── JWT auth dependency ───────────────────────────────────────────────────────
_bearer_scheme = HTTPBearer(auto_error=False)


async def get_current_user_id(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
) -> str:
    """
    Extracts and validates the Bearer JWT from the Authorization header.
    Returns the user_id (sub claim) on success.
    Raises 401 if the token is missing, expired, or invalid.
    """
    if not credentials:
        raise HTTPException(status_code=401, detail="Authentication required")
    try:
        payload = jwt.decode(
            credentials.credentials,
            JWT_SECRET,
            algorithms=[JWT_ALGORITHM],
        )
        user_id: str = payload.get("sub")
        if not user_id:
            raise HTTPException(status_code=401, detail="Invalid token: missing sub")
        return user_id
    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid or expired token")


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
) -> dict:
    """
    Like get_current_user_id, but returns {"id", "role"} from the signed token.
    Raises 401 if the token is missing, expired, invalid, or lacks sub/role.
    """
    if not credentials:
        raise HTTPException(status_code=401, detail="Authentication required")
    try:
        payload = jwt.decode(credentials.credentials, JWT_SECRET, algorithms=[JWT_ALGORITHM])
    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid or expired token")
    user_id = payload.get("sub")
    role = payload.get("role")
    if not user_id or not role:
        raise HTTPException(status_code=401, detail="Invalid token")
    return {"id": user_id, "role": role}


def require_role(*allowed_roles: str):
    """
    Dependency factory for role-based access (RBAC), enforced on the server.
    No/invalid/expired token → 401. Logged-in user with another role → 403.
    """
    def _checker(user: dict = Depends(get_current_user)) -> dict:
        if user["role"] not in allowed_roles:
            raise HTTPException(status_code=403, detail="אין לך הרשאה לגשת למשאב זה")
        return user
    return _checker


require_content_manager = require_role("content_manager")


# Health check
@app.get("/health")
def health_check():
    try:
        supabase.table("users").select("id").limit(1).execute()
        db_status = "connected"
    except Exception as e:
        db_status = f"error: {str(e)}"
    return {"status": "ok", "server": "JuniorTech Backend", "database": db_status}


# System stats (S1 landing page)
@app.get("/api/system/stats")
def get_system_stats():
    try:
        active_jobs     = supabase.table("jobs").select("id", count="exact").eq("is_active", True).execute()
        total_users     = supabase.table("users").select("id", count="exact").execute()
        total_companies = supabase.table("companies").select("id", count="exact").execute()
        return {
            "active_jobs":      active_jobs.count,
            "total_users":      total_users.count,
            "total_companies":  total_companies.count,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Could not fetch stats: {str(e)}")


# Login (task 55)
INVALID_CREDENTIALS_MSG = "אימייל או סיסמה שגויים"

# Used when the email does not exist, so the response time is similar to a
# real bcrypt check and does not reveal whether the email is registered.
_DUMMY_PASSWORD_HASH = pwd_context.hash("dummy-password-for-timing")


class LoginRequest(BaseModel):
    email: EmailStr
    password: str

    @field_validator("email", mode="before")
    @classmethod
    def normalise_email(cls, v: str) -> str:
        # Registration stores emails lower-cased, so login must match.
        return v.strip().lower() if isinstance(v, str) else v


def _invalid_credentials() -> HTTPException:
    return HTTPException(status_code=401, detail=INVALID_CREDENTIALS_MSG)


def _verify_password(plain: str, hashed: Optional[str]) -> bool:
    try:
        return pwd_context.verify(plain, hashed or _DUMMY_PASSWORD_HASH) and bool(hashed)
    except (ValueError, TypeError):
        return False


@app.post("/api/auth/login")
def login(body: LoginRequest):
    """
    Validates email + password.
    Returns a signed JWT and user role on success.
    Unknown email and wrong password return the exact same 401 response.
    """
    result = (
        supabase.table("users")
        .select("id, full_name, email, hashed_password, role")
        .eq("email", body.email)
        .execute()
    )

    user = result.data[0] if result.data else None
    password_ok = _verify_password(body.password, user["hashed_password"] if user else None)

    if not user or not password_ok or not user.get("role"):
        raise _invalid_credentials()

    access_token = create_access_token(user["id"], user["role"])

    return {
        "access_token": access_token,
        "token_type":   "bearer",
        "user": {
            "id":        user["id"],
            "full_name": user["full_name"],
            "email":     user["email"],
            "role":      user["role"],
        },
    }


# ── Register (task 50 + career_stage) ─────────────────────────────────────────
_BCRYPT_MAX_BYTES = 72
_PASSWORD_MIN_LEN = 8


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str
    full_name: str
    career_stage: Optional[str] = None

    @field_validator("email", mode="before")
    @classmethod
    def normalise_email(cls, v: str) -> str:
        return v.strip().lower()

    @field_validator("password")
    @classmethod
    def validate_password(cls, v: str) -> str:
        if not v or len(v) < _PASSWORD_MIN_LEN:
            raise ValueError(f"הסיסמא חייבת להכיל לפחות {_PASSWORD_MIN_LEN} תווים")
        if len(v.encode("utf-8")) > _BCRYPT_MAX_BYTES:
            raise ValueError(f"הסיסמא ארוכה מדי (max {_BCRYPT_MAX_BYTES} bytes)")
        return v

    @field_validator("full_name", mode="before")
    @classmethod
    def validate_full_name(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("שם מלא הוא שדה חובה")
        return v


@app.post("/api/auth/register", status_code=201)
def register(body: RegisterRequest):
    """Registers a new junior user."""
    try:
        existing = supabase.table("users").select("id").eq("email", body.email).execute()
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"DB error: {str(e)}")
    if existing.data:
        raise HTTPException(status_code=409, detail="האימייל כבר רשום במערכת")
    hashed_password = pwd_context.hash(body.password)
    payload = {
        "email": body.email,
        "full_name": body.full_name,
        "hashed_password": hashed_password,
        "role": "junior",
        "allow_anonymous_data": True,
    }
    if body.career_stage:
        payload["career_stage"] = body.career_stage
    try:
        result = supabase.table("users").insert(payload).execute()
    except HTTPException:
        raise
    except Exception as e:
        err_msg = str(e).lower()
        if "unique" in err_msg or "23505" in err_msg or "duplicate" in err_msg:
            raise HTTPException(status_code=409, detail="האימייל כבר רשום במערכת")
        raise HTTPException(status_code=500, detail=f"User creation failed: {str(e)}")
    if not result.data:
        raise HTTPException(status_code=500, detail="User creation returned no data")
    new_user = result.data[0]
    return {
        "message": "נרשמת בהצלחה",
        "user": {
            "id": new_user["id"],
            "email": new_user["email"],
            "full_name": new_user["full_name"],
            "career_stage": new_user.get("career_stage"),
        },
    }


# ── Categories (בת 5) ─────────────────────────────────────────────────────────

# Allowed category values — extend this list as the product grows.
VALID_CATEGORIES = [
    "frontend",
    "backend",
    "fullstack",
    "mobile",
    "devops",
    "data",
    "design",
    "qa",
    "other",
]


class UpdateCategoryRequest(BaseModel):
    category: str


@app.patch("/api/jobs/{job_id}/category")
def update_job_category(job_id: str, body: UpdateCategoryRequest):
    category = body.category.strip().lower() if body.category else ""
    if not category or category not in VALID_CATEGORIES:
        raise HTTPException(status_code=400, detail=f"Invalid category: '{body.category}'. Allowed: {', '.join(VALID_CATEGORIES)}")
    try:
        existing = supabase.table("jobs").select("id").eq("id", job_id).single().execute()
    except Exception as e:
        err_msg = str(e).lower()
        if "no rows" in err_msg or "pgrst116" in err_msg or "json" in err_msg:
            raise HTTPException(status_code=404, detail=f"Job {job_id} not found")
        raise HTTPException(status_code=500, detail=f"DB error: {str(e)}")
    if not existing.data:
        raise HTTPException(status_code=404, detail=f"Job {job_id} not found")
    try:
        result = supabase.table("jobs").update({"category": category}).eq("id", job_id).execute()
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Update failed: {str(e)}")
    if not result.data:
        raise HTTPException(status_code=500, detail="Update returned no data")
    return {"message": "Category updated", "job": result.data[0]}


@app.get("/api/jobs/categories")
def get_valid_categories():
    return {"categories": VALID_CATEGORIES}


# ── Jobs preview (בת 4) ───────────────────────────────────────────────────────
@app.get("/api/jobs/summarize")
def summarize_job_get():
    raise HTTPException(status_code=405, detail="Use POST /api/jobs/summarize with a JSON body: {\"url\": \"...\"}")


# ── Job summarize (Task #59) ──────────────────────────────────────────────────

class SummarizeRequest(BaseModel):
    url: HttpUrl


@app.post("/api/jobs/summarize")
def summarize_job(body: SummarizeRequest, _rl: None = Depends(ai_rate_limit)) -> dict:
    """
    Accepts a job-posting URL, scrapes it, and returns structured JobDetails
    extracted by the Gemini LLM via extract_job_details().
    """
    url_str = str(body.url)
    try:
        result: JobDetails = extract_job_details(url_str)
        return result.model_dump()
    except ScrapingError as e:
        # 400 when the remote server rejected our request (4xx on their end),
        # 502 when their server failed or a network error occurred.
        status = 400 if (e.status_code and 400 <= e.status_code < 500) else 502
        raise HTTPException(status_code=status, detail=str(e))
    except InsufficientContentError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except LLMError as e:
        status = 429 if e.status_code == 429 else 502
        raise HTTPException(status_code=status, detail=str(e))
    except (ParseError, ValidationError) as e:
        raise HTTPException(status_code=502, detail=str(e))
    except ExtractionError as e:
        raise HTTPException(status_code=500, detail=str(e))


# ── Jobs preview (בת 4) ───────────────────────────────────────────────────────
@app.get("/api/jobs/preview")
def get_jobs_preview():
    """
    Returns the 3 most recent active jobs for display on the landing page.
    """
    result = supabase.table("jobs") \
        .select("*") \
        .eq("is_active", True) \
        .order("created_at", desc=True) \
        .limit(3) \
        .execute()
    return {"jobs": result.data}


# ── Public: Articles browse ───────────────────────────────────────────────────
@app.get("/api/articles")
def get_articles(search: Optional[str] = None, topic: Optional[str] = None):
    """Public endpoint — returns article content_items, optionally filtered."""
    try:
        query = supabase.table("content_items").select("*").eq("type", "article")
        if topic:
            query = query.eq("topic", topic)
        result = query.order("created_at", desc=True).execute()
        items = result.data or []
        if search:
            s = search.lower()
            items = [a for a in items if
                     s in (a.get("title") or "").lower() or
                     s in (a.get("body")  or "").lower()]
        return {"articles": items}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ── Public: Meetups browse ────────────────────────────────────────────────────
@app.get("/api/meetups")
def get_meetups(search: Optional[str] = None, upcoming_only: bool = False):
    """Public endpoint — returns meetup content_items, optionally filtered."""
    try:
        query = supabase.table("content_items").select("*").eq("type", "meetup")
        result = query.order("created_at", desc=True).execute()
        items = result.data or []
        if upcoming_only:
            now = datetime.now(timezone.utc).isoformat()
            items = [m for m in items if (m.get("event_date") or "") >= now[:10]]
        if search:
            s = search.lower()
            items = [m for m in items if
                     s in (m.get("title") or "").lower() or
                     s in (m.get("body")  or "").lower()]
        return {"meetups": items}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ── Admin: JWT auth helper ────────────────────────────────────────────────────
from fastapi import Header

def require_admin(authorization: str = Header(default="")):
    """
    Decodes the Bearer token and verifies the caller has role 'admin'
    or 'content_manager'. Raises 401/403 on failure.
    """
    if not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="לא מחובר")
    token = authorization.split(" ", 1)[1]
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
    except Exception:
        raise HTTPException(status_code=401, detail="טוקן לא תקין")
    role = payload.get("role", "")
    if role not in ("admin", "content_manager"):
        raise HTTPException(status_code=403, detail="אין הרשאה לביצוע פעולה זו")
    return payload

# ── Admin: Jobs CRUD ──────────────────────────────────────────────────────────

class JobBody(BaseModel):
    title:        str
    company_name: str
    location:     Optional[str] = None
    job_type:     Optional[str] = None
    external_url: Optional[str] = None
    is_active:    bool = True
    category:     Optional[str] = None


@app.get("/api/admin/jobs")
def admin_list_jobs(auth=__import__('fastapi').Depends(require_admin)):
    result = supabase.table("jobs").select("*").order("created_at", desc=True).execute()
    return {"jobs": result.data}


@app.post("/api/admin/jobs", status_code=201)
def admin_create_job(body: JobBody, auth=__import__('fastapi').Depends(require_admin)):
    try:
        result = supabase.table("jobs").insert(body.model_dump(exclude_none=True)).execute()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    return {"job": result.data[0]}


@app.put("/api/admin/jobs/{job_id}")
def admin_update_job(job_id: str, body: JobBody, auth=__import__('fastapi').Depends(require_admin)):
    try:
        result = supabase.table("jobs").update(body.model_dump(exclude_none=True)).eq("id", job_id).execute()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    if not result.data:
        raise HTTPException(status_code=404, detail="משרה לא נמצאה")
    return {"job": result.data[0]}


@app.delete("/api/admin/jobs/{job_id}", status_code=204)
def admin_delete_job(job_id: str, auth=__import__('fastapi').Depends(require_admin)):
    try:
        supabase.table("jobs").delete().eq("id", job_id).execute()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    return


# ── Admin: Articles CRUD ──────────────────────────────────────────────────────
# All article operations target public.content_items WHERE type = 'article'

class ArticleBody(BaseModel):
    title:      str
    body:       Optional[str] = None
    topic:      Optional[str] = None


@app.get("/api/admin/articles")
def admin_list_articles(auth=__import__('fastapi').Depends(require_admin)):
    try:
        result = (supabase.table("content_items")
                  .select("*").eq("type", "article")
                  .order("created_at", desc=True).execute())
        return {"articles": result.data}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/admin/articles", status_code=201)
def admin_create_article(body: ArticleBody, auth=__import__('fastapi').Depends(require_admin)):
    try:
        payload = body.model_dump(exclude_none=True)
        payload["type"] = "article"
        payload["created_by"] = auth.get("sub")   # user id from JWT
        result = supabase.table("content_items").insert(payload).execute()
        return {"article": result.data[0]}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.put("/api/admin/articles/{article_id}")
def admin_update_article(article_id: str, body: ArticleBody,
                          auth=__import__('fastapi').Depends(require_admin)):
    try:
        payload = body.model_dump(exclude_none=True)
        payload["type"] = "article"
        result = (supabase.table("content_items")
                  .update(payload).eq("id", article_id).eq("type", "article").execute())
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    if not result.data:
        raise HTTPException(status_code=404, detail="מאמר לא נמצא")
    return {"article": result.data[0]}


@app.delete("/api/admin/articles/{article_id}", status_code=204)
def admin_delete_article(article_id: str, auth=__import__('fastapi').Depends(require_admin)):
    try:
        supabase.table("content_items").delete().eq("id", article_id).eq("type", "article").execute()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    return


# ── Admin: Meetups CRUD ───────────────────────────────────────────────────────
# All meetup operations target public.content_items WHERE type = 'meetup'

class MeetupBody(BaseModel):
    title:      str
    body:       Optional[str] = None
    topic:      Optional[str] = None


@app.get("/api/admin/meetups")
def admin_list_meetups(auth=__import__('fastapi').Depends(require_admin)):
    try:
        result = (supabase.table("content_items")
                  .select("*").eq("type", "meetup")
                  .order("created_at", desc=True).execute())
        return {"meetups": result.data}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/admin/meetups", status_code=201)
def admin_create_meetup(body: MeetupBody, auth=__import__('fastapi').Depends(require_admin)):
    try:
        payload = body.model_dump(exclude_none=True)
        payload["type"] = "meetup"
        payload["created_by"] = auth.get("sub")   # user id from JWT
        result = supabase.table("content_items").insert(payload).execute()
        return {"meetup": result.data[0]}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.put("/api/admin/meetups/{meetup_id}")
def admin_update_meetup(meetup_id: str, body: MeetupBody,
                         auth=__import__('fastapi').Depends(require_admin)):
    try:
        payload = body.model_dump(exclude_none=True)
        payload["type"] = "meetup"
        result = (supabase.table("content_items")
                  .update(payload).eq("id", meetup_id).eq("type", "meetup").execute())
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    if not result.data:
        raise HTTPException(status_code=404, detail="מפגש לא נמצא")
    return {"meetup": result.data[0]}


@app.delete("/api/admin/meetups/{meetup_id}", status_code=204)
def admin_delete_meetup(meetup_id: str, auth=__import__('fastapi').Depends(require_admin)):
    try:
        supabase.table("content_items").delete().eq("id", meetup_id).eq("type", "meetup").execute()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    return
# ── Company response rates (daily job) ───────────────────────────────────────
# The numbers are computed once a day inside the database
# (services/response_rate_job.py → run_daily_response_rate_job()).
# companies holds only counts and a rate per company, with no user data, and
# companies with fewer than 5 applications have NULL stats and are left out.

@app.on_event("startup")
def _start_scheduled_jobs():
    start_response_rate_scheduler(supabase)
    start_job_scraper_scheduler(supabase)


@app.on_event("shutdown")
def _stop_scheduled_jobs():
    stop_response_rate_scheduler()
    stop_job_scraper_scheduler()


def _company_rate_row(row: dict) -> dict:
    rate = row.get("response_rate")
    return {
        "company_id":         row["id"],
        "company_name":       row.get("name"),
        "total_applications": row.get("total_applications"),
        "total_interviews":   row.get("total_interviews"),
        # Stored as a percentage (0..100), e.g. 33.33.
        "response_rate_pct":  float(rate) if rate is not None else None,
        "stats_updated_at":   row.get("stats_updated_at"),
    }


_COMPANY_RATE_COLUMNS = "id, name, total_applications, total_interviews, response_rate, stats_updated_at"


@app.get("/api/companies/response-rates")
def list_company_response_rates():
    """Interview rate per company, for companies with 5+ applications only."""
    try:
        result = (
            supabase.table("companies")
            .select(_COMPANY_RATE_COLUMNS)
            .gte("total_applications", MIN_APPLICATIONS_FOR_STATS)
            .order("response_rate", desc=True)
            .execute()
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"DB error: {str(e)}")
    return {
        "min_applications": MIN_APPLICATIONS_FOR_STATS,
        "companies": [_company_rate_row(r) for r in (result.data or [])],
    }


@app.get("/api/companies/{company_id}/response-rate")
def get_company_response_rate(company_id: str):
    """
    Interview rate for one company. 404 if the company is unknown or has
    fewer than 5 applications (not enough data to show).
    """
    try:
        result = (
            supabase.table("companies")
            .select(_COMPANY_RATE_COLUMNS)
            .eq("id", company_id)
            .gte("total_applications", MIN_APPLICATIONS_FOR_STATS)
            .limit(1)
            .execute()
        )
    except Exception as e:
        err = str(e).lower()
        if "22p02" in err or "invalid input syntax" in err:
            raise HTTPException(status_code=422, detail="Invalid company id")
        raise HTTPException(status_code=500, detail=f"DB error: {str(e)}")
    if not result.data:
        raise HTTPException(status_code=404, detail="אין מספיק נתונים להצגת שיעור היענות עבור חברה זו")
    return {"company": _company_rate_row(result.data[0])}


# ── Pagination (shared by the jobs board and the applications tracker) ───────
MAX_PAGE_SIZE = 20


def _fetch_page(build_query, page: int, page_size: int) -> tuple[list, dict]:
    """
    Runs one page of a query and returns (rows, pagination metadata).

    build_query must return a fresh, ordered query selected with
    count="exact", so the total arrives in the same round trip as the rows.
    """
    start = (page - 1) * page_size
    try:
        res = build_query().range(start, start + page_size - 1).execute()
        rows, total = res.data or [], res.count or 0
    except Exception as e:
        # PostgREST answers 416 / PGRST103 when the offset is past the last
        # row. That is just an empty page, so only the total is still needed.
        if "PGRST103" not in str(e):
            raise
        rows, total = [], build_query().range(0, 0).execute().count or 0
    return rows, {
        "page":        page,
        "page_size":   page_size,
        "total":       total,
        "total_pages": (total + page_size - 1) // page_size,
    }


class _TTLCache:
    """Small in-memory cache; every entry expires after ttl seconds (0 = off)."""

    def __init__(self, ttl: float, max_entries: int):
        self.ttl, self.max_entries = ttl, max_entries
        self._data: dict = {}
        self._lock = threading.Lock()

    def get(self, key):
        entry = self._data.get(key)
        return entry[1] if entry and entry[0] > time.monotonic() else None

    def set(self, key, value) -> None:
        if self.ttl <= 0:
            return
        with self._lock:
            if len(self._data) >= self.max_entries:
                self._data.clear()
            self._data[key] = (time.monotonic() + self.ttl, value)

    def clear(self) -> None:
        with self._lock:
            self._data.clear()


def _contains_pattern(value: str) -> str:
    """
    ILIKE pattern for "contains value".

    The wildcard is written as *, PostgREST's alias for %, because httpx sends
    a % followed by two hex digits as is: "%Backend" would arrive as the byte
    0xBA + "ckend". For the same reason a % or * typed by the user becomes _
    (any one character).
    """
    literal = value.replace("\\", "\\\\").replace("_", "\\_")
    return "*" + literal.replace("%", "_").replace("*", "_") + "*"


# ── Applications (Task 61 — US 3.1.1) ────────────────────────────────────────

def _escape_ilike(value: str) -> str:
    """Escape % and _ so they are treated as literals in an ilike pattern."""
    return value.replace("%", r"\%").replace("_", r"\_")


class CreateApplicationRequest(BaseModel):
    job_title:    str
    company_id:   Optional[str] = None
    company_name: Optional[str] = None
    applied_at:   str
    status:       Literal["sent", "interview", "offer", "rejected", "no_response"] = "sent"
    notes:        Optional[str] = ""
    job_id:       Optional[str] = None

    @field_validator("job_title", mode="after")
    @classmethod
    def validate_job_title(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("job_title is required")
        return v

    @field_validator("company_name", mode="after")
    @classmethod
    def clean_company_name(cls, v: Optional[str]) -> Optional[str]:
        if v is not None:
            v = v.strip()
            return v if v else None
        return None

    @field_validator("company_id", mode="after")
    @classmethod
    def clean_company_id(cls, v: Optional[str]) -> Optional[str]:
        if v is not None:
            v = v.strip()
            return v if v else None
        return None

    @field_validator("applied_at", mode="after")
    @classmethod
    def validate_applied_at(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("applied_at is required")
        try:
            datetime.strptime(v, "%Y-%m-%d")
        except ValueError:
            raise ValueError("applied_at must be a valid ISO date (YYYY-MM-DD)")
        return v

    @model_validator(mode="after")
    def require_company(self) -> "CreateApplicationRequest":
        if not self.company_id and not self.company_name:
            raise ValueError("Either company_id or company_name must be provided")
        return self


@app.post("/api/applications", status_code=201)
def create_application(
    body: CreateApplicationRequest,
    user_id: str = Depends(get_current_user_id),
    _rl: None = Depends(api_rate_limit),
):
    """
    Creates a new application for the authenticated user.
    user_id is always taken from the JWT token, never from the request body.

    company resolution (in order):
      1. company_id supplied  → use as-is (FK checked by DB).
      2. company_name supplied → ilike lookup in companies; INSERT if not found.

    Returns 201 with {"application": record} where record includes company_name
    for frontend convenience.
    """
    # ── Resolve company_id ───────────────────────────────────────────────────
    resolved_company_id: str
    resolved_company_name: Optional[str] = None

    if body.company_id:
        resolved_company_id = body.company_id
        # company_name may still be known if caller passed both
        resolved_company_name = body.company_name
    else:
        # Look up by name (case-insensitive, exact string)
        escaped = _escape_ilike(body.company_name)
        try:
            lookup = (
                supabase.table("companies")
                .select("id, name")
                .ilike("name", escaped)
                .limit(1)
                .execute()
            )
        except Exception as e:
            err = str(e).lower()
            if "22p02" in err or "invalid input syntax" in err:
                raise HTTPException(status_code=422, detail=f"Invalid company lookup: {str(e)}")
            raise HTTPException(status_code=500, detail=f"DB error (companies lookup): {str(e)}")

        if lookup.data:
            resolved_company_id = lookup.data[0]["id"]
            resolved_company_name = lookup.data[0]["name"]
        else:
            # Create new company
            try:
                new_co = (
                    supabase.table("companies")
                    .insert({"name": body.company_name})
                    .execute()
                )
            except Exception as e:
                err = str(e).lower()
                if "23503" in err or "foreign" in err or "fk" in err:
                    raise HTTPException(status_code=400, detail=f"Company FK error: {str(e)}")
                if "22p02" in err or "invalid input syntax" in err:
                    raise HTTPException(status_code=422, detail=f"Invalid company data: {str(e)}")
                raise HTTPException(status_code=500, detail=f"DB error (company insert): {str(e)}")

            if not new_co.data:
                raise HTTPException(status_code=500, detail="Company creation returned no data")

            resolved_company_id = new_co.data[0]["id"]
            resolved_company_name = new_co.data[0].get("name", body.company_name)

    # ── Insert application ───────────────────────────────────────────────────
    payload = {
        "user_id":        user_id,
        "company_id":     resolved_company_id,
        "job_title":      body.job_title,
        "applied_at":     body.applied_at,
        "status":         body.status,
        "personal_notes": body.notes or "",
    }
    if body.job_id:
        payload["job_id"] = body.job_id

    try:
        result = supabase.table("applications").insert(payload).execute()
    except Exception as e:
        err = str(e).lower()
        if "23503" in err or "foreign" in err or "fk" in err:
            raise HTTPException(status_code=400, detail=f"FK violation: {str(e)}")
        if "22p02" in err or "invalid input syntax" in err:
            raise HTTPException(status_code=422, detail=f"Invalid input: {str(e)}")
        raise HTTPException(status_code=500, detail=f"DB error: {str(e)}")

    if not result.data:
        raise HTTPException(status_code=500, detail="Application creation returned no data")

    record = result.data[0]
    if resolved_company_name:
        record["company_name"] = resolved_company_name

    return {"application": record}


ApplicationStatus = Literal["sent", "interview", "offer", "rejected", "no_response"]


@app.get("/api/applications")
def list_applications(
    page: int = Query(1, ge=1, le=100_000),
    page_size: int = Query(MAX_PAGE_SIZE, ge=1, le=MAX_PAGE_SIZE),
    status: Optional[ApplicationStatus] = None,
    user_id: str = Depends(get_current_user_id),
):
    """
    Tracker table (US 3.1.2) — one page of the caller's own applications,
    newest first. user_id always comes from the JWT.
    """
    def build_query():
        q = (
            supabase.table("applications")
            .select(
                "id, job_id, company_id, job_title, applied_at, status, "
                "personal_notes, created_at, interview_feedback, companies(name)",
                count="exact",
            )
            .eq("user_id", user_id)
        )
        if status:
            q = q.eq("status", status)
        return q.order("applied_at", desc=True).order("id", desc=True)

    try:
        rows, pagination = _fetch_page(build_query, page, page_size)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"DB error (applications list): {str(e)}")

    applications = []
    for row in rows:
        item = dict(row)
        item["company_name"] = (item.pop("companies", None) or {}).get("name")
        item["notes"] = item.pop("personal_notes", None) or ""
        applications.append(item)
    return {"applications": applications, "pagination": pagination}


# Runs the five counts of a summary side by side. Kept for the life of the
# process, so its threads reuse their connections to Supabase.
_summary_pool = ThreadPoolExecutor(max_workers=20, thread_name_prefix="summary")


@app.get("/api/applications/summary")
def get_applications_summary(user_id: str = Depends(get_current_user_id)):
    """
    How many applications the caller has in each status. The table is paged,
    so the filter chips and dashboard cards cannot count the rows themselves.
    Only the counts are used; each query reads a single row.
    """
    def count(status: str) -> int:
        return (
            supabase.table("applications")
            .select("id", count="exact")
            .eq("user_id", user_id)
            .eq("status", status)
            .limit(1)
            .execute()
            .count or 0
        )

    statuses = get_args(ApplicationStatus)
    try:
        by_status = dict(zip(statuses, _summary_pool.map(count, statuses)))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"DB error (applications summary): {str(e)}")
    return {"total": sum(by_status.values()), "by_status": by_status}


# ── PATCH /api/applications/{id}  (US 3.1.2 — Task #69) ─────────────────────

class PatchApplicationRequest(BaseModel):
    status: Optional[ApplicationStatus] = None
    notes:  Optional[str]               = None

    model_config = {"extra": "forbid"}

    @model_validator(mode="after")
    def at_least_one_field(self) -> "PatchApplicationRequest":
        if self.status is None and self.notes is None:
            raise ValueError("לפחות שדה אחד (status או notes) חייב להיות מסופק")
        return self


@app.patch("/api/applications/{application_id}", status_code=200)
def patch_application(
    application_id: str,
    body: PatchApplicationRequest,
    user_id: str = Depends(get_current_user_id),
):
    """
    Updates status and/or notes (personal_notes) of a single application.

    Security:
      - Only the owner (user_id from JWT == application.user_id) may update.
      - Returns 404 whether the row is missing OR belongs to another user,
        to avoid leaking existence of other users' applications.
    """
    # Verify ownership
    try:
        existing = (
            supabase.table("applications")
            .select("id, user_id")
            .eq("id", application_id)
            .limit(1)
            .execute()
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"DB error (lookup): {str(e)}")

    if not existing.data or existing.data[0]["user_id"] != user_id:
        raise HTTPException(status_code=404, detail="המועמדות לא נמצאה")

    # Build update payload
    patch: dict = {}
    if body.status is not None:
        patch["status"] = body.status
    if body.notes is not None:
        patch["personal_notes"] = body.notes  # column name in DB

    try:
        supabase.table("applications").update(patch).eq("id", application_id).execute()
        result = (
            supabase.table("applications")
            .select("id, user_id, job_id, job_title, applied_at, status, personal_notes, created_at, interview_feedback")
            .eq("id", application_id)
            .limit(1)
            .execute()
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"DB error (update): {str(e)}")

    if not result.data:
        raise HTTPException(status_code=500, detail="העדכון לא החזיר נתונים")

    record = result.data[0]
    record["notes"] = record.pop("personal_notes", None) or ""
    return {"application": record}


# ── Content management S12 / S13 (task 56 — RBAC) ────────────────────────────
# Every S12/S13 endpoint must depend on require_content_manager, so the role is
# checked on the server (401 without a valid token, 403 for juniors).
# The bodies are placeholders: the real content logic belongs to the S12/S13
# owner and should be added inside these handlers, keeping the dependency.

@app.get("/api/content")
def list_content(user: dict = Depends(require_content_manager)):
    """S12 — list of jobs/articles/meetups to manage (content managers only)."""
    return {"items": []}


@app.post("/api/content")
def create_content_item(user: dict = Depends(require_content_manager)):
    """S13 — create a content item (content managers only). Not implemented yet."""
    raise HTTPException(status_code=501, detail="Not implemented yet")


@app.put("/api/content/{item_id}")
def update_content_item(item_id: str, user: dict = Depends(require_content_manager)):
    """S13 — edit a content item (content managers only). Not implemented yet."""
    raise HTTPException(status_code=501, detail="Not implemented yet")
# ── Job details + company response stats (S6 — US 2.1.x) ────────────────────
# Registered AFTER every fixed /api/jobs/<name> GET route (categories,
# summarize, preview) so those paths are not captured by {job_id}.

# Stats come from the daily job (services/response_rate_job.py), which
# stores them on the companies row. S6 never reads applications or user ids.
RESPONSE_STATS_MIN_APPLICATIONS = MIN_APPLICATIONS_FOR_STATS
_COMPANY_EMBED = "companies(name, total_applications, total_interviews, response_rate, stats_updated_at)"


# Roles allowed to open S6: juniors (to apply) and content managers
# (to see how their published jobs look to juniors).
_JOB_VIEWER_ROLES = {"junior", "content_manager"}


# The board is the same for every user, so its pages are kept for a few seconds
# instead of asking Supabase again for each of 500 users. A new or closed job
# therefore shows up on the board within JOBS_CACHE_SECONDS at most.
JOBS_CACHE_SECONDS = float(os.getenv("JOBS_CACHE_SECONDS", "15"))
_board_cache = _TTLCache(JOBS_CACHE_SECONDS, max_entries=500)
_viewer_cache = _TTLCache(JOBS_CACHE_SECONDS, max_entries=10_000)


async def _require_job_viewer(user_id: str = Depends(get_current_user_id)) -> str:
    """
    Server-side check that the caller is a logged-in junior or content manager.
    The role is read from the users table, not trusted from the token.
    TODO: replace with require_role(...) once PR 21 (feature/ayala-login)
    is merged into main.

    An allowed role is remembered for JOBS_CACHE_SECONDS. Refusals are not.
    """
    if _viewer_cache.get(user_id):
        return user_id
    await run_in_threadpool(_check_job_viewer, user_id)
    _viewer_cache.set(user_id, True)
    return user_id


def _check_job_viewer(user_id: str) -> None:
    try:
        res = supabase.table("users").select("role").eq("id", user_id).limit(1).execute()
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"DB error (users lookup): {str(e)}")
    if not res.data:
        raise HTTPException(status_code=401, detail="User not found")
    if res.data[0].get("role") not in _JOB_VIEWER_ROLES:
        raise HTTPException(status_code=403, detail="Not allowed")


def _is_uuid(value: str) -> bool:
    try:
        uuid.UUID(str(value))
        return True
    except ValueError:
        return False


def company_response_stats(company: Optional[dict]) -> dict:
    """
    Anonymous, aggregated response stats for one company, as stored by the
    daily job: numbers only, never user ids. Below the threshold (or before
    the job has run) no numbers are returned, just enough_data = False.
    """
    empty = {"enough_data": False, "min_required": RESPONSE_STATS_MIN_APPLICATIONS}
    total = (company or {}).get("total_applications")
    if total is None or total < RESPONSE_STATS_MIN_APPLICATIONS:
        return empty
    rate = company.get("response_rate")
    return {
        "enough_data":       True,
        "min_required":      RESPONSE_STATS_MIN_APPLICATIONS,
        "applications":      total,
        "interviewed":       company.get("total_interviews") or 0,
        "response_rate_pct": float(rate) if rate is not None else None,
        "updated_at":        company.get("stats_updated_at"),
    }

JobDomain = Literal["frontend", "backend", "fullstack", "qa", "devops", "data", "other"]
JobScope = Literal["full_time", "part_time", "contract", "internship"]

# A search term may match many company names; their ids go into the request
# URL, so the number is capped.
_MAX_SEARCH_COMPANIES = 100


def _jobs_search_filter(term: str) -> str:
    """PostgREST or=(...) filter: title, description or company name contains term."""
    pattern = _contains_pattern(term)
    companies = (
        supabase.table("companies")
        .select("id")
        .ilike("name", pattern)
        .limit(_MAX_SEARCH_COMPANIES)
        .execute()
    )
    # Inside or=(...) the value is quoted, so commas and brackets typed by the
    # user stay part of the text and cannot add conditions.
    quoted = '"' + pattern.replace("\\", "\\\\").replace('"', '\\"') + '"'
    conditions = [f"title.ilike.{quoted}", f"description.ilike.{quoted}"]
    ids = [c["id"] for c in companies.data or []]
    if ids:
        conditions.append(f"company_id.in.({','.join(ids)})")
    return ",".join(conditions)


@app.get("/api/jobs")
async def list_jobs(
    page: int = Query(1, ge=1, le=100_000),
    page_size: int = Query(MAX_PAGE_SIZE, ge=1, le=MAX_PAGE_SIZE),
    search: str = Query("", max_length=100),
    domain: Optional[JobDomain] = None,
    scope: Optional[JobScope] = None,
    location: str = Query("", max_length=100),
    user_id: str = Depends(_require_job_viewer),
    _rl: None = Depends(api_rate_limit),
):
    """
    Jobs board (US 2.1.1) — one page (20 jobs at most) of the active jobs,
    newest first. Search, filters and paging all run in the database, on the
    indexes from migrations/add_search_indexes.sql.
    """
    search, location = search.strip(), location.strip()
    cache_key = (page, page_size, search.lower(), domain, scope, location.lower())
    # Kept as ready-to-send JSON: a cached page is answered right here, without
    # a worker thread or encoding the 20 jobs again.
    body = _board_cache.get(cache_key)
    if body is None:
        body = await run_in_threadpool(
            _load_jobs_page, page, page_size, search, domain, scope, location)
        _board_cache.set(cache_key, body)
    return Response(body, media_type="application/json")


def _load_jobs_page(page: int, page_size: int, search: str, domain: Optional[str],
                    scope: Optional[str], location: str) -> bytes:
    """Reads one page of the board from Supabase and returns the JSON body."""
    try:
        search_filter = _jobs_search_filter(search) if search else None

        def build_query():
            q = (
                supabase.table("jobs")
                .select(
                    "id, title, description, location, domain, scope, "
                    "published_at, company_id, companies(name)",
                    count="exact",
                )
                .eq("is_active", True)
            )
            if domain:
                q = q.eq("domain", domain)
            if scope:
                q = q.eq("scope", scope)
            if location:
                q = q.ilike("location", _contains_pattern(location))
            if search_filter:
                q = q.or_(search_filter)
            # id breaks ties, so a job never repeats or goes missing between pages.
            return q.order("published_at", desc=True).order("id", desc=True)

        rows, pagination = _fetch_page(build_query, page, page_size)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"DB error (jobs list): {str(e)}")

    jobs = []
    for row in rows:
        job = dict(row)
        company = job.pop("companies", None) or {}
        job["company_name"] = company.get("name")
        jobs.append(job)
    return JSONResponse({"jobs": jobs, "pagination": pagination}).body


@app.get("/api/jobs/{job_id}")
def get_job_details(job_id: str, user_id: str = Depends(_require_job_viewer), _rl: None = Depends(api_rate_limit)):
    """
    S6 — full job details + the company's anonymous response stats.
    Requires a logged-in junior or content manager (JWT + role checked
    against the users table).
    """
    if not _is_uuid(job_id):
        raise HTTPException(status_code=404, detail="המשרה לא נמצאה")
    try:
        res = (
            supabase.table("jobs")
            .select(
                "id, title, description, requirements, location, domain, scope, "
                "apply_url, published_at, is_active, company_id, " + _COMPANY_EMBED
            )
            .eq("id", job_id)
            .limit(1)
            .execute()
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"DB error (jobs lookup): {str(e)}")
    if not res.data:
        raise HTTPException(status_code=404, detail="המשרה לא נמצאה")

    job = dict(res.data[0])
    company = job.pop("companies", None) or {}
    job["company_name"] = company.get("name")

    return {"job": job, "response_stats": company_response_stats(company)}


# ── Interview Simulator (Tasks #75/#76 — US 4.1.1 / US 4.1.2) ───────────────

# ── Shared error-mapping helper ───────────────────────────────────────────────

def _map_interview_llm_error(e: LLMError) -> HTTPException:
    """Mirror the /api/jobs/summarize status-code mapping for LLMError."""
    status = 429 if e.status_code == 429 else 502
    return HTTPException(status_code=status, detail=str(e))


def _map_db_error(e: Exception) -> HTTPException:
    """Map Postgres error codes to HTTP status codes (same convention as Task 61)."""
    err = str(e).lower()
    if "22p02" in err or "invalid input syntax" in err:
        return HTTPException(status_code=422, detail=f"Invalid input: {str(e)}")
    if "23503" in err or "foreign" in err:
        return HTTPException(status_code=400, detail=f"FK violation: {str(e)}")
    return HTTPException(status_code=500, detail=f"DB error: {str(e)}")


# ── Request / response models ─────────────────────────────────────────────────

class TailoredStartRequest(BaseModel):
    application_id: str

    @field_validator("application_id")
    @classmethod
    def validate_uuid(cls, v: str) -> str:
        try:
            uuid.UUID(v)
        except ValueError:
            raise ValueError("application_id must be a valid UUID")
        return v


class GeneralStartRequest(BaseModel):
    domain: Literal["Frontend", "Backend", "QA", "Fullstack"]


class FeedbackRequest(BaseModel):
    mode: Literal["tailored", "general"]
    application_id: Optional[str] = None
    domain: Optional[Literal["Frontend", "Backend", "QA", "Fullstack"]] = None
    job_title: Optional[str] = None
    questions: list[InterviewQuestion]
    answers: list[str]

    @field_validator("application_id")
    @classmethod
    def validate_app_uuid(cls, v: Optional[str]) -> Optional[str]:
        if v is not None:
            try:
                uuid.UUID(v)
            except ValueError:
                raise ValueError("application_id must be a valid UUID")
        return v

    @field_validator("questions")
    @classmethod
    def validate_question_count(cls, v: list) -> list:
        if len(v) != 5:
            raise ValueError("questions must contain exactly 5 items")
        return v

    @field_validator("answers")
    @classmethod
    def validate_answers(cls, v: list[str]) -> list[str]:
        if len(v) != 5:
            raise ValueError("answers must contain exactly 5 items")
        for i, a in enumerate(v):
            if not a.strip():
                raise ValueError(f"answer at index {i} must not be blank")
        return v

    @model_validator(mode="after")
    def cross_validate_mode_fields(self) -> "FeedbackRequest":
        if self.mode == "tailored" and not self.application_id:
            raise ValueError(
                "application_id is required when mode is 'tailored'"
            )
        if self.mode == "general" and not self.domain:
            raise ValueError(
                "domain is required when mode is 'general'"
            )
        return self


# ── Helper: fetch and authorise application ───────────────────────────────────

def _fetch_authorised_application(
    application_id: str,
    current_user_id: str,
) -> dict:
    """
    Fetch the application row and enforce ownership + status == 'interview'.

    Returns the application dict on success.
    Raises 404 / 403 / 400 as appropriate.
    """
    try:
        res = (
            supabase.table("applications")
            .select("*")
            .eq("id", application_id)
            .limit(1)
            .execute()
        )
    except Exception as e:
        raise _map_db_error(e)

    if not res.data:
        raise HTTPException(status_code=404, detail="Application not found")

    app_row = res.data[0]

    if app_row.get("user_id") != current_user_id:
        raise HTTPException(status_code=403, detail="Access denied")

    if app_row.get("status") != "interview":
        raise HTTPException(
            status_code=400,
            detail=(
                "Interview simulation is only available for applications with "
                "status 'interview'. "
                f"Current status: '{app_row.get('status')}'."
            ),
        )

    return app_row


# ── POST /api/interviews/tailored/start ──────────────────────────────────────

@app.post("/api/interviews/tailored/start")
def start_tailored_interview(
    body: TailoredStartRequest,
    current_user_id: str = Depends(get_current_user_id),
    _rl: None = Depends(ai_rate_limit),
):
    """
    US 4.1.1 — Start a tailored mock interview for an application that has
    been invited to interview (status == 'interview').
    """
    app_row = _fetch_authorised_application(body.application_id, current_user_id)

    # ── Build job_context ────────────────────────────────────────────────────
    job_context: dict = {
        "job_title":       app_row.get("job_title"),
        "job_description": app_row.get("job_description"),
        "personal_notes":  app_row.get("personal_notes"),
    }
    company_name: Optional[str] = None

    # Optional enrichment from jobs table.
    if app_row.get("job_id"):
        try:
            job_res = (
                supabase.table("jobs")
                .select(
                    "title, description, requirements, technologies, "
                    "domain, experience_level, category"
                )
                .eq("id", app_row["job_id"])
                .limit(1)
                .execute()
            )
            if job_res.data:
                job_row = job_res.data[0]
                job_context.update({
                    "job_title":       job_row.get("title") or job_context.get("job_title"),
                    "job_description": job_row.get("description"),
                    "requirements":    job_row.get("requirements"),
                    "technologies":    job_row.get("technologies"),
                    "domain":          job_row.get("domain"),
                    "experience_level": job_row.get("experience_level"),
                    "category":        job_row.get("category"),
                })
        except Exception:
            # Gracefully skip if the jobs row is missing or inaccessible.
            pass

    # Optional company name lookup.
    if app_row.get("company_id"):
        try:
            co_res = (
                supabase.table("companies")
                .select("name")
                .eq("id", app_row["company_id"])
                .limit(1)
                .execute()
            )
            if co_res.data:
                company_name = co_res.data[0].get("name")
                job_context["company_name"] = company_name
        except Exception:
            pass

    # ── Generate questions ───────────────────────────────────────────────────
    try:
        questions = generate_tailored_questions(job_context)
    except LLMError as e:
        raise _map_interview_llm_error(e)
    except (InterviewParseError, InterviewValidationError) as e:
        raise HTTPException(status_code=502, detail=str(e))

    return {
        "mode":           "tailored",
        "application_id": body.application_id,
        "job_title":      job_context.get("job_title"),
        "company_name":   company_name,
        "questions":      [q.model_dump() for q in questions],
    }


# ── POST /api/interviews/general/start ───────────────────────────────────────

@app.post("/api/interviews/general/start")
def start_general_interview(
    body: GeneralStartRequest,
    current_user_id: str = Depends(get_current_user_id),
    _rl: None = Depends(ai_rate_limit),
):
    """
    US 4.1.2 — Start a general mock interview for a given domain.
    No DB query or status check required.
    """
    try:
        questions = generate_general_questions(body.domain)
    except LLMError as e:
        raise _map_interview_llm_error(e)
    except (InterviewParseError, InterviewValidationError) as e:
        raise HTTPException(status_code=502, detail=str(e))

    return {
        "mode":      "general",
        "domain":    body.domain,
        "questions": [q.model_dump() for q in questions],
    }


# ── POST /api/interviews/feedback ────────────────────────────────────────────

@app.post("/api/interviews/feedback")
def submit_interview_feedback(
    body: FeedbackRequest,
    current_user_id: str = Depends(get_current_user_id),
    _rl: None = Depends(ai_rate_limit),
):
    """
    Generate AI feedback for a completed mock interview session.

    Tailored mode: re-verifies ownership + status, persists feedback to DB.
    General mode: stateless — no DB reads or writes.
    """
    questions_as_dicts = [q.model_dump() for q in body.questions]
    answers = body.answers

    if body.mode == "tailored":
        # Re-verify ownership and status before calling Gemini.
        app_row = _fetch_authorised_application(body.application_id, current_user_id)

        job_title = body.job_title or app_row.get("job_title")

        try:
            feedback = generate_interview_feedback(
                mode="tailored",
                questions=questions_as_dicts,
                answers=answers,
                job_title=job_title,
            )
        except LLMError as e:
            raise _map_interview_llm_error(e)
        except (InterviewParseError, InterviewValidationError) as e:
            raise HTTPException(status_code=502, detail=str(e))

        # Persist feedback JSON to applications.interview_feedback.
        feedback_json = json.dumps(feedback.model_dump(), ensure_ascii=False)
        try:
            supabase.table("applications").update(
                {"interview_feedback": feedback_json}
            ).eq("id", body.application_id).eq("user_id", current_user_id).execute()
        except Exception as e:
            raise _map_db_error(e)

        return {
            "mode":           "tailored",
            "application_id": body.application_id,
            "feedback":       feedback.model_dump(),
            "saved":          True,
        }

    else:  # general
        try:
            feedback = generate_interview_feedback(
                mode="general",
                questions=questions_as_dicts,
                answers=answers,
                domain=body.domain,
            )
        except LLMError as e:
            raise _map_interview_llm_error(e)
        except (InterviewParseError, InterviewValidationError) as e:
            raise HTTPException(status_code=502, detail=str(e))

        return {
            "mode":     "general",
            "domain":   body.domain,
            "feedback": feedback.model_dump(),
            "saved":    False,
        }
