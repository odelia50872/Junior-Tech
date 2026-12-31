"""
Daily external job scraper (Task #84, US 6.1.1).
Every day (JOB_SCRAPE_CRON, default "0 6 * * *" UTC) the backend fetches
junior-friendly jobs from public external sources, classifies them into the
fields the board already filters on (domain / scope / experience level /
technologies), resolves or creates their company row, and upserts them into
the jobs table with source_url as the dedupe key.
A source that is down (network error, timeout, changed response shape) is
logged and skipped; the remaining sources are still processed.

Current sources (no account and no scraper framework needed):
  hiremetech  — GET https://hiremetech.com/api/jobs/search?title=junior
                (the public JSON API their own SPA calls; job detail pages
                hide the employer name for anonymous callers, so masked
                postings get a confidential-company placeholder row).
  hiringcafe  — GET https://hiringcafe.com/api/classic-search/initial-results
                ?query=junior (the public endpoint that renders their first
                results page; the apply link is their redirect route and the
                stable object id is used as the dedupe key).
"""
from __future__ import annotations

import html as html_lib
import logging
import os
import re
from datetime import datetime, timezone
from typing import Any, Optional

import httpx

logger = logging.getLogger("juniortech.job_scraper")

DEFAULT_CRON = "0 6 * * *"
_DISABLED_VALUES = {"", "off", "none", "disabled", "false", "0"}
DEFAULT_TIMEOUT_SECONDS = 20.0
DEFAULT_SOURCE_LIMIT = 100
_MAX_DESCRIPTION_CHARS = 4000
_UPSERT_BATCH = 50
_BROWSER_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)

DOMAINS = ("frontend", "backend", "fullstack", "mobile", "devops", "data", "qa", "design")
SCOPES = ("full_time", "part_time", "contract", "internship")
EXPERIENCE_LEVELS = ("junior", "intern", "mid", "senior", "other")

_DOMAIN_KEYWORDS = {
    "fullstack": ("fullstack", "full-stack", "full stack"),
    "frontend": ("frontend", "front-end", "front end", "react", "vue", "angular",
                 "javascript", "typescript"),
    "backend": ("backend", "back-end", "back end", "python", "java", "node",
                "django", "flask", "spring", ".net", "c#", "php", "laravel",
                "golang", "rust"),
    "mobile": ("android", "ios ", "mobile", "flutter", "react native", "swift",
               "kotlin"),
    "devops": ("devops", "kubernetes", "terraform", "sre", "infrastructure",
               "platform engineer", "mlops"),
    "data": ("data", "analyst", "analytics", "machine learning", "data scientist",
             "data engineer", "business intelligence"),
    "qa": ("qa", "quality assurance", "test automation", "sdet", "tester"),
    "design": ("designer", "ux", "ui/ux", "product design"),
}

_TECH_KEYWORDS = (
    "python", "javascript", "typescript", "react", "vue", "angular", "node.js",
    "express", "java", "spring", "c#", ".net", "php", "laravel", "sql",
    "postgresql", "postgres", "mongodb", "docker", "kubernetes", "terraform",
    "aws", "gcp", "azure", "git", "graphql", "rest api", "ci/cd", "linux",
    "django", "flask", "redis", "kafka", "spark", "pandas", "machine learning",
    "html", "css", "figma", "jenkins", "ansible",
)

_SCOPE_KEYWORDS = {
    "part_time": ("part-time", "part time"),
    "contract": ("contract", "freelance", "temporary"),
    "internship": ("intern", "apprentice", "student"),
    "full_time": ("full-time", "full time", "permanent"),
}

_SENIOR_PATTERNS = ("senior", "staff ", "lead ", "principal", "expert", "head of")
_JUNIOR_PATTERNS = ("junior", "entry level", "entry-level", "graduate",
                    "trainee", "associate", "0-2", "0–2", "no experience")
_INTERN_PATTERNS = ("intern", "apprentice", "student", "working student")

