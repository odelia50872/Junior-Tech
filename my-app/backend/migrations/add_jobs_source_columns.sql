-- =============================================================
-- Migration: external job scraper support (Task #84)
--
-- Run once against your Supabase project using the SQL editor
-- (Supabase Dashboard → SQL Editor → New Query → paste & run).
-- Safe to run more than once (IF NOT EXISTS / CREATE OR REPLACE).
--
-- What it adds:
--   jobs.source            — name of the scraper source ('arbeitnow', ...)
--   jobs.source_url        — stable external URL of the posting; the scraper
--                            upserts on it, so re-runs never duplicate jobs.
--   jobs.experience_level  — 'junior' | 'intern' | 'mid' | 'senior' | 'other'
--   jobs.technologies      — comma-separated tech keywords found in the posting
--
-- No existing column changes; SELECTs in the API list their columns
-- explicitly, so nothing there is affected.
-- =============================================================

ALTER TABLE jobs ADD COLUMN IF NOT EXISTS source TEXT;
ALTER TABLE jobs ADD COLUMN IF NOT EXISTS source_url TEXT;
ALTER TABLE jobs ADD COLUMN IF NOT EXISTS experience_level TEXT;
ALTER TABLE jobs ADD COLUMN IF NOT EXISTS technologies TEXT;

ALTER TABLE jobs DROP CONSTRAINT IF EXISTS jobs_experience_level_valid;
ALTER TABLE jobs
  ADD CONSTRAINT jobs_experience_level_valid
  CHECK (
    experience_level IS NULL OR experience_level IN (
      'junior', 'intern', 'mid', 'senior', 'other'
    )
  );

CREATE UNIQUE INDEX IF NOT EXISTS jobs_source_url_uidx
  ON jobs (source_url)
  WHERE source_url IS NOT NULL;

CREATE INDEX IF NOT EXISTS jobs_source_idx
  ON jobs (source);
