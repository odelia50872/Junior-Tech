/**
 * profileService.js  —  Data layer for US 1.2.1 (User Profile & Preferences)
 *
 * Currently uses an in-memory mock so the page works without a backend.
 *
 * API SWAP GUIDE — when GET/PUT /api/users/me/profile are ready:
 *   1. Set USE_MOCK = false  (or delete the mock block entirely).
 *   2. The two exported functions keep the same signatures and return shapes,
 *      so ProfilePage.jsx needs zero changes.
 *
 * Token header pattern matches the rest of the project (LoginForm.jsx).
 */

import axios from 'axios'

const API_URL  = import.meta.env.VITE_API_URL || 'http://localhost:8001'
const USE_MOCK = true   // ← flip to false when backend is ready

// ── In-memory mock store ────────────────────────────────────────
// Pre-populated from localStorage so the name/email already look right
// on first load. Backend will be the real source of truth once live.
function buildInitialMock() {
  const stored = JSON.parse(localStorage.getItem('jt_user') || '{}')
  return {
    full_name:        stored.full_name  || 'אביטל כהן',
    email:            stored.email      || 'avital@example.com',
    career_stage:     stored.career_stage || 'student',
    bio:              '',
    pref_domains:     [],
    pref_locations:   [],
    pref_scope:       '',
    pref_experience:  '',
  }
}

let _mockProfile = buildInitialMock()

// ── Public API ──────────────────────────────────────────────────

/**
 * Fetch the current user's profile.
 * @returns {Promise<object>} profile object
 */
export async function getUserProfile() {
  if (USE_MOCK) {
    await delay(400)
    return { ..._mockProfile }
  }

  const token = localStorage.getItem('jt_token')
  const res   = await axios.get(`${API_URL}/api/users/me/profile`, {
    headers: { Authorization: `Bearer ${token}` },
  })
  return res.data
}

/**
 * Save the current user's profile.
 * @param {object} profileData  - Full profile object to persist
 * @returns {Promise<object>}   - Updated profile object echoed back
 */
export async function updateUserProfile(profileData) {
  if (USE_MOCK) {
    await delay(600)
    // Simulate a random save failure ~10% of the time so we can test the error state
    if (Math.random() < 0.1) throw new Error('שגיאת שרת מדומה')
    _mockProfile = { ..._mockProfile, ...profileData }
    return { ..._mockProfile }
  }

  const token = localStorage.getItem('jt_token')
  const res   = await axios.put(`${API_URL}/api/users/me/profile`, profileData, {
    headers: { Authorization: `Bearer ${token}` },
  })
  return res.data
}

// ── Helpers ─────────────────────────────────────────────────────
function delay(ms) {
  return new Promise(resolve => setTimeout(resolve, ms))
}