_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")

HIDDEN_COMPANY_NAME = "מעסיק חסוי"


class SourceUnavailable(Exception):
    """A single external source could not be fetched or understood."""

    def __init__(self, source: str, reason: str):
        self.source = source
        self.reason = reason
        super().__init__(f"Source '{source}' unavailable: {reason}")


class ScrapedJob:
    """One normalized posting, before classification."""

    def __init__(self, title: str, company: str, location: str, description: str,
                 apply_url: str, job_types: list[str] | None = None,
                 tags: list[str] | None = None, published_at: Optional[str] = None,
                 requirements: str = "", experience_hint: str = "",
                 external_id: str = ""):
        self.title = (title or "").strip()
        self.company = (company or "").strip()
        self.location = (location or "").strip() or "Remote"
        self.description = clean_text(description)
        self.apply_url = (apply_url or "").strip()
        self.job_types = [t for t in (job_types or []) if t]
        self.tags = [t for t in (tags or []) if t]
        self.published_at = published_at
        self.requirements = clean_text(requirements)
        self.experience_hint = (experience_hint or "").strip()
        self.external_id = (external_id or "").strip()


def clean_text(text: str) -> str:
    """HTML → plain text, whitespace collapsed, length capped."""
    text = html_lib.unescape(_TAG_RE.sub(" ", text or ""))
    text = _WS_RE.sub(" ", text).strip()
    text = re.sub(r"\s+([.,;:!?%])", r"\1", text)
    return text[:_MAX_DESCRIPTION_CHARS]


def _haystack(*parts: str) -> str:
    return " ".join(p for p in parts if p).lower()


def classify_domain(title: str, tags=None, description: str = "") -> str:
    text = _haystack(title, " ".join(tags or []), description[:600])
    for domain in DOMAINS:
        for keyword in _DOMAIN_KEYWORDS[domain]:
            if keyword in text:
                return domain
    return "other"


def classify_scope(job_types=None, title: str = "") -> str:
    text = _haystack(" ".join(job_types or []), title)
    for scope in ("part_time", "contract", "internship", "full_time"):
        for keyword in _SCOPE_KEYWORDS[scope]:
            if keyword in text:
                return scope
    return "full_time"


def classify_experience(title: str, description: str = "", hint: str = "") -> str:
    hint = hint.lower()
    if "entry" in hint or "junior" in hint:
        return "junior"
    if "intern" in hint:
        return "intern"
    if "senior" in hint or "lead" in hint or "principal" in hint or "staff" in hint:
        return "senior"
    if "mid" in hint:
        return "mid"
    text = _haystack(title, description[:400])
    if any(p in text for p in _SENIOR_PATTERNS):
        return "senior"
    if any(p in text for p in _INTERN_PATTERNS):
        return "intern"
    if any(p in text for p in _JUNIOR_PATTERNS):
        return "junior"
    return "other"


def classify_technologies(title: str, tags=None, description: str = "") -> list[str]:
    text = _haystack(title, " ".join(tags or []), description[:2000])
    found = [tech for tech in _TECH_KEYWORDS if tech in text]
    return sorted(set(found))


def _is_junior_friendly(scraped: ScrapedJob) -> bool:
    return classify_experience(scraped.title, scraped.description,
                               scraped.experience_hint) in ("junior", "intern")


