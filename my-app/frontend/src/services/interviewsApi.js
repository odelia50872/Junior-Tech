/**
 * interviewsApi.js  —  Interview Simulator API service layer (US 4.1.1 / US 4.1.2)
 *
 * Mirrors the auth/base-URL conventions of applicationsApi.js and jobSummarizeApi.js:
 *   - API_URL from VITE_API_URL env var, fallback to localhost:8001
 *   - Bearer JWT from localStorage key 'jt_token'
 *   - Non-OK responses throw an InterviewApiError with { status, detail, retryAfter }
 *
 * Endpoints:
 *   POST /api/interviews/tailored/start  → { mode, application_id, job_title, company_name, questions[] }
 *   POST /api/interviews/general/start   → { mode, domain, questions[] }
 *   POST /api/interviews/feedback        → { mode, feedback: { strengths[], improvements[], topics_to_review[] }, saved }
 */

const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8001'

// ── Typed error ────────────────────────────────────────────────────────────

/**
 * Thrown by any interview API call on a non-OK response or network failure.
 *
 * @property {number | null} status      — HTTP status code, or null on network error.
 * @property {string}        detail      — Server detail message or fallback text.
 * @property {number | null} retryAfter  — Seconds from Retry-After header (429 only).
 */
export class InterviewApiError extends Error {
  /**
   * @param {number | null} status
   * @param {string} detail
   * @param {number | null} [retryAfter]
   */
  constructor(status, detail, retryAfter = null) {
    super(detail || `Interview API error: ${status}`)
    this.name = 'InterviewApiError'
    this.status = status
    this.detail = detail
    this.retryAfter = retryAfter
  }
}

// ── Auth helper (matches applicationsApi.js) ───────────────────────────────

function authHeaders() {
  const token = localStorage.getItem('jt_token')
  return {
    'Content-Type': 'application/json',
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
  }
}

// ── Shared fetch wrapper ───────────────────────────────────────────────────

/**
 * POST to an interview endpoint, returning the parsed JSON body.
 * Throws InterviewApiError on any non-OK response or network failure.
 *
 * @param {string} path   — e.g. '/api/interviews/tailored/start'
 * @param {object} body   — Request payload (JSON-serialisable)
 * @returns {Promise<object>}
 */
async function postInterview(path, body) {
  let response

  try {
    response = await fetch(`${API_URL}${path}`, {
      method: 'POST',
      headers: authHeaders(),
      body: JSON.stringify(body),
    })
  } catch (networkError) {
    // fetch() threw before a response arrived — DNS, connection refused, etc.
    throw new InterviewApiError(null, networkError.message, null)
  }

  if (response.ok) {
    return response.json()
  }

  // Parse Retry-After on 429
  let retryAfter = null
  if (response.status === 429) {
    const raw = response.headers.get('Retry-After')
    if (raw) {
      const parsed = parseInt(raw, 10)
      if (!isNaN(parsed)) retryAfter = parsed
    }
  }

  // Try to read FastAPI detail
  let detail = ''
  try {
    const errBody = await response.json()
    detail = typeof errBody.detail === 'string' ? errBody.detail : ''
  } catch {
    // response body was not JSON
  }

  throw new InterviewApiError(response.status, detail, retryAfter)
}

// ── Public API ─────────────────────────────────────────────────────────────

/**
 * Start a tailored mock interview for an application in 'interview' status.
 *
 * @param {string} applicationId  — UUID of the application row
 * @returns {Promise<{
 *   mode: 'tailored',
 *   application_id: string,
 *   job_title: string | null,
 *   company_name: string | null,
 *   questions: Array<{ id: number, text: string, type: 'technical'|'behavioral' }>
 * }>}
 * @throws {InterviewApiError}
 */
export async function startTailoredInterview(applicationId) {
  return postInterview('/api/interviews/tailored/start', {
    application_id: applicationId,
  })
}

/**
 * Start a general mock interview for a given domain.
 *
 * @param {'Frontend'|'Backend'|'QA'|'Fullstack'} domain
 * @returns {Promise<{
 *   mode: 'general',
 *   domain: string,
 *   questions: Array<{ id: number, text: string, type: 'technical'|'behavioral' }>
 * }>}
 * @throws {InterviewApiError}
 */
export async function startGeneralInterview(domain) {
  return postInterview('/api/interviews/general/start', { domain })
}

/**
 * Submit all answers and request AI feedback for a completed session.
 *
 * @param {{
 *   mode: 'tailored'|'general',
 *   application_id?: string,
 *   domain?: string,
 *   job_title?: string,
 *   questions: Array<{ id: number, text: string, type: string }>,
 *   answers: string[]
 * }} payload
 * @returns {Promise<{
 *   mode: string,
 *   feedback: { strengths: string[], improvements: string[], topics_to_review: string[] },
 *   saved: boolean,
 *   application_id?: string,
 *   domain?: string
 * }>}
 * @throws {InterviewApiError}
 */
export async function submitInterviewFeedback(payload) {
  return postInterview('/api/interviews/feedback', payload)
}
