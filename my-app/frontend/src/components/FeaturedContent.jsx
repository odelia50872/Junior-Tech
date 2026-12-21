/**
 * FeaturedContent.jsx
 *
 * Owner : Developer #5 — Categories feature
 * APIs  :
 *   GET   /api/jobs/preview             → job list (from Dev #4)
 *   GET   /api/jobs/categories          → allowed category values
 *   PATCH /api/jobs/{job_id}/category   → update a job's category
 *
 * Renders the list of jobs (re-using the same preview endpoint that
 * Dev #4 uses, so no duplicate DB queries) and attaches a CategoryEditor
 * widget to each card, letting the user change and save a job's category.
 *
 * Dev #4 owns /api/jobs/preview — we only READ from it, never modify it.
 */

import React, { useCallback, useEffect, useState } from 'react'
import CategoryEditor from './CategoryEditor'

const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000'

export default function FeaturedContent() {
  const [jobs,  setJobs]  = useState([])
  const [error, setError] = useState(false)

  // ── load jobs on mount ────────────────────────────────────────────────────
  useEffect(() => {
    fetch(`${API_URL}/api/jobs/preview`)
      .then(res => {
        if (!res.ok) throw new Error('jobs preview fetch failed')
        return res.json()
      })
      .then(data => setJobs(data.jobs ?? data))
      .catch(() => setError(true))
  }, [])

  // ── called by CategoryEditor after a successful PATCH ─────────────────────
  const handleCategoryUpdate = useCallback((updatedJob) => {
    setJobs(prev =>
      prev.map(j => (j.id === updatedJob.id ? { ...j, ...updatedJob } : j))
    )
  }, [])

  // ── render ─────────────────────────────────────────────────────────────────
  if (error) {
    return (
      <div style={styles.wrapper}>
        <p style={styles.errorMsg}>לא ניתן לטעון משרות כרגע</p>
      </div>
    )
  }

  if (jobs.length === 0) {
    return (
      <div style={styles.wrapper}>
        <p style={styles.loadingMsg}>טוען משרות...</p>
      </div>
    )
  }

  return (
    <div style={styles.wrapper}>
      <p style={styles.hint}>
        בחרו קטגוריה לכל משרה ולחצו <strong>שמור קטגוריה</strong> לעדכון במסד הנתונים.
      </p>

      <div style={styles.list}>
        {jobs.map(job => (
          <div key={job.id} style={styles.card}>
            {/* ── job info ── */}
            <div style={styles.jobInfo}>
              <span style={styles.jobTitle}>{job.title}</span>
              <span style={styles.jobCompany}>{job.company_name}</span>
              {job.category && (
                <span style={styles.categoryBadge}>
                  {job.category}
                </span>
              )}
            </div>

            {/* ── category editor ── */}
            <CategoryEditor
              jobId={job.id}
              currentCategory={job.category || ''}
              onUpdated={handleCategoryUpdate}
            />
          </div>
        ))}
      </div>
    </div>
  )
}

const styles = {
  wrapper: {
    border:          '2px solid #a7f3d0',
    borderRadius:    '12px',
    padding:         '1.5rem',
    backgroundColor: '#f0fdf4',
  },
  hint: {
    fontSize:     '0.9rem',
    color:        '#065f46',
    marginBottom: '1rem',
    marginTop:    0,
  },
  list: {
    display:       'flex',
    flexDirection: 'column',
    gap:           '1rem',
  },
  card: {
    backgroundColor: '#fff',
    border:          '1px solid #bbf7d0',
    borderRadius:    '10px',
    padding:         '1rem 1.2rem',
    display:         'flex',
    flexDirection:   'column',
    gap:             '0.6rem',
  },
  jobInfo: {
    display:    'flex',
    alignItems: 'center',
    gap:        '0.75rem',
    flexWrap:   'wrap',
  },
  jobTitle: {
    fontWeight: 'bold',
    fontSize:   '0.95rem',
    color:      '#15803d',
  },
  jobCompany: {
    fontSize: '0.85rem',
    color:    '#374151',
  },
  categoryBadge: {
    fontSize:        '0.75rem',
    backgroundColor: '#d1fae5',
    color:           '#065f46',
    borderRadius:    '6px',
    padding:         '0.15rem 0.5rem',
    fontWeight:      '600',
  },
  loadingMsg: { color: '#888', margin: 0 },
  errorMsg:   { color: '#dc2626', margin: 0 },
}