class _HttpSource:
    """Base class: subclasses implement parse(payload) → list[ScrapedJob]."""

    name = ""
    url = ""
    params: dict[str, str] = {}
    headers: dict[str, str] = {}

    def __init__(self, url: Optional[str] = None, limit: int = DEFAULT_SOURCE_LIMIT):
        self.url = url or self.url
        self.limit = limit

    def fetch(self, client: httpx.Client) -> list[ScrapedJob]:
        try:
            response = client.get(self.url, params=self.params, headers=self.headers)
        except httpx.TimeoutException as exc:
            raise SourceUnavailable(self.name, f"timeout: {exc}") from exc
        except httpx.RequestError as exc:
            raise SourceUnavailable(self.name, f"network error: {exc}") from exc
        if response.status_code in (401, 403, 429):
            raise SourceUnavailable(self.name, f"blocked (HTTP {response.status_code})")
        if response.status_code != 200:
            raise SourceUnavailable(self.name, f"HTTP {response.status_code}")
        try:
            payload = response.json()
        except ValueError as exc:
            raise SourceUnavailable(self.name, f"non-JSON response: {exc}") from exc
        try:
            jobs = self.parse(payload)
        except (KeyError, IndexError, TypeError, AttributeError) as exc:
            raise SourceUnavailable(self.name, f"unexpected response structure: {exc}") from exc
        if not isinstance(jobs, list):
            raise SourceUnavailable(self.name, "unexpected response structure")
        return jobs[: self.limit]

    def parse(self, payload: dict) -> list[ScrapedJob]:
        raise NotImplementedError


class HiremetechSource(_HttpSource):
    """hiremetech.com public jobs search API (no key)."""

    name = "hiremetech"
    url = "https://hiremetech.com/api/jobs/search"
    params = {"title": "junior", "limit": str(DEFAULT_SOURCE_LIMIT)}
    headers = {"Accept": "application/json", "Accept-Language": "he,en;q=0.9"}

    @staticmethod
    def _location(item: dict) -> str:
        location = item.get("location") or {}
        basic = location.get("basic") or {}
        text = basic.get("display_name") or basic.get("city") or location.get("city")
        if text:
            return str(text)
        work_model = location.get("work_model") or {}
        if work_model.get("is_remote"):
            return "Remote"
        return str(location.get("country") or "Remote")

    def parse(self, payload: dict) -> list[ScrapedJob]:
        jobs = []
        for item in payload["jobs"]:
            company = (item.get("company_name")
                       or (item.get("company") or {}).get("name")
                       or HIDDEN_COMPANY_NAME)
            employment = item.get("employment_type") or ""
            experience = item.get("experience") or {}
            level = ""
            if isinstance(experience, dict):
                level = str(experience.get("level") or "") or str(item.get("ai_level") or "")
            elif item.get("ai_level"):
                level = str(item["ai_level"])
            jobs.append(ScrapedJob(
                title=item.get("title") or "",
                company=company,
                location=self._location(item),
                description=item.get("description") or "",
                apply_url=item.get("apply_url") or item.get("job_url") or "",
                job_types=[employment] if employment else [],
                tags=list(item.get("tech_stack") or item.get("skills") or []),
                published_at=item.get("first_seen_at") or item.get("posted_date"),
                requirements=item.get("requirements") or "",
                experience_hint=level,
                external_id=str(item.get("id") or ""),
            ))
        return jobs


class HiringCafeSource(_HttpSource):
    """hiringcafe.com public classic-search results endpoint (no key)."""

    name = "hiringcafe"
    url = "https://hiringcafe.com/api/classic-search/initial-results"
    params = {"query": "junior"}
    headers = {"Accept": "application/json", "Referer": "https://hiringcafe.com/"}

    @staticmethod
    def _apply_url(hit: dict) -> str:
        url = (hit.get("apply_url") or "").strip()
        if url.startswith("http"):
            return url
        if url.startswith("/"):
            return "https://hiringcafe.com" + url
        return ""

    def parse(self, payload: dict) -> list[ScrapedJob]:
        jobs = []
        for hit in payload["hits"]:
            info = hit.get("job_information") or {}
            v5 = hit.get("v5_processed_job_data") or {}
            title = info.get("title") or v5.get("core_job_title") or ""
            company = v5.get("company_name") or ""
            commitment = v5.get("commitment") or []
            workplace = v5.get("workplace_type") or ""
            seniority = v5.get("seniority_level") or ""
            published = v5.get("estimated_publish_date") or ""
            location = v5.get("formatted_workplace_location") or (
                "Remote" if hit.get("isRemote") else "Remote")
            description = " ".join(part for part in (
                title, f"at {company}" if company else "", location,
                workplace, " ".join(commitment),
                f"Seniority: {seniority}" if seniority else "",
                v5.get("company_tagline") or "",
            ) if part)
            jobs.append(ScrapedJob(
                title=title,
                company=company,
                location=location,
                description=description,
                apply_url=self._apply_url(hit),
                job_types=list(commitment),
                tags=[],
                published_at=published,
                requirements="",
                experience_hint=seniority,
                external_id=str(hit.get("id") or hit.get("objectID") or ""),
            ))
        return jobs


