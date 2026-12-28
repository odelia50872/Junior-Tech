/**
 * JobDetailsPage.jsx  —  S6: Job details
 *
 * Shows the full job (company, description, requirements, location, scope,
 * publish date, external apply link), an "add to tracker" button and the
 * company's anonymous response stats computed by the server.
 *
 * Route: /jobs/:jobId  (protected — junior or content manager, also enforced by the API)
 *
 * Content managers see the same page but without "add to tracker"
 * (they don't apply to jobs), and "back" leads to their own dashboard.
 * API:   services/jobsApi.js → getJobDetails()
 */

import React, { useEffect, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { getJobDetails } from '../services/jobsApi'
import AddApplicationModal from '../components/AddApplicationModal'
import './JobDetailsPage.css'

/** jobs.scope enum → Hebrew label */
const SCOPE_LABELS = {
  full_time:  'משרה מלאה',
  part_time:  'משרה חלקית',
  contract:   'פרויקט / חוזה',
  internship: 'התמחות',
}

export default function JobDetailsPage() {
  const { jobId }  = useParams()
  const navigate   = useNavigate()
  const [data,      setData]      = useState(null)
  const [loading,   setLoading]   = useState(true)
  const [error,     setError]     = useState('')
  const [showModal, setShowModal] = useState(false)
  const [added,     setAdded]     = useState(false)

  const user       = JSON.parse(localStorage.getItem('jt_user') || 'null')
  const isJunior   = user?.role === 'junior'
  const backPath   = isJunior ? '/jobs' : '/content'
  const backLabel  = isJunior ? '← חזרה ללוח המשרות' : '← חזרה לניהול תוכן'

  useEffect(() => {
    let cancelled = false
    setLoading(true)
    setError('')
    getJobDetails(jobId)
      .then(res => { if (!cancelled) setData(res) })
      .catch(err => {
        if (cancelled) return
        if (err.status === 404)      setError('המשרה לא נמצאה')
        else if (err.status === 401) setError('יש להתחבר מחדש כדי לצפות במשרה')
        else if (err.status === 403) setError('אין לך הרשאה לצפות במשרה זו')
        else                         setError(err.message || 'טעינת המשרה נכשלה')
      })
      .finally(() => { if (!cancelled) setLoading(false) })
    return () => { cancelled = true }
  }, [jobId])

  return (
    <div className="job-details">
      <header className="job-details__header">
        <button
          type="button"
          className="job-details__back-btn"
          onClick={() => navigate(backPath)}
        >
          {backLabel}
        </button>
      </header>

      {loading && <p className="job-details__status">טוען פרטי משרה...</p>}
      {!loading && error && (
        <p className="job-details__status job-details__status--error" role="alert">{error}</p>
      )}

      {!loading && !error && data && (
        <JobDetailsContent
          job={data.job}
          stats={data.response_stats}
          added={added}
          canTrack={isJunior}
          onAddClick={() => setShowModal(true)}
        />
      )}

      {showModal && data && isJunior && (
        <AddApplicationModal
          job={{
            id:           data.job.id,
            title:        data.job.title,
            company_name: data.job.company_name || '',
          }}
          onClose={() => setShowModal(false)}
          onAdded={() => { setShowModal(false); setAdded(true) }}
        />
      )}
    </div>
  )
}

function JobDetailsContent({ job, stats, added, canTrack, onAddClick }) {
  const applyUrl = safeHttpUrl(job.apply_url)

  return (
    <article className="job-details__card" aria-label={`פרטי משרה: ${job.title}`}>
      <h1 className="job-details__title">{job.title}</h1>
      <p className="job-details__company">🏢 {job.company_name || 'חברה לא ידועה'}</p>

      <dl className="job-details__meta">
        <div><dt>מיקום</dt><dd>📍 {job.location || 'לא צוין'}</dd></div>
        <div><dt>היקף משרה</dt><dd>{SCOPE_LABELS[job.scope] || job.scope || 'לא צוין'}</dd></div>
        <div><dt>תאריך פרסום</dt><dd>{formatDate(job.published_at) || 'לא צוין'}</dd></div>
      </dl>

      <section className="job-details__section">
        <h2>תיאור התפקיד</h2>
        <p className="job-details__text">{job.description || 'לא צוין תיאור'}</p>
      </section>

      <section className="job-details__section">
        <h2>דרישות</h2>
        <p className="job-details__text">{job.requirements || 'לא צוינו דרישות'}</p>
      </section>

      <ResponseStats stats={stats} />

      <div className="job-details__actions">
        {applyUrl && (
          <a
            className="job-details__apply-link"
            href={applyUrl}
            target="_blank"
            rel="noopener noreferrer"
          >
            להגשת מועמדות באתר החברה ↗
          </a>
        )}
        {canTrack && (
          <button
            type="button"
            className="job-details__track-btn"
            onClick={onAddClick}
            disabled={added}
          >
            {added ? '✓ נוסף למעקב' : 'הוספה למעקב'}
          </button>
        )}
      </div>
    </article>
  )
}

/** Company response stats box (criteria 3 + 4). */
function ResponseStats({ stats }) {
  return (
    <section className="job-details__section job-details__stats" aria-label="נתוני היענות">
      <h2>נתוני היענות של החברה</h2>
      {stats?.enough_data ? (
        <>
          <p className="job-details__stats-main">
            מתוך {stats.applications} הגשות של ג'וניורים, {stats.interviewed} הוזמנו לראיון
          </p>
          <p className="job-details__stats-note">לפי דיווחי משתמשים</p>
        </>
      ) : (
        <p className="job-details__stats-empty">אין עדיין מספיק נתונים</p>
      )}
    </section>
  )
}

/** Only allow http(s) links, so a bad apply_url can't run script. */
function safeHttpUrl(url) {
  if (!url) return null
  try {
    const u = new URL(url)
    return u.protocol === 'http:' || u.protocol === 'https:' ? u.href : null
  } catch {
    return null
  }
}

/** ISO date/datetime → DD/MM/YYYY */
function formatDate(iso) {
  if (!iso) return ''
  const [y, m, d] = iso.slice(0, 10).split('-')
  return d && m && y ? `${d}/${m}/${y}` : ''
}
