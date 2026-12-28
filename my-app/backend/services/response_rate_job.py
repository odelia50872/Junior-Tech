"""
Daily response-rate job.

Every day (RESPONSE_RATE_CRON, default "0 7 * * *" UTC) the backend calls the
database function run_daily_response_rate_job(), defined in
migrations/add_response_rate_job.sql. That one call:
  1. marks applications in status 'sent' for more than 30 days as 'no_response';
  2. recomputes each company's interview rate (interview + offer / total),
     keeping it only for companies with 5+ applications.

All the work happens inside the database: the backend never fetches
applications or user ids. It only sends the call and logs the counts.
"""

import logging
import os
from typing import Any, Optional

logger = logging.getLogger("juniortech.response_rate_job")

RPC_NAME = "run_daily_response_rate_job"
NO_RESPONSE_AFTER_DAYS = 30
MIN_APPLICATIONS_FOR_STATS = 5
DEFAULT_CRON = "0 7 * * *"
_DISABLED_VALUES = {"", "off", "none", "disabled", "false", "0"}

_scheduler = None


def run_response_rate_job(client: Any) -> dict:
    """Runs the job once and returns {marked_no_response, companies_with_stats, ran_at}."""
    result = client.rpc(
        RPC_NAME,
        {
            "p_days": NO_RESPONSE_AFTER_DAYS,
            "p_min_applications": MIN_APPLICATIONS_FOR_STATS,
        },
    ).execute()
    summary = result.data if isinstance(result.data, dict) else {}
    logger.info(
        "Response-rate job done: %s applications marked no_response, %s companies with stats",
        summary.get("marked_no_response"),
        summary.get("companies_with_stats"),
    )
    return summary


def _safe_run(client: Any) -> None:
    # A failed run must not stop the scheduler; it tries again the next day.
    try:
        run_response_rate_job(client)
    except Exception:
        logger.exception("Response-rate job failed")


def start_response_rate_scheduler(client: Any, cron: Optional[str] = None):
    """
    Starts the daily schedule in the background. Returns the scheduler, or
    None when RESPONSE_RATE_CRON is set to "off" (or empty).
    """
    global _scheduler
    if _scheduler is not None:
        return _scheduler

    cron = os.getenv("RESPONSE_RATE_CRON", DEFAULT_CRON) if cron is None else cron
    if cron.strip().lower() in _DISABLED_VALUES:
        logger.info("Response-rate job is disabled (RESPONSE_RATE_CRON=%r)", cron)
        return None

    # Imported here so the tests and scripts can import main without APScheduler.
    from apscheduler.schedulers.background import BackgroundScheduler
    from apscheduler.triggers.cron import CronTrigger

    scheduler = BackgroundScheduler(timezone="UTC")
    scheduler.add_job(
        _safe_run,
        CronTrigger.from_crontab(cron.strip(), timezone="UTC"),
        args=[client],
        id="response_rate_job",
        max_instances=1,
        coalesce=True,
        misfire_grace_time=3600,
        replace_existing=True,
    )
    scheduler.start()
    _scheduler = scheduler
    logger.info("Response-rate job scheduled (cron %r, UTC)", cron)
    return scheduler


def stop_response_rate_scheduler() -> None:
    global _scheduler
    if _scheduler is not None:
        _scheduler.shutdown(wait=False)
        _scheduler = None
