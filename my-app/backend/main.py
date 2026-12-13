from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv
from supabase import create_client, Client
from pydantic import BaseModel, EmailStr
from passlib.context import CryptContext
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