SOURCES = {source.name: source for source in (HiremetechSource(), HiringCafeSource())}


def selected_source_names(env: Optional[dict] = None) -> list[str]:
    raw = (env or os.environ).get("JOB_SCRAPE_SOURCES", "")
    names = [n.strip().lower() for n in raw.split(",") if n.strip()]
    return names or list(SOURCES)


def _escape_like(value: str) -> str:
    return (value.replace("\\", "\\\\")
            .replace("%", "\\%").replace("_", "\\_").replace("*", "\\*"))


def _company_id(client: Any, name: str, cache: dict) -> Optional[str]:
    if not name:
        return None
    key = name.casefold()
    if key in cache:
        return cache[key]
    company_id = None
    try:
        found = (client.table("companies").select("id")
                 .ilike("name", _escape_like(name)).limit(1).execute())
        rows = getattr(found, "data", None) or []
        if rows:
            company_id = rows[0].get("id")
        else:
            created = client.table("companies").insert({"name": name}).execute()
            created_rows = getattr(created, "data", None) or []
            if created_rows:
                company_id = created_rows[0].get("id")
    except Exception as exc:
        logger.warning("Company '%s' could not be resolved: %s", name, exc)
    cache[key] = company_id
    return company_id


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _source_url(scraped: ScrapedJob, source_name: str) -> str:
    if scraped.apply_url:
        return scraped.apply_url
    if scraped.external_id:
        return f"{source_name}:{scraped.external_id}"
    return f"{source_name}:{scraped.title}|{scraped.company}"


def _row_for(scraped: ScrapedJob, source_name: str, company_id: Optional[str]) -> Optional[dict]:
    domain = classify_domain(scraped.title, scraped.tags, scraped.description)
    techs = classify_technologies(scraped.title, scraped.tags, scraped.description)
    return {
        "title": scraped.title,
        "description": scraped.description,
        "requirements": scraped.requirements or ", ".join(techs),
        "location": scraped.location,
        "domain": domain,
        "scope": classify_scope(scraped.job_types, scraped.title),
        "category": domain,
        "experience_level": classify_experience(
            scraped.title, scraped.description, scraped.experience_hint),
        "technologies": ", ".join(techs),
        "source": source_name,
        "source_url": _source_url(scraped, source_name),
        "apply_url": scraped.apply_url,
        "company_id": company_id,
        "is_active": True,
        "published_at": scraped.published_at or _now_iso(),
    }


