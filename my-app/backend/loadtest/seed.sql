-- Tables used by the load test, with the same column types as the real project.
CREATE ROLE anon NOLOGIN;
CREATE ROLE service_role NOLOGIN;

CREATE TYPE job_domain AS ENUM ('frontend','backend','fullstack','qa','devops','data','other');
CREATE TYPE job_scope  AS ENUM ('full_time','part_time','contract','internship');
CREATE TYPE app_status AS ENUM ('sent','interview','offer','rejected','no_response');
CREATE TYPE user_role  AS ENUM ('junior','content_manager');

CREATE TABLE users (
  id uuid PRIMARY KEY, full_name text NOT NULL, email text UNIQUE NOT NULL,
  role user_role NOT NULL DEFAULT 'junior');
CREATE TABLE companies (id uuid PRIMARY KEY DEFAULT gen_random_uuid(), name text NOT NULL);
CREATE TABLE jobs (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  company_id uuid NOT NULL REFERENCES companies(id),
  title text NOT NULL, description text, location text,
  domain job_domain NOT NULL, scope job_scope NOT NULL,
  is_active boolean NOT NULL DEFAULT true,
  published_at timestamptz NOT NULL DEFAULT now());
CREATE TABLE applications (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id uuid NOT NULL REFERENCES users(id),
  job_id uuid REFERENCES jobs(id),
  company_id uuid NOT NULL REFERENCES companies(id),
  job_title text NOT NULL, status app_status NOT NULL DEFAULT 'sent',
  applied_at date NOT NULL DEFAULT CURRENT_DATE, personal_notes text,
  created_at timestamptz NOT NULL DEFAULT now());

INSERT INTO users (id, full_name, email)
SELECT ('00000000-0000-0000-0000-' || lpad(n::text, 12, '0'))::uuid,
       'Load User ' || n, 'load' || n || '@example.com'
  FROM generate_series(1, 500) n;

INSERT INTO companies (name) SELECT 'Company ' || n FROM generate_series(1, 300) n;

INSERT INTO jobs (company_id, title, description, location, domain, scope, is_active, published_at)
SELECT c.ids[1 + n % 300],
       (ARRAY['Junior React Developer','מפתחת Backend ג''וניורית','QA Engineer','Data Analyst','DevOps Junior'])[1 + n % 5] || ' ' || n,
       repeat('תיאור משרה לדוגמה, עבודה בצוות פיתוח. Team work, code review and testing. ', 8),
       (ARRAY['תל אביב','ירושלים','חיפה','מרכז','צפון'])[1 + (n / 5) % 5],
       (enum_range(NULL::job_domain))[1 + n % 7],
       (enum_range(NULL::job_scope))[1 + (n / 7) % 4],
       n % 10 <> 0,
       now() - n * interval '7 minutes'
  FROM generate_series(1, 5000) n, (SELECT array_agg(id) ids FROM companies) c;

INSERT INTO applications (user_id, company_id, job_title, status, applied_at)
SELECT ('00000000-0000-0000-0000-' || lpad((1 + n % 500)::text, 12, '0'))::uuid,
       c.ids[1 + n % 300], 'Application ' || n,
       (enum_range(NULL::app_status))[1 + (n / 500) % 5], CURRENT_DATE - (n % 90)
  FROM generate_series(1, 60000) n, (SELECT array_agg(id) ids FROM companies) c;

GRANT USAGE ON SCHEMA public TO service_role;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO service_role;
