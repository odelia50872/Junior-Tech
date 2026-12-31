/**
 * applicationsApi.js  —  Application Tracker API service layer (S3 Sprint 2)
 *
 * Usage today  : USE_MOCK = true  → returns in-memory mock data, no network calls.
 * When backend is ready: set USE_MOCK = false and the same function signatures
 * will call POST/GET/PATCH /api/applications with the user's JWT.
 *
 * Application shape:
 *   {
 *     id:           string   — UUID
 *     user_id:      string   — from jt_user.id
 *     job_id:       string | null  — link to jobs table (optional)
 *     job_title:    string
 *     company_name: string
 *     applied_at:   string   — ISO date, e.g. "2026-12-20"
 *     status:       'sent' | 'interview' | 'rejected' | 'offer' | 'no_response'
 *     notes:        string   — free text, may be empty
 *     created_at:   string   — ISO datetime
 *   }
 */

// ─── Feature flag ─────────────────────────────────────────────────────────────
const USE_MOCK = false

// ─── API base URL ─────────────────────────────────────────────────────────────
const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8001'

// ─── Auth helper ──────────────────────────────────────────────────────────────
function authHeaders() {
  const token = localStorage.getItem('jt_token')
  return {
    'Content-Type': 'application/json',
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
  }
}

// ─── Mock store (in-memory, resets on page reload) ───────────────────────────
// Status values mirror the backend enum exactly: sent / interview / offer /
// rejected / no_response.
let _mockApplications = [
  {
    id: 'mock-1',
    user_id: 'mock-user',
    job_id: null,
    job_title: 'Frontend Developer',
    company_name: 'Startup XYZ',
    applied_at: '2026-12-01',
    status: 'interview',
    notes: 'ראיון טכני ב-5.1',
    created_at: '2026-12-01T10:00:00Z',
  },
  {
    id: 'mock-2',
    user_id: 'mock-user',
    job_id: null,
    job_title: 'React Developer',
    company_name: 'BigCorp Ltd',
    applied_at: '2026-12-10',
    status: 'sent',
    notes: '',
    created_at: '2026-12-10T09:30:00Z',
  },
  {
    id: 'mock-3',
    user_id: 'mock-user',
    job_id: null,
    job_title: 'Full Stack Junior',
    company_name: 'GreenTech',
    applied_at: '2026-12-15',
    status: 'rejected',
    notes: 'ביקשו ניסיון של שנתיים',
    created_at: '2026-12-15T14:00:00Z',
  },
  {
    id: 'mock-4',
    user_id: 'mock-user',
    job_id: null,
    job_title: 'Junior Backend',
    company_name: 'DevHouse',
    applied_at: '2026-12-20',
    status: 'offer',
    notes: 'הצעה נשלחה, בבדיקה',
    created_at: '2026-12-20T11:00:00Z',
  },
]

// Simulate ~300ms network latency in mock mode
function delay(ms = 300) {
  return new Promise(resolve => setTimeout(resolve, ms))
}

function generateMockId() {
  return 'mock-' + Math.random().toString(36).slice(2, 9)
}

// Backend stores notes under personal_notes; normalize every record
// (real or mock) into the shape the components consume.
function normalizeApplication(record) {
  return {
    id:                 record.id,
    user_id:            record.user_id,
    job_id:             record.job_id ?? null,
    job_title:          record.job_title,
    company_name:       record.company_name ?? '',
    applied_at:         record.applied_at,
    status:             record.status,
    notes:              record.notes ?? record.personal_notes ?? '',
    created_at:         record.created_at ?? null,
    interview_feedback: record.interview_feedback ?? null,
  }
}

// ─── Public API ───────────────────────────────────────────────────────────────

/**
 * One page of the logged-in user's applications (20 at most), newest first.
 *
 * @param {{ status?: string, page?: number }} [params]
 * @returns {Promise<{ applications: Application[], total: number, totalPages: number }>}
 */