def run_job_scraper(client: Any, sources: Optional[list] = None,
                    dry_run: bool = False, junior_only: Optional[bool] = None,
                    timeout_seconds: Optional[float] = None) -> dict:
    """
    Fetches, classifies and stores jobs from every configured source.
    Returns a per-source summary; a failed source never stops the others.
    """
    if sources is None:
        sources = [SOURCES[name] for name in selected_source_names() if name in SOURCES]
    if junior_only is None:
        junior_only = os.getenv("JOB_SCRAPE_JUNIOR_ONLY", "true").strip().lower() not in ("0", "false", "off")
    timeout = httpx.Timeout(connect=10.0,
                            read=timeout_seconds or float(os.getenv("JOB_SCRAPE_TIMEOUT_SECONDS", DEFAULT_TIMEOUT_SECONDS)),
                            write=5.0, pool=5.0)
    summary: dict[str, Any] = {"ran_at": _now_iso(), "dry_run": dry_run,
                               "inserted": 0, "skipped_existing": 0, "sources": {}}
    company_cache: dict[str, Optional[str]] = {}
    with httpx.Client(timeout=timeout, follow_redirects=True,
                      headers={"User-Agent": _BROWSER_UA,
                               "Accept-Language": "he,en;q=0.9"}) as http:
        for source in sources:
            status: dict[str, Any] = {"status": "ok"}
            try:
                scraped_jobs = source.fetch(http)
            except SourceUnavailable as exc:
                logger.error("Job source failed: %s", exc)
                status.update(status="failed", error=str(exc), fetched=0, inserted=0)
                summary["sources"][source.name] = status
                continue
            rows: list[dict] = []
            seen_urls: set[str] = set()
            status["fetched"] = len(scraped_jobs)
            for scraped in scraped_jobs:
                if not scraped.title or not scraped.company:
                    status["skipped_invalid"] = status.get("skipped_invalid", 0) + 1
                    continue
                key = _source_url(scraped, source.name)
                if key in seen_urls:
                    status["skipped_duplicates"] = status.get("skipped_duplicates", 0) + 1
                    continue
                if junior_only and not _is_junior_friendly(scraped):
                    status["skipped_not_junior"] = status.get("skipped_not_junior", 0) + 1
                    continue
                seen_urls.add(key)
                company_id = None if dry_run else _company_id(client, scraped.company, company_cache)
                rows.append(_row_for(scraped, source.name, company_id))
            status["classified"] = len(rows)
            if not dry_run and rows:
                inserted = 0
                for start in range(0, len(rows), _UPSERT_BATCH):
                    batch = rows[start:start + _UPSERT_BATCH]
                    try:
                        result = (client.table("jobs")
                                  .upsert(batch, on_conflict="source_url",
                                          ignore_duplicates=True).execute())
                        inserted += len(getattr(result, "data", None) or [])
                    except Exception as exc:
                        logger.error("Job upsert for source '%s' failed: %s",
                                     source.name, exc)
                        status["status"] = "partial"
                        status["error"] = str(exc)
                        break
                summary["inserted"] += inserted
                status["inserted"] = inserted
            elif dry_run:
                status["inserted"] = 0
            summary["sources"][source.name] = status
            logger.info("Job source '%s': %s", source.name, status)
    return summary


_scheduler = None


def _safe_run(client: Any) -> None:
    try:
        run_job_scraper(client)
    except Exception:
        logger.exception("Job scraper failed")


def start_job_scraper_scheduler(client: Any, cron: Optional[str] = None):
    """Schedules the scraper on JOB_SCRAPE_CRON; "off" disables it."""
    global _scheduler
    if _scheduler is not None:
        return _scheduler
    cron = os.getenv("JOB_SCRAPE_CRON", DEFAULT_CRON) if cron is None else cron
    if cron.strip().lower() in _DISABLED_VALUES:
        logger.info("Job scraper is disabled (JOB_SCRAPE_CRON=%r)", cron)
        return None
    from apscheduler.schedulers.background import BackgroundScheduler
    from apscheduler.triggers.cron import CronTrigger

    scheduler = BackgroundScheduler(timezone="UTC")
    scheduler.add_job(
        _safe_run,
        CronTrigger.from_crontab(cron.strip(), timezone="UTC"),
        args=[client],
        id="job_scraper",
        max_instances=1,
        coalesce=True,
        misfire_grace_time=3600,
        replace_existing=True,
    )
    scheduler.start()
    _scheduler = scheduler
    logger.info("Job scraper scheduled (cron %r, UTC)", cron)
    return scheduler


def stop_job_scraper_scheduler() -> None:
    global _scheduler
    if _scheduler is not None:
        _scheduler.shutdown(wait=False)
        _scheduler = None
