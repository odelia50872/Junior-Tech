from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv
from supabase import create_client, Client
from pydantic import BaseModel, EmailStr, field_validator
from passlib.context import CryptContext
from jose import jwt
from datetime import datetime, timedelta, timezone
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