# JuniorTech

A career management platform built for junior developers entering the tech industry.

JuniorTech centralizes junior-friendly job listings, a personal application tracker, AI-powered job summarization, interview simulation, and company response-rate data — all in one place.

---

## Table of Contents

- [Overview](#overview)
- [Architecture](#architecture)
- [Deployment & Clean Setup](#deployment--clean-setup)
- [Environment Variables](#environment-variables)
- [Running with Docker](#running-with-docker)
- [Automated Job Scraping](#automated-job-scraping)
- [Rate Limiting](#rate-limiting)
- [Services](#services)
- [Project Structure](#project-structure)
- [Git Workflow](#git-workflow)

---

## Overview

**Two user types:**
- **Junior** – searches jobs, tracks applications, runs AI summaries, practices interview simulations.
- **Content Manager** – publishes, edits and removes job listings, articles, and meetups.

**Core features:**
1. Job board filtered to junior-level positions (no prior experience required)
2. Automated job scraping from external sources (daily schedule)
3. AI job summarization via Gemini API — paste a URL, get bullet-point requirements in under 5 seconds
4. Personal application tracker with status flow: Sent → Interview Invited → Offer / Rejected / No Response
5. AI interview simulation (5 questions, technical + behavioral) tailored to the job, with saved feedback
6. Company response-rate stats computed anonymously from all users' trackers
7. Content hub — articles, research, and upcoming meetups

---

## Architecture

```
my-app/
├── frontend/        # React SPA (Vite)
├── backend/         # FastAPI (Python 3.11)
├── docker-compose.yml
├── .env             # local secrets (never committed)
└── .env.example     # variable names with safe defaults
```

The backend exposes a REST API consumed by the frontend. Both services run in Docker containers and communicate over an internal Docker network. PostgreSQL is provided externally via Supabase.

---

## Deployment & Clean Setup

This section covers everything needed to run JuniorTech from scratch on any machine — no prior state assumed.

### Prerequisites

| Tool | Version | Notes |
|---|---|---|
| [Docker Desktop](https://www.docker.com/products/docker-desktop/) | 4.x + | Includes Docker Compose v2 |
| [Supabase](https://supabase.com/) project | — | Provides PostgreSQL + Auth |
| [Google Gemini API key](https://ai.google.dev/) | — | Required for AI summarization and interview simulation |

### 1. Clone and configure

```bash
git clone <repo-url>
cd my-app
cp .env.example .env
```

Open `.env` and fill in every value that still contains a placeholder (`xxxx`, `your_…`, `replace_…`). The required keys are:

| Variable | Where to find it |
|---|---|
| `SUPABASE_URL` | Supabase Dashboard → Settings → API → Project URL |
| `SUPABASE_KEY` | Supabase Dashboard → Settings → API → `anon` public key |
| `SUPABASE_SERVICE_ROLE_KEY` | Supabase Dashboard → Settings → API → `service_role` key |
| `DATABASE_URL` | Supabase Dashboard → Settings → Database → Connection string |
| `GEMINI_API_KEY` | [Google AI Studio](https://aistudio.google.com/app/apikey) |
| `JWT_SECRET` | Generate with `python -c "import secrets; print(secrets.token_urlsafe(48))"` |
| `VITE_SUPABASE_URL` | Same as `SUPABASE_URL` |
| `VITE_SUPABASE_ANON_KEY` | Same as `SUPABASE_KEY` |

### 2. Run database migrations

Run the following SQL files **once** in your Supabase project (Dashboard → SQL Editor → New Query → paste & Run), **in this order**:

| Order | File | What it does |
|---|---|---|
| 1 | `backend/migrations/add_jobs_source_columns.sql` | Adds scraper columns, source/domain enum values, and the `source_url` UNIQUE constraint for deduplication |
| 2 | `backend/migrations/add_jobs_category.sql` | Adds the `category` column if not already present |
| 3 | `backend/migrations/add_search_indexes.sql` | Performance indexes for the jobs board |
| 4 | `backend/migrations/add_response_rate_job.sql` | Schema for company response-rate tracking |
| 5 | `backend/migrations/seed_response_rate_demo.sql` | Optional demo data for response-rate stats |

> **Note on `add_jobs_source_columns.sql`:** The two `ALTER TYPE … ADD VALUE` statements cannot run inside a transaction block on some Postgres versions. If the SQL editor reports an error about that, run those two lines first on their own, then run the rest of the file.

### 3. Start the application

```bash
docker compose up --build
```

Docker pulls base images, installs all dependencies, and starts both services. First build takes 2–4 minutes; subsequent starts are faster.

### 4. Verify everything is running

| Check | URL | Expected response |
|---|---|---|
| Backend health | http://localhost:8001/health | `{"status": "ok"}` (HTTP 200) |
| Frontend | http://localhost:5173 | JuniorTech landing page loads |

```bash
# Quick health check from the terminal
curl http://localhost:8001/health
```

If the backend is still starting, the frontend container waits (it has a `depends_on: service_healthy` condition).

### 5. Useful commands

```bash
# Start in the background
docker compose up -d --build

# View all logs (follow)
docker compose logs -f

# View only backend logs
docker compose logs -f backend

# Stop all services
docker compose down

# Rebuild after code changes
docker compose up --build

# Run the job scraper manually (fetch + classify + store)
docker exec juniortech_backend python scripts/run_job_scraper.py

# Dry-run the scraper — fetches and classifies but writes nothing
docker exec juniortech_backend python scripts/run_job_scraper.py --dry-run

# Run backend unit tests
docker exec juniortech_backend python test_job_scraper.py
docker exec juniortech_backend python test_rate_limiting.py
```

---

## Environment Variables

See [`.env.example`](.env.example) for all variables with defaults and inline comments.

### Supabase

| Variable | Description |
|---|---|
| `SUPABASE_URL` | Supabase project URL |
| `SUPABASE_KEY` | `anon` public key |
| `SUPABASE_SERVICE_ROLE_KEY` | Service role key (backend only, never sent to browser) |
| `DATABASE_URL` | Full PostgreSQL connection string |

### Auth

| Variable | Default | Description |
|---|---|---|
| `JWT_SECRET` | — | Long random string; required — backend refuses to start without it |
| `JWT_EXPIRES_IN` | `7d` | Token lifetime: number + unit (`d`, `h`, `m`) |

### AI

| Variable | Description |
|---|---|
| `GEMINI_API_KEY` | Google Gemini API key |

### Scheduled jobs

| Variable | Default | Description |
|---|---|---|
| `JOB_SCRAPE_CRON` | `0 6 * * *` | UTC cron schedule; `off` disables the scheduler |
| `JOB_SCRAPE_SOURCES` | `hiremetech,hiringcafe` | Comma-separated source names; empty = all |
| `JOB_SCRAPE_TIMEOUT_SECONDS` | `20` | Per-request read timeout per external source |
| `JOB_SCRAPE_JUNIOR_ONLY` | `true` | Keep only junior/intern postings |
| `RESPONSE_RATE_CRON` | `0 7 * * *` | UTC cron for response-rate computation |

### Rate limiting

| Variable | Default | Description |
|---|---|---|
| `RATE_LIMIT_ENABLED` | `true` | Set `false` to disable entirely (e.g. local dev) |
| `RATE_LIMIT_AI_PER_MINUTE` | `5` | AI endpoint: requests per minute per user |
| `RATE_LIMIT_AI_PER_HOUR` | `20` | AI endpoint: requests per hour per user |
| `RATE_LIMIT_AI_PER_DAY` | `50` | AI endpoint: requests per day per user |
| `RATE_LIMIT_API_PER_MINUTE` | `60` | General API: requests per minute per user |
| `RATE_LIMIT_API_PER_HOUR` | `500` | General API: requests per hour per user |

### Performance

| Variable | Default | Description |
|---|---|---|
| `API_CONCURRENCY` | `100` | Requests that may wait for Supabase simultaneously |
| `JOBS_CACHE_SECONDS` | `15` | How long the jobs board page stays in memory; `0` disables cache |

### Frontend (Vite)

| Variable | Description |
|---|---|
| `VITE_API_URL` | Backend URL consumed by the frontend (default: `http://localhost:8001`) |
| `VITE_SUPABASE_URL` | Same as `SUPABASE_URL` |
| `VITE_SUPABASE_ANON_KEY` | Same as `SUPABASE_KEY` |

---

## Running with Docker

```bash
# Start in the background
docker compose up -d

# View logs
docker compose logs -f

# Stop all services
docker compose down

# Rebuild after code changes
docker compose up --build
```

---

## Automated Job Scraping

The backend scrapes junior-friendly jobs from public external sources once a day (`JOB_SCRAPE_CRON`, default 06:00 UTC), classifies each posting, and upserts it into the `jobs` table. `source_url` is the deduplication key — re-running the job never creates duplicates.

A source that fails (network error, timeout, HTTP 403/429, changed response shape) is logged and skipped; the other sources still run.

Sources live in `backend/services/job_scraper.py`. Each source is a small class with a `name`, a `url`, and a `parse(payload)` method. Registering it in `SOURCES` is enough to include it in the schedule.

| Source | Endpoint |
|---|---|
| `hiremetech` | `GET https://hiremetech.com/api/jobs/search?title=junior` |
| `hiringcafe` | `GET https://hiringcafe.com/api/classic-search/initial-results?query=junior` |

Both are public JSON endpoints — no account, API key, or headless browser needed.

Before the first run, apply `backend/migrations/add_jobs_source_columns.sql` once in the Supabase SQL editor (see [Run database migrations](#2-run-database-migrations) above).

---

## Rate Limiting

All AI endpoints and high-traffic API routes are protected by a fixed-window rate limiter (`backend/rate_limit.py`). No external service (Redis, etc.) is required — counters are kept in process memory.

**Protected endpoints:**

| Endpoint | Limit type |
|---|---|
| `POST /api/jobs/summarize` | AI limit (Gemini calls) |
| `GET /api/jobs` | API limit |
| `GET /api/jobs/{id}` | API limit |
| `POST /api/applications` | API limit |

**Key identification:** authenticated users are tracked by `user_id` (from the JWT). Anonymous requests are tracked by IP address (from `X-Forwarded-For` or the connection IP).

**Exceeding a limit** returns `HTTP 429 Too Many Requests` with a `Retry-After` header (seconds until the window resets).

`/health` and all public endpoints are not rate-limited.

---

## Services

| Service | Port | Description |
|---|---|---|
| `frontend` | 5173 | React / Vite dev server |
| `backend` | 8001 | FastAPI REST API (container port 8000) |

In production the database is hosted on Supabase.

---

## Project Structure

```
my-app/
├── frontend/
│   ├── Dockerfile
│   ├── src/
│   │   ├── pages/          # One file per screen
│   │   ├── components/
│   │   └── api/            # Fetch wrappers
│   └── package.json
│
├── backend/
│   ├── Dockerfile
│   ├── main.py             # FastAPI app entrypoint
│   ├── rate_limit.py       # Fixed-window rate limiter
│   ├── migrations/         # SQL migration files (run once in Supabase)
│   ├── scripts/            # CLI utilities (run_job_scraper.py, etc.)
│   └── services/           # Business logic, Gemini client, scraper
│
├── docker-compose.yml
├── .env.example
└── README.md
```

---

## Git Workflow

- Branch from `main` for each feature/task.
- Open a Pull Request and get at least one team-member review before merging.
- Never commit `.env` or any file containing real secrets.
- Run `docker compose up` locally and confirm it starts without errors before opening a PR.
