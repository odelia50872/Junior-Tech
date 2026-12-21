from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv
from supabase import create_client, Client
from pydantic import BaseModel, EmailStr
from passlib.context import CryptContext
from typing import Optional
import os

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
SUPABASE_URL: str = os.getenv("SUPABASE_URL", "")
SUPABASE_KEY: str = os.getenv("SUPABASE_KEY", "")

supabase: Client = create_client(SUPABASE_URL, SUPABASE_KEY)

# Fix SSL for NetFree / corporate proxy — patch the internal httpx session
import httpx
supabase.postgrest.session = httpx.Client(
    base_url=supabase.postgrest.session.base_url,
    headers=dict(supabase.postgrest.session.headers),
    verify=False,
)

# Password hashing
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


# ── Health check ──────────────────────────────────────────────────────────────
@app.get("/health")
def health_check():
    """
    Checks that the server is running and can reach Supabase.
    Returns status: ok if everything is healthy.
    """
    try:
        supabase.table("users").select("id").limit(1).execute()
        db_status = "connected"
    except Exception as e:
        db_status = f"error: {str(e)}"

    return {
        "status": "ok",
        "server": "JuniorTech Backend",
        "database": db_status,
    }


# ── System stats (בת 1) ───────────────────────────────────────────────────────
@app.get("/api/system/stats")
def get_system_stats():
    """
    Returns live system stats for display on the S1 landing page.
    """
    try:
        active_jobs = supabase.table("jobs") \
            .select("id", count="exact") \
            .eq("is_active", True) \
            .execute()
        total_users = supabase.table("users") \
            .select("id", count="exact") \
            .execute()
        total_companies = supabase.table("companies") \
            .select("id", count="exact") \
            .execute()
        return {
            "active_jobs":     active_jobs.count,
            "total_users":     total_users.count,
            "total_companies": total_companies.count,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Could not fetch stats: {str(e)}")


# ── Login (בת 3) ──────────────────────────────────────────────────────────────
class LoginRequest(BaseModel):
    email: EmailStr
    password: str


@app.post("/api/auth/login")
def login(body: LoginRequest):
    """
    Validates email + password against the users table in Supabase.
    Returns user details on success, 401 on failure.
    """
    result = (
        supabase.table("users")
        .select("id, full_name, email, hashed_password, career_stage")
        .eq("email", body.email)
        .single()
        .execute()
    )

    user = result.data

    if not user:
        raise HTTPException(status_code=401, detail="אימייל או סיסמה שגויים")

    if not pwd_context.verify(body.password, user["hashed_password"]):
        raise HTTPException(status_code=401, detail="אימייל או סיסמה שגויים")

    return {
        "message": "התחברת בהצלחה",
        "user": {
            "id": user["id"],
            "full_name": user["full_name"],
            "email": user["email"],
            "career_stage": user["career_stage"],
        },
    }


# ── Register (בת 2) ──────────────────────────────────────────────────────────
class RegisterRequest(BaseModel):
    full_name: str
    email: EmailStr
    password: str
    career_stage: str


@app.post("/api/auth/register", status_code=201)
def register(body: RegisterRequest):
    """
    Creates a new user in Supabase.
    Returns the new user's id and full_name on success.
    HTTP 409 — email already exists.
    HTTP 500 — unexpected DB error.
    """
    # Check if email already exists
    existing = (
        supabase.table("users")
        .select("id")
        .eq("email", body.email)
        .execute()
    )
    if existing.data:
        raise HTTPException(status_code=409, detail="האימייל כבר רשום במערכת")

    hashed = pwd_context.hash(body.password)

    try:
        result = (
            supabase.table("users")
            .insert({
                "full_name":       body.full_name,
                "email":           body.email,
                "hashed_password": hashed,
                "career_stage":    body.career_stage,
            })
            .execute()
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"שגיאה ביצירת המשתמש: {str(e)}")

    user = result.data[0]
    return {
        "message":  "נרשמת בהצלחה",
        "user": {
            "id":           user["id"],
            "full_name":    user["full_name"],
            "email":        user["email"],
            "career_stage": user["career_stage"],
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
    """
    Updates the category field of an existing job.

    Path param : job_id  — UUID of the job record in Supabase.
    Body       : { "category": "<value>" }  — must be one of VALID_CATEGORIES.

    Returns the full updated job record on success.
    HTTP 400 — invalid / missing category value.
    HTTP 404 — job_id not found in the jobs table.
    HTTP 500 — unexpected DB / server error.
    """
    # ── 1. Validate category value ───────────────────────────────────────────
    category = body.category.strip().lower() if body.category else ""
    if not category or category not in VALID_CATEGORIES:
        raise HTTPException(
            status_code=400,
            detail=(
                f"ערך קטגוריה לא תקין: '{body.category}'. "
                f"ערכים מותרים: {', '.join(VALID_CATEGORIES)}"
            ),
        )

    # ── 2. Verify the job exists ─────────────────────────────────────────────
    try:
        existing = (
            supabase.table("jobs")
            .select("id")
            .eq("id", job_id)
            .single()
            .execute()
        )
    except Exception as e:
        # supabase-py raises an exception when .single() finds no row
        err_msg = str(e).lower()
        if "no rows" in err_msg or "pgrst116" in err_msg or "json" in err_msg:
            raise HTTPException(
                status_code=404,
                detail=f"משרה עם מזהה {job_id} לא נמצאה"
            )
        raise HTTPException(
            status_code=500,
            detail=f"שגיאה בגישה למסד הנתונים: {str(e)}"
        )

    if not existing.data:
        raise HTTPException(
            status_code=404,
            detail=f"משרה עם מזהה {job_id} לא נמצאה"
        )

    # ── 3. Perform the update ────────────────────────────────────────────────
    try:
        result = (
            supabase.table("jobs")
            .update({"category": category})
            .eq("id", job_id)
            .execute()
        )
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"עדכון הקטגוריה נכשל: {str(e)}"
        )

    if not result.data:
        raise HTTPException(
            status_code=500,
            detail="עדכון הקטגוריה לא הצליח — לא הוחזרו נתונים"
        )

    return {
        "message": "הקטגוריה עודכנה בהצלחה",
        "job": result.data[0],
    }


@app.get("/api/jobs/categories")
def get_valid_categories():
    """
    Returns the list of allowed category values.
    The frontend uses this to populate the category selector dynamically.
    """
    return {"categories": VALID_CATEGORIES}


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
