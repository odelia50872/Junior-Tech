# JuniorTech

A career management platform built for junior developers entering the tech industry.

JuniorTech centralizes junior-friendly job listings, a personal application tracker, AI-powered job summarization, interview simulation, and company response-rate data — all in one place.

---

## Table of Contents

- [Overview](#overview)
- [Architecture](#architecture)
- [Prerequisites](#prerequisites)
- [Getting Started](#getting-started)
- [Environment Variables](#environment-variables)
- [Running with Docker](#running-with-docker)
- [Services](#services)
- [Project Structure](#project-structure)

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
├── backend/         # Node.js / Express REST API
├── docker-compose.yml
├── .env             # local secrets (never committed)
└── .env.example     # variable names with no real values
```

The backend exposes a REST API consumed by the frontend. Both services run in Docker containers and communicate over an internal Docker network. PostgreSQL is provided externally via Supabase.

---

## Prerequisites

- [Docker](https://www.docker.com/) and Docker Compose v2
- A [Supabase](https://supabase.com/) project (PostgreSQL)
- A [Google Gemini API key](https://ai.google.dev/)
- Node.js 20+ (for local development without Docker)

---

## Getting Started

1. **Clone the repository**

```bash
git clone <repo-url>
cd my-app
```

2. **Create your environment file**

```bash
cp .env.example .env
# Fill in real values in .env — never commit this file
```

3. **Start all services**

```bash
docker compose up --build
```

4. **Access the app**

| Service   | URL                    |
|-----------|------------------------|
| Frontend  | http://localhost:5173  |
| Backend   | http://localhost:3000  |

---

## Environment Variables

See [`.env.example`](.env.example) for all required variable names.

Key variables:

| Variable             | Description                               |
|----------------------|-------------------------------------------|
| `DATABASE_URL`       | Full PostgreSQL connection string         |
| `SUPABASE_URL`       | Supabase project URL                      |
| `SUPABASE_ANON_KEY`  | Supabase anonymous public key             |
| `GEMINI_API_KEY`     | Google Gemini API key                     |
| `JWT_SECRET`         | Secret used to sign JWT tokens            |
| `NODE_ENV`           | `development` or `production`             |
| `VITE_API_URL`       | Backend URL consumed by the frontend      |

### Automated job scraping (scheduled job)

The backend scrapes junior-friendly jobs from public external sources once a day
(`JOB_SCRAPE_CRON`, default 06:00 UTC), classifies each posting into the fields the
board already uses (domain, scope/category, experience level, technologies) and
upserts it into the `jobs` table. `source_url` is the dedupe key, so re-running the
job never duplicates rows. A source that is down (network error, timeout, changed
response shape, HTTP 403/429) is logged and skipped; the other sources still run.

Sources live in `backend/services/job_scraper.py` — each one is a small class with a
`name`, a `url` (+ optional query params) and a `parse(payload)` method; registering it in
`SOURCES` is enough to schedule it. `JOB_SCRAPE_SOURCES` selects which of them run.

Current sources (both are public JSON endpoints the sites' own front ends call; no account,
API key or headless browser is needed):

| Source      | Endpoint                                                                |
|-------------|-------------------------------------------------------------------------|
| `hiremetech`| `GET https://hiremetech.com/api/jobs/search?title=junior`               |
| `hiringcafe`| `GET https://hiringcafe.com/api/classic-search/initial-results?query=junior` |

Notes: hiremetech hides the employer name from anonymous API callers, so masked postings are
stored under a single confidential-company row; hiringcafe's apply link is their redirect
route, and the posting's stable object id is used as the dedupe key. hiremetech postings also
carry the original requirements text, which is stored as-is.

Before the first run, apply `backend/migrations/add_jobs_source_columns.sql` once in
the Supabase SQL editor (adds the `source`, `source_url`, `experience_level`,
`technologies` and `category` columns, the `hiremetech`/`hiringcafe` values to the
`job_source` enum, every classifier value — including `design` — to the `job_domain`
enum, and the `jobs_source_url_key` UNIQUE constraint used for dedupe).

Run the job manually (fetch + classify + store):

```bash
docker exec juniortech_backend python scripts/run_job_scraper.py
```

Dry-run — fetches and classifies but writes nothing (also a safe connectivity check):

```bash
docker exec juniortech_backend python scripts/run_job_scraper.py --dry-run
```

Scraper settings:

| Variable                      | Description                                        |
|-------------------------------|----------------------------------------------------|
| `JOB_SCRAPE_CRON`             | UTC cron schedule; `off` disables the scheduler     |
| `JOB_SCRAPE_SOURCES`          | Comma-separated source names; empty = all sources   |
| `JOB_SCRAPE_TIMEOUT_SECONDS`  | Read timeout per external source                    |
| `JOB_SCRAPE_JUNIOR_ONLY`      | `true` keeps only junior/intern postings (default)  |

Unit tests (offline, include an unavailable-source scenario):

```bash
docker exec juniortech_backend python test_job_scraper.py
```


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

**Exceeding a limit** returns `HTTP 429 Too Many Requests` with a `Retry-After` header (seconds until the window resets) and a Hebrew message in the response body.

**Configuration via environment variables:**

| Variable | Default | Description |
|---|---|---|
| `RATE_LIMIT_ENABLED` | `true` | Set to `false` to disable entirely |
| `RATE_LIMIT_AI_PER_MINUTE` | `5` | AI endpoint: requests per minute per user |
| `RATE_LIMIT_AI_PER_HOUR` | `20` | AI endpoint: requests per hour per user |
| `RATE_LIMIT_AI_PER_DAY` | `50` | AI endpoint: requests per day per user |
| `RATE_LIMIT_API_PER_MINUTE` | `60` | API endpoints: requests per minute per user |
| `RATE_LIMIT_API_PER_HOUR` | `500` | API endpoints: requests per hour per user |

`/health` and all public endpoints (landing stats, job preview) are not rate-limited.

---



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

## Services

| Service    | Port  | Description                                 |
|------------|-------|---------------------------------------------|
| `frontend` | 5173  | React / Vite dev server                     |
| `backend`  | 3000  | Express REST API                            |
| `db`       | 5432  | PostgreSQL (local dev only, see .env.example)|

> In production, the database is hosted on Supabase. The local `db` service is provided for offline development only.

---

## Project Structure

```
my-app/
├── frontend/
│   ├── Dockerfile
│   ├── src/
│   │   ├── pages/          # One file per screen (S1–S14)
│   │   ├── components/
│   │   └── api/            # Axios/fetch wrappers
│   └── package.json
│
├── backend/
│   ├── Dockerfile
│   ├── src/
│   │   ├── routes/
│   │   ├── controllers/
│   │   ├── services/       # Business logic, Gemini client, scraper
│   │   ├── middleware/
│   │   └── db/             # Migrations & schema
│   └── package.json
│
├── docker-compose.yml
├── .env.example
└── README.md
```

---

## Git Workflow

- Branch from `main` for each feature.
- Open a Pull Request and get at least one team-member review before merging.
- Never commit `.env` or any file containing real secrets.
- Run `docker compose up` locally and confirm it starts without build errors before opening a PR.
