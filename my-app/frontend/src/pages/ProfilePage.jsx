/**
 * ProfilePage.jsx  —  User Profile & Default Search Preferences (US 1.2.1)
 *
 * Two sections:
 *   1. Personal Details  — full_name, email (read-only), career_stage, bio
 *   2. Search Preferences — pref_domains (multi), pref_locations (multi),
 *                           pref_scope, pref_experience
 *
 * Validation, loading state, success toast, and error banner are all handled
 * here. The data layer lives entirely in profileService.js — swap USE_MOCK
 * there when the backend is ready.
 */

import React, { useEffect, useState, useCallback } from 'react'
import { useNavigate } from 'react-router-dom'
import { getUserProfile, updateUserProfile } from '../services/profileService'
import './ProfilePage.css'

// ── Option lists (shared with JobFilters) ───────────────────────
const DOMAIN_OPTIONS    = ['Fullstack', 'Backend', 'Frontend', 'QA', 'Data']
const LOCATION_OPTIONS  = ['ירושלים', 'תל אביב', 'מרכז', 'צפון', 'חיפה', 'היברידי/מרחוק']
const SCOPE_OPTIONS     = ['משרה מלאה', 'משרת סטודנט', 'חלקית']
const EXPERIENCE_OPTIONS = ['ללא ניסיון', '0–1 שנים', '1–2 שנים']
const CAREER_STAGE_OPTIONS = [
  { value: 'student',           label: 'סטודנט/ית' },
  { value: 'graduate',          label: 'בוגר/ת טרי/ה' },
  { value: 'bootcamp_graduate', label: 'בוגר/ת קורס' },
  { value: 'junior',            label: 'ג\'וניור/ית' },
]

// ── Validation ──────────────────────────────────────────────────
function validate(form) {
  const errors = {}
  if (!form.full_name.trim())
    errors.full_name = 'שם מלא הוא שדה חובה'
  if (form.full_name.trim().length > 60)
    errors.full_name = 'שם מלא לא יכול לעלות על 60 תווים'
  if (!form.career_stage)
    errors.career_stage = 'יש לבחור שלב בקריירה'
  if (form.bio.length > 300)
    errors.bio = 'הביוגרפיה לא יכולה לעלות על 300 תווים'
  return errors
}

