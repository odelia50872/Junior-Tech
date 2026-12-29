/**
 * jobsApi.js  —  Jobs API service layer (S6 — job details)
 *
 * getJobDetails(jobId) → GET /api/jobs/{jobId}
 *   returns { job: {...}, response_stats: { enough_data, min_required, applications?, interviewed?, response_rate_pct?, updated_at? } }
 *
 * Token header pattern matches the rest of the project (applicationsApi.js).
 */

const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8001'

function authHeaders() {
  const token = localStorage.getItem('jt_token')
  return {
    'Content-Type': 'application/json',
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
  }
}

/** Error with the HTTP status, so the page can show a matching message. */
export class JobsApiError extends Error {
  constructor(status, detail) {
    super(detail || `Request failed: ${status}`)
    this.name = 'JobsApiError'
    this.status = status
  }
}

// ── Jobs board (US 2.1.1) ─────────────────────────────────────────────────

/** DB enum → the display values JobFilters / JobCard already use. */
const DOMAIN_LABELS = {
  frontend:  'Frontend',
  backend:   'Backend',
  fullstack: 'Fullstack',
  qa:        'QA',
  data:      'Data',
  devops:    'DevOps',
  other:     'Other',
}

const SCOPE_LABELS = {
  full_time:  'משרה מלאה',
  part_time:  'חלקית',
  internship: 'משרת סטודנט',
  contract:   'פרויקט / חוזה',
}

/** API row → the job shape the board expects (see data/mockJobs.js). */
function toBoardJob(row) {
  return {
    id:               row.id,
    title:            row.title,
    company:          row.company_name || '',
    location:         row.location || '',
    domain:           DOMAIN_LABELS[row.domain] || row.domain || '',
    scope:            SCOPE_LABELS[row.scope] || row.scope || '',
    experience_level: '',   // not stored in the jobs table yet
    description:      row.description || '',
    posted_at:        (row.published_at || '').slice(0, 10),
  }
}

/** Display value chosen in JobFilters → DB enum sent to the API. */
function toEnum(labels, label) {
  return Object.keys(labels).find(key => labels[key] === label) || ''
}

/**
 * One page of the jobs board (20 jobs at most). Search and filters are
 * applied by the server; empty ones are not sent.
 * @returns {Promise<{ jobs: object[], total: number, totalPages: number }>}
 */
export async function getJobs({
  page = 1, search = '', domain = '', location = '', scope = '', signal,
} = {}) {
  const params = new URLSearchParams({ page })
  const active = {
    search: search.trim(),
    domain: toEnum(DOMAIN_LABELS, domain),
    scope:  toEnum(SCOPE_LABELS, scope),
    location,
  }
  for (const [name, value] of Object.entries(active)) {
    if (value) params.set(name, value)
  }

  let res
  try {
    res = await fetch(`${API_URL}/api/jobs?${params}`, { headers: authHeaders(), signal })
  } catch {
    throw new JobsApiError(null, 'לא ניתן להתחבר לשרת')
  }
  if (!res.ok) {
    const err = await res.json().catch(() => ({}))
    throw new JobsApiError(res.status, err.detail)
  }
  const data = await res.json()
  return {
    jobs:       data.jobs.map(toBoardJob),
    total:      data.pagination.total,
    totalPages: data.pagination.total_pages,
  }
}

/**
 * @param {string} jobId  — job UUID
 * @returns {Promise<{ job: object, response_stats: object }>}
 */
export async function getJobDetails(jobId) {
  let res
  try {
    res = await fetch(`${API_URL}/api/jobs/${encodeURIComponent(jobId)}`, {
      headers: authHeaders(),
    })
  } catch {
    throw new JobsApiError(null, 'לא ניתן להתחבר לשרת')
  }
  if (!res.ok) {
    const err = await res.json().catch(() => ({}))
    throw new JobsApiError(res.status, err.detail)
  }
  return res.json()
}
