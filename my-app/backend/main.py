from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv
from supabase import create_client, Client
import os

load_dotenv()

app = FastAPI(title="JuniorTech API")

# ─── CORS ────────────────────────────────────────────────────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:3000", "http://localhost:8001"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ─── Supabase client ─────────────────────────────────────────────────────────
SUPABASE_URL: str = os.getenv("SUPABASE_URL", "")
SUPABASE_KEY: str = os.getenv("SUPABASE_KEY", "")

supabase: Client = create_client(SUPABASE_URL, SUPABASE_KEY)


# ─── Health check ─────────────────────────────────────────────────────────────
@app.get("/health")
def health_check():
    """
    Checks that the server is running and can reach Supabase.
    Returns status: ok if everything is healthy.
    """
    try:
        # Lightweight query just to verify the DB connection
        supabase.table("users").select("id").limit(1).execute()
        db_status = "connected"
    except Exception as e:
        db_status = f"error: {str(e)}"

    return {
        "status": "ok",
        "server": "JuniorTech Backend",
        "database": db_status,
    }


# ─── System stats (S1 – landing page live counter) ───────────────────────────
@app.get("/api/system/stats")
def get_system_stats():
    """
    Returns live system stats for display on the S1 landing page.
    - active_jobs:      number of currently active job listings
    - total_users:      number of registered users
    - total_companies:  number of companies in the system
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
            "active_jobs":      active_jobs.count,
            "total_users":      total_users.count,
            "total_companies":  total_companies.count,
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Could not fetch stats: {str(e)}")
