from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv
from supabase import create_client, Client
from pydantic import BaseModel, EmailStr, HttpUrl, field_validator
from passlib.context import CryptContext
from jose import jwt
from datetime import datetime, timedelta, timezone
from typing import Optional
import os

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

# Fix SSL for NetFree / corporate proxy
import httpx
if SUPABASE_URL and isinstance(supabase.postgrest.session, httpx.Client):
    supabase.postgrest.session = httpx.Client(
        base_url=str(supabase.postgrest.session.base_url),
        headers=dict(supabase.postgrest.session.headers),
        verify=False,
    )

# Password hashing
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# JWT config (task 55)
JWT_SECRET       = os.getenv("JWT_SECRET", "change-me")
JWT_ALGORITHM    = "HS256"
JWT_EXPIRES_DAYS = int(os.getenv("JWT_EXPIRES_IN", "7d").replace("d", ""))


def create_access_token(user_id: str, role: str) -> str:
    payload = {
        "sub":  user_id,
        "role": role,
        "exp":  datetime.now(timezone.utc) + timedelta(days=JWT_EXPIRES_DAYS),
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)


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
class LoginRequest(BaseModel):
    email: EmailStr
    password: str


@app.post("/api/auth/login")
def login(body: LoginRequest):
    """
    Validates email + password.
    Returns a signed JWT and user role on success.
    Returns 401 on wrong email or password (never 500).
    """
    result = (
        supabase.table("users")
        .select("id, full_name, email, hashed_password, role")
        .eq("email", body.email)
        .execute()
    )

    # Email not found ? 401 not 500
    if not result.data:
        raise HTTPException(status_code=401, detail="אימייל או סיסמא שגויים")

    user = result.data[0]

    if not pwd_context.verify(body.password, user["hashed_password"]):
        raise HTTPException(status_code=401, detail="אימייל או סיסמא שגויים")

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
def summarize_job(body: SummarizeRequest) -> dict:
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