// ── Component ───────────────────────────────────────────────────
export default function ProfilePage() {
  const navigate = useNavigate()

  const [form, setForm]       = useState(null)       // null = loading
  const [errors, setErrors]   = useState({})
  const [saveStatus, setSave] = useState('idle')     // idle | saving | success | error
  const [saveError, setSaveError] = useState('')

  // ── Load profile on mount ──────────────────────────────────
  useEffect(() => {
    getUserProfile()
      .then(profile => setForm(profile))
      .catch(() => {
        // If fetch fails just pre-fill from localStorage so the user
        // isn't blocked — they can still fill and save.
        const stored = JSON.parse(localStorage.getItem('jt_user') || '{}')
        setForm({
          full_name:       stored.full_name  || '',
          email:           stored.email      || '',
          career_stage:    stored.career_stage || '',
          bio:             '',
          pref_domains:    [],
          pref_locations:  [],
          pref_scope:      '',
          pref_experience: '',
        })
      })
  }, [])

  // ── Dismiss toast after 3 s ────────────────────────────────
  useEffect(() => {
    if (saveStatus !== 'success') return
    const t = setTimeout(() => setSave('idle'), 3000)
    return () => clearTimeout(t)
  }, [saveStatus])

  // ── Field helpers ──────────────────────────────────────────
  function handleField(field, value) {
    setForm(prev => ({ ...prev, [field]: value }))
    setErrors(prev => ({ ...prev, [field]: undefined }))
  }

  /** Toggle an item in a multi-select array field. */
  function handleMultiToggle(field, value) {
    setForm(prev => {
      const current = prev[field] || []
      const next = current.includes(value)
        ? current.filter(v => v !== value)
        : [...current, value]
      return { ...prev, [field]: next }
    })
  }

  // ── Submit ─────────────────────────────────────────────────
  async function handleSubmit(e) {
    e.preventDefault()
    setSaveError('')

    const validationErrors = validate(form)
    if (Object.keys(validationErrors).length > 0) {
      setErrors(validationErrors)
      return
    }

    setSave('saving')
    try {
      await updateUserProfile(form)
      // Keep localStorage full_name in sync for the dashboard greeting
      const stored = JSON.parse(localStorage.getItem('jt_user') || '{}')
      localStorage.setItem('jt_user', JSON.stringify({ ...stored, full_name: form.full_name }))
      setSave('success')
    } catch (err) {
      setSave('error')
      setSaveError(err.message || 'שגיאה בשמירת הפרופיל, נסי שנית')
    }
  }

  // ── Render: loading skeleton ───────────────────────────────
  if (!form) {
    return (
      <div className="profile-page">
        <p className="profile-loading">טוען פרופיל...</p>
      </div>
    )
  }

  const isSaving = saveStatus === 'saving'

  return (
    <div className="profile-page">

      {/* ── Page header ──────────────────────────────────────── */}
      <header className="profile-header">
        <div className="profile-header__top">
          <h1 className="profile-title">👤 הפרופיל שלי</h1>
          <button
            className="profile-back-btn"
            onClick={() => navigate('/dashboard')}
            type="button"
          >
            ← חזרה לדשבורד
          </button>
        </div>
        <p className="profile-subtitle">עדכן/י פרטים אישיים והעדפות חיפוש</p>
      </header>

      <hr className="profile-divider" />

      {/* ── Success toast ─────────────────────────────────────── */}
      {saveStatus === 'success' && (
        <div className="profile-toast profile-toast--success" role="status">
          ✅ הפרופיל עודכן בהצלחה
        </div>
      )}

      {/* ── Error banner ──────────────────────────────────────── */}
      {saveStatus === 'error' && (
        <div className="profile-toast profile-toast--error" role="alert">
          ❌ {saveError}
        </div>
      )}

      <form onSubmit={handleSubmit} noValidate>

        {/* ════════════════════════════════════════════════════
            SECTION 1 — Personal Details
        ════════════════════════════════════════════════════ */}
        <section className="profile-section">
          <h2 className="profile-section__title">פרטים אישיים</h2>

          {/* Full name */}
          <Field label="שם מלא" required error={errors.full_name}>
            <input
              type="text"
              className={fieldClass(errors.full_name)}
              value={form.full_name}
              onChange={e => handleField('full_name', e.target.value)}
              placeholder="ישראל ישראלי"
              maxLength={60}
            />
          </Field>

          {/* Email — read-only */}
          <Field label="אימייל" hint="לא ניתן לשינוי">
            <input
              type="email"
              className="profile-input profile-input--readonly"
              value={form.email}
              readOnly
              disabled
            />
          </Field>

          {/* Career stage */}
          <Field label="שלב בקריירה" required error={errors.career_stage}>
            <select
              className={fieldClass(errors.career_stage)}
              value={form.career_stage}
              onChange={e => handleField('career_stage', e.target.value)}
            >
              <option value="">בחר/י שלב בקריירה</option>
              {CAREER_STAGE_OPTIONS.map(opt => (
                <option key={opt.value} value={opt.value}>{opt.label}</option>
              ))}
            </select>
          </Field>

          {/* Bio */}
          <Field
            label="כישורים / טכנולוגיות"
            hint={`${form.bio.length}/300`}
            error={errors.bio}
          >
            <textarea
              className={fieldClass(errors.bio) + ' profile-textarea'}
              value={form.bio}
              onChange={e => handleField('bio', e.target.value)}
              placeholder="לדוגמה: React, Python, SQL, עבודת צוות..."
              maxLength={300}
              rows={3}
            />
          </Field>
        </section>

        {/* ════════════════════════════════════════════════════
            SECTION 2 — Default Search Preferences
        ════════════════════════════════════════════════════ */}
        <section className="profile-section">
          <h2 className="profile-section__title">העדפות חיפוש ברירת מחדל</h2>
          <p className="profile-section__hint">
            בחירות אלה ישמשו כברירת מחדל בלוח המשרות
          </p>

          {/* Preferred domains (multi-select chips) */}
          <Field label="תחום מועדף">
            <ChipGroup
              options={DOMAIN_OPTIONS}
              selected={form.pref_domains}
              onToggle={v => handleMultiToggle('pref_domains', v)}
            />
          </Field>

          {/* Preferred locations (multi-select chips) */}
          <Field label="מיקום מועדף">
            <ChipGroup
              options={LOCATION_OPTIONS}
              selected={form.pref_locations}
              onToggle={v => handleMultiToggle('pref_locations', v)}
            />
          </Field>

          {/* Preferred scope */}
          <Field label="היקף משרה">
            <select
              className="profile-input"
              value={form.pref_scope}
              onChange={e => handleField('pref_scope', e.target.value)}
            >
              <option value="">ללא העדפה</option>
              {SCOPE_OPTIONS.map(opt => (
                <option key={opt} value={opt}>{opt}</option>
              ))}
            </select>
          </Field>

          {/* Experience level */}
          <Field label="רמת ניסיון">
            <select
              className="profile-input"
              value={form.pref_experience}
              onChange={e => handleField('pref_experience', e.target.value)}
            >
              <option value="">ללא העדפה</option>
              {EXPERIENCE_OPTIONS.map(opt => (
                <option key={opt} value={opt}>{opt}</option>
              ))}
            </select>
          </Field>
        </section>

        {/* ── Save button ───────────────────────────────────── */}
        <div className="profile-actions">
          <button
            type="submit"
            className="profile-save-btn"
            disabled={isSaving}
          >
            {isSaving ? 'שומר...' : 'שמור שינויים'}
          </button>
        </div>

      </form>
    </div>
  )
}

// ── Sub-components ───────────────────────────────────────────────

/** Labelled form field wrapper with optional hint and error message. */
function Field({ label, hint, required, error, children }) {
  return (
    <div className="profile-field">
      <div className="profile-field__header">
        <label className="profile-label">
          {label}
          {required && <span className="profile-required"> *</span>}
        </label>
        {hint && <span className="profile-hint">{hint}</span>}
      </div>
      {children}
      {error && <span className="profile-error" role="alert">{error}</span>}
    </div>
  )
}

/** Toggleable chip buttons for multi-select fields. */
function ChipGroup({ options, selected, onToggle }) {
  return (
    <div className="chip-group">
      {options.map(opt => (
        <button
          key={opt}
          type="button"
          className={`chip ${selected.includes(opt) ? 'chip--active' : ''}`}
          onClick={() => onToggle(opt)}
          aria-pressed={selected.includes(opt)}
        >
          {opt}
        </button>
      ))}
    </div>
  )
}

/** Returns the correct CSS class for an input based on error state. */
function fieldClass(error) {
  return `profile-input${error ? ' profile-input--error' : ''}`
}
