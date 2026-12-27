/**
 * jobSummarizeApi.js  —  API service layer for US 2.2.1 (AI Job Summarization)
 *
 * Calls POST /api/jobs/summarize and returns a JobDetails object on success.
 * On failure, throws a SummarizeApiError with a numeric `status` property so
 * the calling component can branch on the exact error code without coupling
 * itself to fetch internals.
 *
 * Token header pattern matches the rest of the project (applicationsApi.js).
 */

const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8001'

// ── Typed error ────────────────────────────────────────────────────────────

/**
 * Thrown by summarizeJob() on any non-OK response or network failure.
 *
 * @property {number | null} status  — HTTP status code, or null on network error.
 * @property {string}        detail  — Raw detail string from the server, if any.
 */
export class SummarizeApiError extends Error {
  /**
   * @param {number | null} status
   * @param {string} detail
   */
  constructor(status, detail) {
    super(detail || `POST /api/jobs/summarize failed: ${status}`)
    this.name = 'SummarizeApiError'
    this.status = status
    this.detail = detail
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

// ── Redirect-URL unwrapper ─────────────────────────────────────────────────

/**
 * Known redirect-wrapper patterns.
 * Each entry describes one host (or list of hosts) + path, and the query
 * parameter that holds the real destination URL.
 *
 * Only exact host+path matches are unwrapped — no glob/prefix matching —
 * so an attacker cannot craft a lookalike host to bypass the allowlist.
 */
const REDIRECT_PATTERNS = [
  // Google search / AMP redirect  ?url=...  or  ?q=...
  {
    hosts: ['google.com', 'www.google.com', 'google.co.il', 'www.google.co.il'],
    path: '/url',
    params: ['url', 'q'],
  },
  // Facebook external link wrapper  ?u=...
  {
    hosts: ['l.facebook.com', 'lm.facebook.com'],
    path: '/l.php',
    params: ['u'],
  },
  // LinkedIn redirect  ?url=...
  {
    hosts: ['linkedin.com', 'www.linkedin.com'],
    path: '/redir/redirect',
    params: ['url'],
  },
]

/**
 * Strips whitespace and attempts to extract the real destination URL from
 * known redirect-wrapper links (Google, Facebook, LinkedIn).
 *
 * Rules:
 * - Only http: and https: destinations are returned (blocks javascript:, data:, …).
 * - Maximum 2 unwrap passes to prevent infinite loops.
 * - Unknown short-link services (bit.ly, lnkd.in, …) are returned as-is.
 * - If `rawUrl` is not a valid URL at any point, the trimmed input is returned
 *   unchanged so that existing validation in summarizeJob() fires normally.
 *
 * @param {string} rawUrl
 * @returns {string}  The unwrapped destination URL, or the trimmed original.
 */
export function unwrapRedirectUrl(rawUrl) {
  let current = rawUrl.trim()
  const MAX_PASSES = 2

  for (let pass = 0; pass < MAX_PASSES; pass++) {
    let parsed

    try {
      parsed = new URL(current)
    } catch {
      // Not a valid URL — return as-is so the backend validator handles it.
      return current
    }

    const matchedPattern = REDIRECT_PATTERNS.find(
      p => p.hosts.includes(parsed.hostname) && parsed.pathname === p.path
    )

    if (!matchedPattern) {
      // No wrapper recognised — stop unwrapping.
      break
    }

    let extracted = null

    for (const param of matchedPattern.params) {
      const value = parsed.searchParams.get(param)
      if (value) {
        extracted = value
        break
      }
    }

    if (!extracted) {
      // Wrapper URL matched but the expected param is missing — stop.
      break
    }

    // Validate the extracted value is itself a parseable URL with a safe scheme.
    let extractedParsed
    try {
      extractedParsed = new URL(extracted)
    } catch {
      // The extracted value is not a valid URL — return current as-is.
      break
    }

    if (extractedParsed.protocol !== 'http:' && extractedParsed.protocol !== 'https:') {
      // Reject unsafe protocols (javascript:, data:, etc.).
      break
    }

    current = extracted
  }

  return current
}

// ── Public API ─────────────────────────────────────────────────────────────

/**
 * Submit a job-posting URL for AI summarization.
 *
 * @param {string} url  — Publicly accessible URL of a job posting.
 * @returns {Promise<JobDetails>}  — Structured job data returned by the backend.
 * @throws {SummarizeApiError}    — On any HTTP error or network failure.
 *
 * @typedef {Object} JobDetails
 * @property {string}        title
 * @property {string}        company
 * @property {string}        location
 * @property {string}        job_type
 * @property {string | null} experience_required
 * @property {string}        description_summary
 * @property {string[]}      requirements
 * @property {string[]}      nice_to_have
 * @property {string | null} salary_range
 * @property {string | null} application_deadline
 * @property {string | null} contact_email
 */
export async function summarizeJob(url) {
  // Unwrap known redirect wrappers (Google, Facebook, LinkedIn) before sending.
  // If the URL is not a known wrapper, unwrapRedirectUrl returns it unchanged.
  const resolvedUrl = unwrapRedirectUrl(url)

  let response

  try {
    response = await fetch(`${API_URL}/api/jobs/summarize`, {
      method: 'POST',
      headers: authHeaders(),
      body: JSON.stringify({ url: resolvedUrl }),
    })
  } catch (networkError) {
    // fetch() itself threw — DNS failure, connection refused, CORS preflight
    // blocked before the server responded, etc.
    throw new SummarizeApiError(null, networkError.message)
  }

  if (response.ok) {
    return response.json()
  }

  // Try to read the FastAPI `detail` field; fall back to empty string.
  let detail = ''
  try {
    const body = await response.json()
    detail = typeof body.detail === 'string' ? body.detail : ''
  } catch {
    // response body was not JSON — leave detail empty
  }

  throw new SummarizeApiError(response.status, detail)
}
