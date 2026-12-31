"""
Runs the external job scraper once (it normally runs on JOB_SCRAPE_CRON).

    docker exec juniortech_backend python scripts/run_job_scraper.py [--dry-run]

--dry-run fetches and classifies but writes nothing to the database.
Requires migrations/add_jobs_source_columns.sql to have been run in Supabase.
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import main  # noqa: E402  (reuses the configured Supabase client)
from services.job_scraper import run_job_scraper  # noqa: E402

parser = argparse.ArgumentParser(description="Fetch external junior jobs into the jobs table")
parser.add_argument("--dry-run", action="store_true", help="classify only; nothing is written")
args = parser.parse_args()

if __name__ == "__main__":
    print(json.dumps(run_job_scraper(main.supabase, dry_run=args.dry_run),
                     ensure_ascii=False, indent=2))