export async function getApplications({ status, page = 1 } = {}) {
  if (USE_MOCK) {
    await delay()
    const list = _mockApplications.filter(a => !status || a.status === status)
    return { applications: list, total: list.length, totalPages: 1 }
  }

  const params = new URLSearchParams({ page })
  if (status) params.set('status', status)

  const res = await fetch(`${API_URL}/api/applications?${params}`, { headers: authHeaders() })
  if (!res.ok) throw new Error(`GET /api/applications failed: ${res.status}`)
  const data = await res.json()
  return {
    applications: data.applications.map(normalizeApplication),
    total:        data.pagination.total,
    totalPages:   data.pagination.total_pages,
  }
}

/**
 * How many applications the user has, in total and per status. The list is
 * paged, so counts cannot be taken from it.
 *
 * @returns {Promise<{ total: number, by_status: Record<string, number> }>}
 */
export async function getApplicationsSummary() {
  if (USE_MOCK) {
    await delay()
    const by_status = {}
    for (const a of _mockApplications) by_status[a.status] = (by_status[a.status] || 0) + 1
    return { total: _mockApplications.length, by_status }
  }

  const res = await fetch(`${API_URL}/api/applications/summary`, { headers: authHeaders() })
  if (!res.ok) {
    const body = await res.json().catch(() => ({}))
    throw new Error(body.detail || `GET /api/applications/summary failed: ${res.status}`)
  }
  return res.json()
}

/**
 * Add a new application.
 *
 * @param {{ job_title: string, company_name: string, applied_at: string, status: string, notes?: string, job_id?: string }} data
 * @returns {Promise<{ application: Application }>}
 */
export async function addApplication(data) {
  if (USE_MOCK) {
    await delay()
    const user = JSON.parse(localStorage.getItem('jt_user') || '{}')
    const newApp = {
      id:           generateMockId(),
      user_id:      user.id || 'mock-user',
      job_id:       data.job_id ?? null,
      job_title:    data.job_title,
      company_name: data.company_name,
      applied_at:   data.applied_at,
      status:       data.status || 'sent',
      notes:        data.notes || '',
      created_at:   new Date().toISOString(),
    }
    _mockApplications = [newApp, ..._mockApplications]
    return { application: newApp }
  }

  const res = await fetch(`${API_URL}/api/applications`, {
    method: 'POST',
    headers: authHeaders(),
    body: JSON.stringify(data),
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({}))
    throw new Error(err.detail || `POST /api/applications failed: ${res.status}`)
  }
  const payload = await res.json()
  return { application: normalizeApplication(payload.application || payload) }
}

/**
 * Update an existing application (status and/or notes).
 *
 * @param {string} id
 * @param {{ status?: string, notes?: string }} patch
 * @returns {Promise<{ application: Application }>}
 */
export async function patchApplication(id, patch) {
  if (USE_MOCK) {
    await delay(150)
    _mockApplications = _mockApplications.map(a =>
      a.id === id ? { ...a, ...patch } : a
    )
    const updated = _mockApplications.find(a => a.id === id)
    if (!updated) throw new Error(`Application ${id} not found`)
    return { application: updated }
  }

  const res = await fetch(`${API_URL}/api/applications/${id}`, {
    method: 'PATCH',
    headers: authHeaders(),
    body: JSON.stringify(patch),
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({}))
    throw new Error(err.detail || `PATCH /api/applications/${id} failed: ${res.status}`)
  }
  const data = await res.json()
  return { application: normalizeApplication(data.application || data) }
}

// ─── Status display helpers (shared across components) ────────────────────────

// Values must match the backend enum exactly:
// Literal["sent", "interview", "offer", "rejected", "no_response"]
export const STATUS_OPTIONS = [
  { value: 'sent',         label: 'נשלחה',     color: '#2563eb' },
  { value: 'interview',    label: 'ראיון',     color: '#d97706' },
  { value: 'offer',        label: 'הצעה',      color: '#16a34a' },
  { value: 'rejected',     label: 'נדחתה',    color: '#dc2626' },
  { value: 'no_response', label: 'ללא מענה',  color: '#6b7280' },
]

export function getStatusMeta(statusValue) {
  return (
    STATUS_OPTIONS.find(s => s.value === statusValue) || {
      value: statusValue,
      label: statusValue,
      color: '#6b7280',
    }
  )
}
