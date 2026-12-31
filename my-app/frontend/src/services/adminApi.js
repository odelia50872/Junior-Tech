/**
 * adminApi.js  —  Admin CRUD service layer (US 5.2.1)
 *
 * Covers: Jobs, Articles, Meetups.
 *
 * MOCK MODE (USE_MOCK = true):
 *   All calls return in-memory data with a simulated delay.
 *   Flip USE_MOCK = false when the backend /api/admin/* routes are live.
 *
 * Every function sends the JWT from localStorage in the Authorization header,
 * matching the pattern used in applicationsApi.js.
 */

const USE_MOCK = false   // backend endpoints are now implemented
const API_URL  = import.meta.env.VITE_API_URL || 'http://localhost:8001'

// ── Auth header ──────────────────────────────────────────────────
function authHeaders() {
  const token = localStorage.getItem('jt_token')
  return {
    'Content-Type': 'application/json',
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
  }
}

// ── Error helper ─────────────────────────────────────────────────
async function handleResponse(res) {
  if (res.status === 401) throw { status: 401, message: 'לא מחובר — נא להתחבר מחדש' }
  if (res.status === 403) throw { status: 403, message: 'אין הרשאה לביצוע פעולה זו' }
  if (!res.ok) {
    const body = await res.json().catch(() => ({}))
    throw { status: res.status, message: body.detail || `שגיאת שרת (${res.status})` }
  }
  if (res.status === 204) return null
  return res.json()
}

function delay(ms = 350) { return new Promise(r => setTimeout(r, ms)) }
function uid() { return 'mock-' + Math.random().toString(36).slice(2, 8) }

// ════════════════════════════════════════════════════════════════
// JOBS
// ════════════════════════════════════════════════════════════════

let _jobs = [
  { id: 'j1', title: 'Frontend Developer Junior', company_name: 'StartupIL', location: 'תל אביב', job_type: 'משרה מלאה', external_url: '', is_active: true },
  { id: 'j2', title: 'Python Backend Developer',  company_name: 'FinTech IL', location: 'ירושלים', job_type: 'חלקית',      external_url: '', is_active: true },
  { id: 'j3', title: 'QA Automation Engineer',    company_name: 'CyberCo',   location: 'מרחוק',   job_type: 'משרת סטודנט', external_url: '', is_active: false },
]

export async function getJobs() {
  if (USE_MOCK) { await delay(); return { jobs: [..._jobs] } }
  return handleResponse(await fetch(`${API_URL}/api/admin/jobs`, { headers: authHeaders() }))
}

export async function createJob(data) {
  if (USE_MOCK) {
    await delay()
    const item = { id: uid(), ...data }
    _jobs = [item, ..._jobs]
    return { job: item }
  }
  return handleResponse(await fetch(`${API_URL}/api/admin/jobs`, {
    method: 'POST', headers: authHeaders(), body: JSON.stringify(data),
  }))
}

export async function updateJob(id, data) {
  if (USE_MOCK) {
    await delay()
    _jobs = _jobs.map(j => j.id === id ? { ...j, ...data } : j)
    return { job: _jobs.find(j => j.id === id) }
  }
  return handleResponse(await fetch(`${API_URL}/api/admin/jobs/${id}`, {
    method: 'PUT', headers: authHeaders(), body: JSON.stringify(data),
  }))
}

export async function deleteJob(id) {
  if (USE_MOCK) { await delay(); _jobs = _jobs.filter(j => j.id !== id); return null }
  return handleResponse(await fetch(`${API_URL}/api/admin/jobs/${id}`, {
    method: 'DELETE', headers: authHeaders(),
  }))
}

// ════════════════════════════════════════════════════════════════
// ARTICLES  — stored in content_items WHERE type = 'article'
// Fields: title, body (content), topic (enum: interviews|career)
// ════════════════════════════════════════════════════════════════

let _articles = [
  { id: 'a1', title: '5 טיפים לראיון טכני', body: 'כיצד להתכונן...', topic: 'interviews', type: 'article' },
  { id: 'a2', title: 'React Hooks למתחילים',  body: 'מדריך מקיף...',    topic: 'career',     type: 'article' },
]

export async function getArticles() {
  if (USE_MOCK) { await delay(); return { articles: [..._articles] } }
  return handleResponse(await fetch(`${API_URL}/api/admin/articles`, { headers: authHeaders() }))
}

export async function createArticle(data) {
  if (USE_MOCK) {
    await delay()
    const item = { id: uid(), type: 'article', ...data }
    _articles = [item, ..._articles]
    return { article: item }
  }
  return handleResponse(await fetch(`${API_URL}/api/admin/articles`, {
    method: 'POST', headers: authHeaders(), body: JSON.stringify(data),
  }))
}

export async function updateArticle(id, data) {
  if (USE_MOCK) {
    await delay()
    _articles = _articles.map(a => a.id === id ? { ...a, ...data } : a)
    return { article: _articles.find(a => a.id === id) }
  }
  return handleResponse(await fetch(`${API_URL}/api/admin/articles/${id}`, {
    method: 'PUT', headers: authHeaders(), body: JSON.stringify(data),
  }))
}

export async function deleteArticle(id) {
  if (USE_MOCK) { await delay(); _articles = _articles.filter(a => a.id !== id); return null }
  return handleResponse(await fetch(`${API_URL}/api/admin/articles/${id}`, {
    method: 'DELETE', headers: authHeaders(),
  }))
}

// ════════════════════════════════════════════════════════════════
// MEETUPS  — stored in content_items WHERE type = 'meetup'
// Fields: title (event name), body (description), topic
// ════════════════════════════════════════════════════════════════

let _meetups = [
  { id: 'm1', title: 'Junior Dev Meetup — ירושלים', body: 'מפגש ג\'וניורים חודשי', topic: 'career',     type: 'meetup' },
  { id: 'm2', title: 'React Workshop Online',        body: 'סדנת React מעשית',       topic: 'interviews', type: 'meetup' },
]

export async function getMeetups() {
  if (USE_MOCK) { await delay(); return { meetups: [..._meetups] } }
  return handleResponse(await fetch(`${API_URL}/api/admin/meetups`, { headers: authHeaders() }))
}

export async function createMeetup(data) {
  if (USE_MOCK) {
    await delay()
    const item = { id: uid(), type: 'meetup', ...data }
    _meetups = [item, ..._meetups]
    return { meetup: item }
  }
  return handleResponse(await fetch(`${API_URL}/api/admin/meetups`, {
    method: 'POST', headers: authHeaders(), body: JSON.stringify(data),
  }))
}

export async function updateMeetup(id, data) {
  if (USE_MOCK) {
    await delay()
    _meetups = _meetups.map(m => m.id === id ? { ...m, ...data } : m)
    return { meetup: _meetups.find(m => m.id === id) }
  }
  return handleResponse(await fetch(`${API_URL}/api/admin/meetups/${id}`, {
    method: 'PUT', headers: authHeaders(), body: JSON.stringify(data),
  }))
}

export async function deleteMeetup(id) {
  if (USE_MOCK) { await delay(); _meetups = _meetups.filter(m => m.id !== id); return null }
  return handleResponse(await fetch(`${API_URL}/api/admin/meetups/${id}`, {
    method: 'DELETE', headers: authHeaders(),
  }))
}
