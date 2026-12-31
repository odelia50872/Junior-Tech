-- =============================================================
-- Migration: external job scraper support (Task #84)
--
-- Run once against your Supabase project using the SQL editor
-- (Supabase Dashboard → SQL Editor → New Query → paste & run).
-- Safe to run more than once (IF NOT EXISTS / DO blocks).
--
-- Covers everything the scraper needs beyond the base schema:
--   1. jobs columns: source, source_url, experience_level, technologies,
--      category (kept if the categories feature already added it).
--   2. jobs.source values: enum public.job_source gains 'hiremetech'
--      and 'hiringcafe' (ALTER TYPE ... ADD VALUE cannot run inside a
--      transaction block on older Postgres; if the editor wraps the whole
--      script in one transaction and complains, run the two ALTER TYPE
--      statements on their own, then the rest).
--   3. jobs.domain values: enum public.job_domain gains every value the
--      scraper's classifier can emit, including 'design'.
--   4. Dedupe: the partial unique index on (source_url) is replaced by a
--      real UNIQUE constraint jobs_source_url_key, because PostgREST
--      upserts use ON CONFLICT (source_url) and Postgres cannot infer a
--      partial index for that. Existing duplicates (if any) are removed
--      first, keeping the oldest row of each source_url.
-- =============================================================

-- ── 1. columns ─────────────────────────────────────────────────────────────
ALTER TABLE jobs ADD COLUMN IF NOT EXISTS source TEXT;
ALTER TABLE jobs ADD COLUMN IF NOT EXISTS source_url TEXT;
ALTER TABLE jobs ADD COLUMN IF NOT EXISTS experience_level TEXT;
ALTER TABLE jobs ADD COLUMN IF NOT EXISTS technologies TEXT;
ALTER TABLE jobs ADD COLUMN IF NOT EXISTS category TEXT;

-- ── 2. source enum values ──────────────────────────────────────────────────
ALTER TYPE public.job_source ADD VALUE IF NOT EXISTS 'hiremetech';
ALTER TYPE public.job_source ADD VALUE IF NOT EXISTS 'hiringcafe';

-- ── 3. domain enum values (everything the classifier can emit) ─────────────
ALTER TYPE public.job_domain ADD VALUE IF NOT EXISTS 'frontend';
ALTER TYPE public.job_domain ADD VALUE IF NOT EXISTS 'backend';
ALTER TYPE public.job_domain ADD VALUE IF NOT EXISTS 'fullstack';
ALTER TYPE public.job_domain ADD VALUE IF NOT EXISTS 'mobile';
ALTER TYPE public.job_domain ADD VALUE IF NOT EXISTS 'devops';
ALTER TYPE public.job_domain ADD VALUE IF NOT EXISTS 'data';
ALTER TYPE public.job_domain ADD VALUE IF NOT EXISTS 'qa';
ALTER TYPE public.job_domain ADD VALUE IF NOT EXISTS 'design';
ALTER TYPE public.job_domain ADD VALUE IF NOT EXISTS 'other';

-- ── 4a. category validity (same set as the board's domain filter) ──────────
ALTER TABLE jobs DROP CONSTRAINT IF EXISTS jobs_category_valid;
ALTER TABLE jobs
  ADD CONSTRAINT jobs_category_valid
  CHECK (
    category IS NULL OR category IN (
      'frontend', 'backend', 'fullstack', 'mobile',
      'devops', 'data', 'design', 'qa', 'other'
    )
  );

ALTER TABLE jobs DROP CONSTRAINT IF EXISTS jobs_experience_level_valid;
ALTER TABLE jobs
  ADD CONSTRAINT jobs_experience_level_valid
  CHECK (
    experience_level IS NULL OR experience_level IN (
      'junior', 'intern', 'mid', 'senior', 'other'
    )
  );

-- ── 4b. one row per external posting URL ───────────────────────────────────
DELETE FROM jobs j
 USING jobs k
 WHERE j.source_url IS NOT NULL
   AND k.source_url = j.source_url
   AND (j.published_at, j.id) > (k.published_at, k.id);

DROP INDEX IF EXISTS jobs_source_url_uidx;

DO $$
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM pg_constraint WHERE conname = 'jobs_source_url_key'
  ) THEN
    ALTER TABLE jobs ADD CONSTRAINT jobs_source_url_key UNIQUE (source_url);
  END IF;
END
$$;

CREATE INDEX IF NOT EXISTS jobs_source_idx ON jobs (source);
