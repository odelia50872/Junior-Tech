/**
 * JobSummarizerPage.jsx  —  AI Job Summarization (US 2.2.1)
 *
 * Lets a logged-in junior paste an external job-posting URL and get back
 * a structured Hebrew summary powered by the backend's Gemini integration.
 *
 * API: POST /api/jobs/summarize  — see services/jobSummarizeApi.js
 */

import React, { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { summarizeJob, SummarizeApiError } from '../services/jobSummarizeApi'
import './JobSummarizerPage.css'

// ── Error message map ──────────────────────────────────────────────────────
// Maps HTTP status codes (and null for network errors) to user-facing Hebrew.

/**
 * @param {SummarizeApiError} error
 * @returns {string}
 */
function hebrewErrorMessage(error) {
  switch (error.status) {
    case 400:
      return 'לא ניתן לגשת לכתובת שהוזנה. ודא/י שהקישור ציבורי ותקין.'
    case 422:
      return 'הקישור אינו מוביל למשרה תקינה. אנא הכנס/י קישור למודעת דרושים.'
    case 429:
      return 'בוצעו יותר מדי בקשות בזמן קצר. אנא המתן/י רגע ונסה/י שוב.'
    case 502:
    case 503:
      return 'שגיאה זמנית בשרת ה-AI. אנא נסה/י שוב מאוחר יותר.'
    case null:
      // fetch() threw before a response arrived — network/CORS/DNS failure
      return 'לא ניתן להתחבר לשרת. בדוק/י את החיבור לאינטרנט ונסה/י שוב.'
    default:
      return 'אירעה שגיאה בלתי צפויה. אנא נסה/י שוב מאוחר יותר.'
  }
}

// ── Component ──────────────────────────────────────────────────────────────

export default function JobSummarizerPage() {
  const navigate = useNavigate()

  const [url, setUrl]           = useState('')
  const [urlError, setUrlError] = useState('')   // client-side validation msg
  const [status, setStatus]     = useState('idle')   // idle | loading | success | error
  const [apiError, setApiError] = useState('')
  const [result, setResult]     = useState(null)

  // ── Form submission ──────────────────────────────────────────
  async function handleSubmit(event) {
    event.preventDefault()

    const trimmed = url.trim()

    // Client-side: reject empty input immediately
    if (!trimmed) {
      setUrlError('יש להזין קישור למשרה לפני השליחה.')
      return
    }

    setUrlError('')
    setApiError('')
    setResult(null)
    setStatus('loading')

    try {
      const jobDetails = await summarizeJob(trimmed)
      setResult(jobDetails)
      setStatus('success')
    } catch (err) {
      if (err instanceof SummarizeApiError) {
        setApiError(hebrewErrorMessage(err))
      } else {
        // Unexpected non-API error (programming error, etc.)
        setApiError('אירעה שגיאה בלתי צפויה. אנא נסה/י שוב.')
      }
      setStatus('error')
    }
  }

  // ── URL input change — clear validation error on edit ────────
  function handleUrlChange(event) {
    setUrl(event.target.value)
    if (urlError) setUrlError('')
  }

  const isLoading = status === 'loading'

  return (
    <div className="summarizer-page">

      {/* ── Page header ──────────────────────────────────────── */}
      <header className="summarizer-header">
        <div className="summarizer-header__top">
          <h1 className="summarizer-title">🤖 סיכום משרה בעזרת AI</h1>
          <button
            type="button"
            className="summarizer-back-btn"
            onClick={() => navigate('/dashboard')}
          >
            ← חזרה לדשבורד
          </button>
        </div>
        <p className="summarizer-subtitle">
          הדבק/י קישור למשרה חיצונית וקבל/י סיכום מובנה תוך שניות
        </p>
      </header>

      <hr className="summarizer-divider" />

      {/* ── Input form ───────────────────────────────────────── */}
      <form className="summarizer-form" onSubmit={handleSubmit} noValidate>
        <label className="summarizer-form__label" htmlFor="job-url-input">
          קישור למשרה
        </label>

        <div className="summarizer-form__input-row">
          <input
            id="job-url-input"
            type="url"
            className={
              'summarizer-form__input' +
              (urlError ? ' summarizer-form__input--error' : '')
            }
            placeholder="https://www.example.com/jobs/frontend-developer"
            value={url}
            onChange={handleUrlChange}
            disabled={isLoading}
            aria-describedby={urlError ? 'url-validation-error' : undefined}
            dir="ltr"
          />
          <button
            type="submit"
            className="summarizer-form__submit"
            disabled={isLoading}
          >
            {isLoading ? 'מסכם...' : 'סכם משרה'}
          </button>
        </div>

        {urlError && (
          <p
            id="url-validation-error"
            className="summarizer-form__validation-error"
            role="alert"
          >
            {urlError}
          </p>
        )}
      </form>

      {/* ── Loading indicator ────────────────────────────────── */}
      {isLoading && (
        <div className="summarizer-loading" aria-live="polite">
          <span className="summarizer-spinner" aria-hidden="true" />
          מסכם את המשרה...
        </div>
      )}

      {/* ── API error banner ─────────────────────────────────── */}
      {status === 'error' && (
        <div className="summarizer-error" role="alert">
          {apiError}
        </div>
      )}

      {/* ── Result card ──────────────────────────────────────── */}
      {status === 'success' && result && (
        <ResultCard job={result} />
      )}

    </div>
  )
}

// ── ResultCard ─────────────────────────────────────────────────────────────

/**
 * Renders the structured JobDetails returned by the backend.
 *
 * @param {{ job: import('../services/jobSummarizeApi').JobDetails }} props
 */
function ResultCard({ job }) {
  return (
    <article className="summarizer-result" aria-label="תוצאות סיכום המשרה">

      {/* ── Title ──────────────────────────────────────────── */}
      <h2 className="summarizer-result__title" dir="auto">{job.title}</h2>

      {/* ── Company / location / type row ──────────────────── */}
      <div className="summarizer-result__company-row">
        <span>🏢 <span dir="auto">{job.company}</span></span>
        <span>📍 <span dir="auto">{job.location}</span></span>
        <span>🕐 <span dir="auto">{job.job_type}</span></span>
        {job.experience_required && (
          <span>🎓 <span dir="auto">{job.experience_required}</span></span>
        )}
      </div>

      <hr className="summarizer-result__divider" />

      {/* ── Description summary ──────────────────────────── */}
      <h3 className="summarizer-result__section-heading">תקציר התפקיד</h3>
      <p className="summarizer-result__summary" dir="auto">{job.description_summary}</p>

      {/* ── Requirements ─────────────────────────────────── */}
      <h3 className="summarizer-result__section-heading">דרישות חובה</h3>
      <ul className="summarizer-result__list">
        {job.requirements.map((req, index) => (
          <li key={index}><span dir="auto">{req}</span></li>
        ))}
      </ul>

      {/* ── Nice to have (only when present) ─────────────── */}
      {job.nice_to_have.length > 0 && (
        <>
          <h3 className="summarizer-result__section-heading">יתרון</h3>
          <ul className="summarizer-result__list">
            {job.nice_to_have.map((item, index) => (
              <li key={index}><span dir="auto">{item}</span></li>
            ))}
          </ul>
        </>
      )}

      {/* ── Optional metadata chips ──────────────────────── */}
      <OptionalMeta job={job} />

    </article>
  )
}

// ── OptionalMeta ───────────────────────────────────────────────────────────

/**
 * Renders salary, deadline, and contact email as small chips when present.
 * Renders nothing when all three are null.
 *
 * @param {{ job: import('../services/jobSummarizeApi').JobDetails }} props
 */
function OptionalMeta({ job }) {
  const hasAny = job.salary_range || job.application_deadline || job.contact_email
  if (!hasAny) return null

  return (
    <>
      <hr className="summarizer-result__divider" />
      <div className="summarizer-result__meta-chips">
        {job.salary_range && (
          <span className="summarizer-result__chip">💰 {job.salary_range}</span>
        )}
        {job.application_deadline && (
          <span className="summarizer-result__chip">
            📅 הגשה עד: {formatDeadline(job.application_deadline)}
          </span>
        )}
        {job.contact_email && (
          <span className="summarizer-result__chip">✉️ {job.contact_email}</span>
        )}
      </div>
    </>
  )
}

// ── Helpers ────────────────────────────────────────────────────────────────

/**
 * Formats an ISO-8601 date string (YYYY-MM-DD) to DD/MM/YYYY.
 * Falls back to the raw string if the format is unexpected.
 *
 * @param {string} isoDate
 * @returns {string}
 */
function formatDeadline(isoDate) {
  const parts = isoDate.split('-')
  if (parts.length === 3) {
    const [y, m, d] = parts
    return `${d}/${m}/${y}`
  }
  return isoDate
}
