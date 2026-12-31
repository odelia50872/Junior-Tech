/**
 * contentApi.js  —  Public browsing service for Articles & Meetups (US 5.1.1)
 *
 * These are READ-ONLY public endpoints — no admin auth required.
 * Uses the same API_URL env var as the rest of the project.
 *
 * USE_MOCK = true  → in-memory sample data, no network calls.
 * USE_MOCK = false → hits GET /api/articles and GET /api/meetups on the backend.
 *
 * API SWAP: flip USE_MOCK to false — no other changes needed.
 */

const USE_MOCK = false
const API_URL  = import.meta.env.VITE_API_URL || 'http://localhost:8001'

async function handleResponse(res) {
  if (!res.ok) {
    const body = await res.json().catch(() => ({}))
    throw new Error(body.detail || `שגיאת שרת (${res.status})`)
  }
  return res.json()
}

function delay(ms = 350) { return new Promise(r => setTimeout(r, ms)) }

// ── Mock data ────────────────────────────────────────────────────

const MOCK_ARTICLES = [
  { id: 'a1', title: '5 טיפים לראיון טכני מוצלח',   body: 'כיצד להתכונן לראיון טכני: תרגול אלגוריתמים, הכנת שאלות למראיין ועוד.',  topic: 'interviews', type: 'article', created_at: '2025-07-10' },
  { id: 'a2', title: 'איך לכתוב קורות חיים שמקבלים תשובות', body: 'מדריך מעשי לכתיבת CV ממוקד לתפקידי פיתוח.',                          topic: 'career',     type: 'article', created_at: '2025-07-05' },
  { id: 'a3', title: 'React Hooks — מדריך למתחילים',   body: 'useState, useEffect, useCallback — הסבר מלא עם דוגמאות קוד.',          topic: 'career',     type: 'article', created_at: '2025-06-28' },
  { id: 'a4', title: 'כיצד לנהל משא ומתן על שכר',     body: 'טיפים לניהול שיחת שכר כג\'וניור: מחקר, עיתוי, וביטחון עצמי.',          topic: 'career',     type: 'article', created_at: '2025-06-20' },
  { id: 'a5', title: 'Git Flow — עבודה בצוות',         body: 'branching strategy, pull requests, וcode review — המדריך המלא.',        topic: 'career',     type: 'article', created_at: '2025-06-15' },
  { id: 'a6', title: 'לינקדאין לג\'וניורים',           body: 'איך לבנות פרופיל LinkedIn שמושך מגייסים ומקצועות ב-Tech.',              topic: 'interviews', type: 'article', created_at: '2025-06-10' },
]

const MOCK_MEETUPS = [
  { id: 'm1', title: 'Junior Dev Meetup — ירושלים', body: 'מפגש ג\'וניורים חודשי — נטוורקינג, הרצאות קצרות, שיתוף ניסיון.', topic: 'career',     type: 'meetup', created_at: '2025-08-15' },
  { id: 'm2', title: 'React Workshop Online',        body: 'סדנת React מעשית — Hooks, Context, ו-Performance.',            topic: 'career',     type: 'meetup', created_at: '2025-08-22' },
  { id: 'm3', title: 'Portfolio Review Night',       body: 'הצגת פרויקטים וקבלת פידבק ממפתחים בכירים.',                   topic: 'interviews', type: 'meetup', created_at: '2025-09-03' },
  { id: 'm4', title: 'Python for Data Science',      body: 'מבוא ל-pandas, numpy ו-sklearn עם תרגולים.',                   topic: 'career',     type: 'meetup', created_at: '2025-09-10' },
]

// ── Articles ─────────────────────────────────────────────────────

/**
 * @param {{ search?: string, category?: string }} params
 * @returns {Promise<{ articles: object[] }>}
 */
export async function getArticles({ search = '', category = '' } = {}) {
  if (USE_MOCK) {
    await delay()
    let list = [...MOCK_ARTICLES]
    if (category) list = list.filter(a => a.topic === category)
    if (search) {
      const q = search.toLowerCase()
      list = list.filter(a =>
        a.title.toLowerCase().includes(q) || (a.body || '').toLowerCase().includes(q)
      )
    }
    return { articles: list }
  }

  const url = new URL(`${API_URL}/api/articles`)
  if (search)   url.searchParams.set('search', search)
  if (category) url.searchParams.set('topic', category)
  return handleResponse(await fetch(url.toString()))
}

// ── Meetups ──────────────────────────────────────────────────────

/**
 * @param {{ search?: string, upcomingOnly?: boolean }} params
 * @returns {Promise<{ meetups: object[] }>}
 */
export async function getMeetups({ search = '', upcomingOnly = false } = {}) {
  if (USE_MOCK) {
    await delay()
    let list = [...MOCK_MEETUPS]
    if (search) {
      const q = search.toLowerCase()
      list = list.filter(m =>
        m.title.toLowerCase().includes(q) || (m.body || '').toLowerCase().includes(q)
      )
    }
    return { meetups: list }
  }

  const url = new URL(`${API_URL}/api/meetups`)
  if (search)       url.searchParams.set('search', search)
  if (upcomingOnly) url.searchParams.set('upcoming_only', 'true')
  return handleResponse(await fetch(url.toString()))
}

// ── Helpers ──────────────────────────────────────────────────────

export const ARTICLE_CATEGORIES = ['interviews', 'career']

export function formatEventDate(isoString) {
  if (!isoString) return ''
  const [datePart, timePart] = isoString.split('T')
  if (!datePart) return ''
  const [y, m, d] = datePart.split('-')
  const time = timePart ? timePart.slice(0, 5) : ''
  return time ? `${d}/${m}/${y} בשעה ${time}` : `${d}/${m}/${y}`
}

export function formatArticleDate(isoString) {
  if (!isoString) return ''
  // Handle both 'YYYY-MM-DD' and full ISO 'YYYY-MM-DDTHH:mm:ss+00:00'
  const datePart = isoString.split('T')[0]
  const [y, m, d] = datePart.split('-')
  if (!y || !m || !d) return ''
  return `${d}/${m}/${y}`
}
