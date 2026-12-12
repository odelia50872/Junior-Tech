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
    allow_origins=["http://localhost:3000"],  # כתובת ה-React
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
    בודק שהשרת עולה ושיש תקשורת עם Supabase.
    מחזיר status: ok אם הכל תקין.
    """
    try:
        # שאילתה קלה לטבלת users — רק לוודא חיבור
        supabase.table("users").select("id").limit(1).execute()
        db_status = "connected"
    except Exception as e:
        db_status = f"error: {str(e)}"

    return {
        "status": "ok",
        "server": "JuniorTech Backend",
        "database": db_status,
    }
