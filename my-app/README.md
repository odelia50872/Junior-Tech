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
