-- =============================================================
-- Migration: indexes for the jobs board and the applications tracker
--
-- Run once against your Supabase project using the SQL editor
-- (Supabase Dashboard → SQL Editor → New Query → paste & run).
-- Safe to run more than once (IF NOT EXISTS). Adds indexes only:
-- no table data or columns are changed.
--
-- The indexes match the queries in backend/main.py:
--   GET /api/jobs          is_active + optional domain / scope / location /
--                          free text, newest first, 20 rows per page
--   GET /api/applications  user_id + optional status, newest first, 20 per page
--
-- The B-Tree indexes end with the ORDER BY columns, so a page is read
-- straight from the index instead of sorting every matching row.
-- =============================================================

-- Trigram matching: lets GIN serve ILIKE '%text%', in Hebrew as well.
CREATE SCHEMA IF NOT EXISTS extensions;
CREATE EXTENSION IF NOT EXISTS pg_trgm WITH SCHEMA extensions;
SET search_path = public, extensions;


-- ── jobs: B-Tree (active status, domain, scope) ─────────────────────────────
CREATE INDEX IF NOT EXISTS jobs_active_published_idx
  ON jobs (is_active, published_at DESC, id DESC);

CREATE INDEX IF NOT EXISTS jobs_active_domain_published_idx
  ON jobs (is_active, domain, published_at DESC, id DESC);

CREATE INDEX IF NOT EXISTS jobs_active_scope_published_idx
  ON jobs (is_active, scope, published_at DESC, id DESC);

-- Search by company name resolves to company ids first.
CREATE INDEX IF NOT EXISTS jobs_company_id_idx
  ON jobs (company_id);


-- ── jobs / companies: GIN trigram (location, free-text search) ──────────────
CREATE INDEX IF NOT EXISTS jobs_location_trgm_idx
  ON jobs USING gin (location gin_trgm_ops);

CREATE INDEX IF NOT EXISTS jobs_title_trgm_idx
  ON jobs USING gin (title gin_trgm_ops);

CREATE INDEX IF NOT EXISTS jobs_description_trgm_idx
  ON jobs USING gin (description gin_trgm_ops);

CREATE INDEX IF NOT EXISTS companies_name_trgm_idx
  ON companies USING gin (name gin_trgm_ops);


-- ── applications: B-Tree (user_id, status, company_id) ──────────────────────
CREATE INDEX IF NOT EXISTS applications_user_applied_idx
  ON applications (user_id, applied_at DESC, id DESC);

CREATE INDEX IF NOT EXISTS applications_user_status_applied_idx
  ON applications (user_id, status, applied_at DESC, id DESC);

-- Also created by add_response_rate_job.sql; repeated so that this
-- migration is complete on its own.
CREATE INDEX IF NOT EXISTS applications_company_id_idx
  ON applications (company_id);


-- Refresh planner statistics so the new indexes are used right away.
ANALYZE jobs;
ANALYZE companies;
ANALYZE applications;

RESET search_path;


-- ── Check: should list all 11 indexes ────────────────────────────────────────
SELECT tablename, indexname, indexdef
  FROM pg_indexes
 WHERE schemaname = 'public'
   AND indexname IN (
     'jobs_active_published_idx', 'jobs_active_domain_published_idx',
     'jobs_active_scope_published_idx', 'jobs_company_id_idx',
     'jobs_location_trgm_idx', 'jobs_title_trgm_idx',
     'jobs_description_trgm_idx', 'companies_name_trgm_idx',
     'applications_user_applied_idx', 'applications_user_status_applied_idx',
     'applications_company_id_idx')
 ORDER BY tablename, indexname;
