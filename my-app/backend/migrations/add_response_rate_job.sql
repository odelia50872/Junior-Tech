-- =============================================================
-- Migration: daily response-rate job (no-response marking + company stats)
--
-- Run once against your Supabase project using the SQL editor
-- (Supabase Dashboard → SQL Editor → New Query → paste & run).
-- Safe to run more than once (CREATE OR REPLACE / IF NOT EXISTS).
--
-- What it adds:
--   1. mark_stale_applications_no_response(p_days)
--        applications in status 'sent' whose applied_at is more than
--        p_days (default 30) days ago → 'no_response' (+ auto_marked_at).
--   2. refresh_company_response_stats(p_min_applications)
--        per company: total applications, and how many reached
--        'interview' or 'offer'. Only applications of users who allow
--        anonymous use of their data (users.allow_anonymous_data) count.
--        Written to companies.total_applications, companies.total_interviews,
--        companies.response_rate (a percentage 0..100, 2 decimals,
--        e.g. 33.33) and companies.stats_updated_at. Companies with fewer
--        than p_min_applications (default 5) get NULL stats, so nothing is
--        shown for them.
--   3. run_daily_response_rate_job() — runs 1 then 2 in one transaction.
--        The backend calls it every day (RESPONSE_RATE_CRON).
--
-- Privacy & anonymity:
--   The aggregation runs entirely inside the database. It reads
--   applications.company_id and applications.status; user_id is used only
--   inside the query to check the user's consent and is never selected,
--   grouped by or returned. The companies table gets only counts and a rate.
--   Nothing in it identifies an applicant, and the 5-application minimum
--   keeps small groups from being traced back.
--   The functions can be called only with the service-role key (backend),
--   not with the anon/authenticated keys used by browsers.
--
-- SECURITY DEFINER: in this project service_role has no UPDATE right on
-- applications/companies, so the functions run with their owner's rights
-- (postgres, when run from the SQL editor). That gives the backend exactly
-- these two updates and nothing else on those tables. search_path is fixed
-- so a definer function cannot be tricked into using other objects.
-- =============================================================


-- ── Indexes for the daily job ────────────────────────────────────────────────
-- Finds the 'sent' applications to age out without scanning the whole table.
CREATE INDEX IF NOT EXISTS applications_sent_applied_at_idx
  ON applications (applied_at)
  WHERE status = 'sent';

-- GROUP BY company_id for the stats.
CREATE INDEX IF NOT EXISTS applications_company_id_idx
  ON applications (company_id);


-- ── 1. 'sent' for more than N days → 'no_response' ──────────────────────────
CREATE OR REPLACE FUNCTION public.mark_stale_applications_no_response(
  p_days integer DEFAULT 30
)
RETURNS integer
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
  v_updated integer;
BEGIN
  IF p_days IS NULL OR p_days < 1 THEN
    RAISE EXCEPTION 'p_days must be a positive number of days';
  END IF;

  UPDATE applications
     SET status         = 'no_response',
         auto_marked_at = now(),
         updated_at     = now()
   WHERE status = 'sent'
     -- "more than 30 days": applied on 2026-11-27 is marked on 2026-12-28.
     AND applied_at < current_date - p_days;

  GET DIAGNOSTICS v_updated = ROW_COUNT;
  RETURN v_updated;
END;
$$;


-- ── 2. Per-company interview rate (anonymous aggregate) ─────────────────────
CREATE OR REPLACE FUNCTION public.refresh_company_response_stats(
  p_min_applications integer DEFAULT 5
)
RETURNS integer
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
  v_with_stats integer;
BEGIN
  IF p_min_applications IS NULL OR p_min_applications < 1 THEN
    RAISE EXCEPTION 'p_min_applications must be at least 1';
  END IF;

  WITH agg AS (
    -- Only counts per company come out. user_id is used only to check consent.
    SELECT a.company_id,
           count(*)::integer                                                 AS total,
           count(*) FILTER (WHERE a.status IN ('interview', 'offer'))::integer AS interviews
      FROM applications a
     WHERE a.company_id IS NOT NULL
       AND EXISTS (
             SELECT 1 FROM users u
              WHERE u.id = a.user_id
                AND u.allow_anonymous_data IS TRUE
           )
     GROUP BY a.company_id
  ),
  per_company AS (
    -- Every company, so ones that dropped below the minimum are cleared too.
    SELECT c.id,
           CASE WHEN agg.total >= p_min_applications THEN agg.total END      AS total,
           CASE WHEN agg.total >= p_min_applications THEN agg.interviews END AS interviews
      FROM companies c
      LEFT JOIN agg ON agg.company_id = c.id
  )
  UPDATE companies c
     SET total_applications = pc.total,
         total_interviews   = pc.interviews,
         response_rate      = CASE WHEN pc.total IS NOT NULL
                                   THEN round(100.0 * pc.interviews / pc.total, 2)
                              END,
         stats_updated_at   = now()
    FROM per_company pc
   WHERE c.id = pc.id;

  SELECT count(*)::integer INTO v_with_stats
    FROM companies
   WHERE total_applications IS NOT NULL;

  RETURN v_with_stats;
END;
$$;


-- ── 3. The daily job: both steps in one transaction ─────────────────────────
-- Marking runs first so today's stats reflect today's statuses.
CREATE OR REPLACE FUNCTION public.run_daily_response_rate_job(
  p_days             integer DEFAULT 30,
  p_min_applications integer DEFAULT 5
)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
  v_marked     integer;
  v_with_stats integer;
BEGIN
  v_marked     := mark_stale_applications_no_response(p_days);
  v_with_stats := refresh_company_response_stats(p_min_applications);

  RETURN jsonb_build_object(
    'marked_no_response',   v_marked,
    'companies_with_stats', v_with_stats,
    'ran_at',               now()
  );
END;
$$;


-- ── Permissions: backend (service role) only ────────────────────────────────
REVOKE ALL ON FUNCTION public.mark_stale_applications_no_response(integer)         FROM PUBLIC;
REVOKE ALL ON FUNCTION public.refresh_company_response_stats(integer)              FROM PUBLIC;
REVOKE ALL ON FUNCTION public.run_daily_response_rate_job(integer, integer)        FROM PUBLIC;

DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN
    REVOKE ALL ON FUNCTION public.mark_stale_applications_no_response(integer)  FROM anon, authenticated;
    REVOKE ALL ON FUNCTION public.refresh_company_response_stats(integer)       FROM anon, authenticated;
    REVOKE ALL ON FUNCTION public.run_daily_response_rate_job(integer, integer) FROM anon, authenticated;
  END IF;
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'service_role') THEN
    GRANT EXECUTE ON FUNCTION public.mark_stale_applications_no_response(integer)  TO service_role;
    GRANT EXECUTE ON FUNCTION public.refresh_company_response_stats(integer)       TO service_role;
    GRANT EXECUTE ON FUNCTION public.run_daily_response_rate_job(integer, integer) TO service_role;
  END IF;
END;
$$;
