-- =============================================================
-- Demo data for the daily response-rate job
--
-- Run AFTER add_response_rate_job.sql, in the Supabase SQL editor.
-- INSERT only: no existing row is updated or deleted. Safe to run more
-- than once (fixed ids + ON CONFLICT DO NOTHING).
--
-- Adds:
--   * 10 demo juniors (demoNN@juniortech.test). They cannot log in: the
--     password field holds no valid hash, so every login attempt fails.
--   * 22 applications, dated relative to today so the demo works on any day:
--       Wix         +8   (some interview/offer, 2 'sent' older than 30 days)
--       monday.com  +6
--       Fiverr      +5
--       Demo Startup (new company) +3  → under 5, so it gets no stats
--   With the 1 application each of Wix / monday.com / Fiverr already has,
--   all three pass the 5-application minimum.
--
-- Then run the job once (in the SQL editor):
--     SELECT run_daily_response_rate_job();
-- Expected: the 'sent' applications older than 30 days become
-- 'no_response', and companies.stats_updated_at is filled in.
-- =============================================================

-- ── Demo company under the threshold ────────────────────────────────────────
INSERT INTO companies (id, name)
VALUES ('b2000000-0000-0000-0000-0000000000d1', 'Demo Startup')
ON CONFLICT DO NOTHING;

-- ── Demo users (consent to anonymous stats, cannot log in) ──────────────────
INSERT INTO users (id, full_name, email, hashed_password, role, allow_anonymous_data)
SELECT ('d0000000-0000-0000-0000-0000000000' || lpad(n::text, 2, '0'))::uuid,
       'משתמש/ת דמו ' || lpad(n::text, 2, '0'),
       'demo' || lpad(n::text, 2, '0') || '@juniortech.test',
       '!demo-account-no-login',
       'junior',
       true
  FROM generate_series(1, 10) AS n
ON CONFLICT DO NOTHING;

-- ── Demo applications ───────────────────────────────────────────────────────
-- (application no., demo user no., company id, job title, status, days ago)
INSERT INTO applications (id, user_id, company_id, job_title, status, applied_at, personal_notes)
SELECT ('e1000000-0000-0000-0000-0000000000' || lpad(v.app_no::text, 2, '0'))::uuid,
       ('d0000000-0000-0000-0000-0000000000' || lpad(v.user_no::text, 2, '0'))::uuid,
       v.company_id::uuid,
       v.job_title,
       v.status::app_status,
       current_date - v.days_ago,
       'נתוני דמו'
  FROM (VALUES
    -- Wix (b2…01)
    ( 1,  1, 'b2000000-0000-0000-0000-000000000001', 'Junior Frontend Developer', 'interview', 20),
    ( 2,  2, 'b2000000-0000-0000-0000-000000000001', 'Junior Frontend Developer', 'interview', 15),
    ( 3,  3, 'b2000000-0000-0000-0000-000000000001', 'Junior Full Stack Developer', 'offer',  25),
    ( 4,  4, 'b2000000-0000-0000-0000-000000000001', 'Junior Frontend Developer', 'rejected', 18),
    ( 5,  5, 'b2000000-0000-0000-0000-000000000001', 'Junior QA Engineer',        'rejected', 12),
    ( 6,  6, 'b2000000-0000-0000-0000-000000000001', 'Junior Frontend Developer', 'sent',      5),
    ( 7,  7, 'b2000000-0000-0000-0000-000000000001', 'Junior Full Stack Developer', 'sent',   40),  -- → no_response
    ( 8,  8, 'b2000000-0000-0000-0000-000000000001', 'Junior QA Engineer',        'sent',     45),  -- → no_response
    -- monday.com (b2…02)
    ( 9,  9, 'b2000000-0000-0000-0000-000000000002', 'Junior Backend Developer',  'interview', 10),
    (10, 10, 'b2000000-0000-0000-0000-000000000002', 'Junior Backend Developer',  'rejected',  22),
    (11,  1, 'b2000000-0000-0000-0000-000000000002', 'Junior Data Analyst',       'rejected',  14),
    (12,  2, 'b2000000-0000-0000-0000-000000000002', 'Junior Backend Developer',  'no_response', 50),
    (13,  3, 'b2000000-0000-0000-0000-000000000002', 'Junior Data Analyst',       'sent',       3),
    (14,  4, 'b2000000-0000-0000-0000-000000000002', 'Junior Backend Developer',  'sent',      35),  -- → no_response
    -- Fiverr (b2…03)
    (15,  5, 'b2000000-0000-0000-0000-000000000003', 'Junior Full Stack Developer', 'interview', 9),
    (16,  6, 'b2000000-0000-0000-0000-000000000003', 'Junior Full Stack Developer', 'rejected', 16),
    (17,  7, 'b2000000-0000-0000-0000-000000000003', 'Junior DevOps Engineer',    'rejected',  21),
    (18,  8, 'b2000000-0000-0000-0000-000000000003', 'Junior DevOps Engineer',    'sent',       7),
    (19,  9, 'b2000000-0000-0000-0000-000000000003', 'Junior Full Stack Developer', 'sent',     31),  -- → no_response
    -- Demo Startup (under 5 → no stats shown)
    (20, 10, 'b2000000-0000-0000-0000-0000000000d1', 'Junior Developer',          'interview', 11),
    (21,  1, 'b2000000-0000-0000-0000-0000000000d1', 'Junior Developer',          'sent',       6),
    (22,  2, 'b2000000-0000-0000-0000-0000000000d1', 'Junior Developer',          'rejected',  19)
  ) AS v(app_no, user_no, company_id, job_title, status, days_ago)
ON CONFLICT DO NOTHING;


-- ── To remove the demo data later (not run by this file) ────────────────────
-- DELETE FROM applications WHERE id::text LIKE 'e1000000-0000-0000-0000-%';
-- DELETE FROM users        WHERE email LIKE 'demo__@juniortech.test';
-- DELETE FROM companies    WHERE id = 'b2000000-0000-0000-0000-0000000000d1';
