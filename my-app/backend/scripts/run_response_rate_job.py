"""
Runs the daily response-rate job once, now (it normally runs on RESPONSE_RATE_CRON).

  - marks 'sent' applications older than 30 days as 'no_response'
  - recomputes the interview rate of every company with 5+ applications

Requires migrations/add_response_rate_job.sql to have been run in Supabase.

    docker exec juniortech_backend python scripts/run_response_rate_job.py
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import main  # noqa: E402  (reuses the configured Supabase client)
from services.response_rate_job import run_response_rate_job  # noqa: E402


if __name__ == "__main__":
    print(json.dumps(run_response_rate_job(main.supabase), ensure_ascii=False, indent=2))
