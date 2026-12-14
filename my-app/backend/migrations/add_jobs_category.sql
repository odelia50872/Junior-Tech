-- =============================================================
-- Migration: add `category` column to jobs table
-- Owner: Developer #5 — Categories feature
--
-- Run once against your Supabase project using the SQL editor
-- (Supabase Dashboard → SQL Editor → New Query → paste & run).
--
-- Safe to run more than once: ALTER COLUMN ... IF NOT EXISTS
-- =============================================================

ALTER TABLE jobs
  ADD COLUMN IF NOT EXISTS category TEXT;

-- Optional: add a check constraint so only valid values are stored.
-- Comment this out if you prefer to enforce validation only in the API.
ALTER TABLE jobs
  DROP CONSTRAINT IF EXISTS jobs_category_valid;

ALTER TABLE jobs
  ADD CONSTRAINT jobs_category_valid
  CHECK (
    category IS NULL OR category IN (
      'frontend', 'backend', 'fullstack', 'mobile',
      'devops', 'data', 'design', 'qa', 'other'
    )
  );
