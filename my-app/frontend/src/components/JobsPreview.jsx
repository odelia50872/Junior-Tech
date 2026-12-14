/**
 * JobsPreview.jsx
 *
 * Owner: Developer #4 (you — E2E task)
 * API:   GET /api/jobs/preview
 *
 * Displays a preview of 3 available jobs fetched from Supabase via
 * the backend. Renders a card per job with title, company, and location.
 *
 * Response shape expected from /api/jobs/preview:
 *   [{ id, title, company_name, location }, ...]   (up to 3 items)
 */

import React, { useEffect, useState } from 'react'

const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8001'

export default function JobsPreview() {
  const [jobs,  setJobs]  = useState([])
  const [error, setError] = useState(false)

  useEffect(() => {
    fetch(`${API_URL}/api/jobs/preview`)
      .then(res => {
        if (!res.ok) throw new Error('jobs preview fetch failed')
        return res.json()
      })
      .then(data => setJobs(data.jobs))
      .catch(() => setError(true))
  }, [])

  if (error) {
    return <p style={styles.error}>לא ניתן לטעון משרות כרגע</p>
  }

  if (jobs.length === 0) {
    return <p style={styles.loading}>טוען משרות...</p>
  }

  return (
    <div style={styles.container}>
      {jobs.map(job => (
        <div key={job.id} style={styles.card}>
          <span style={styles.title}>{job.title}</span>
          <span style={styles.company}>{job.company_name}</span>
          <span style={styles.location}>{job.location}</span>
        </div>
      ))}
    </div>
  )
}

const styles = {
  container: {
    display: 'flex',
    flexDirection: 'column',
    gap: '0.75rem',
  },
  card: {
    display: 'flex',
    flexDirection: 'column',
    backgroundColor: '#f0fdf4',
    border: '1px solid #bbf7d0',
    borderRadius: '10px',
    padding: '1rem 1.4rem',
    textAlign: 'right',
  },
  title: {
    fontWeight: 'bold',
    fontSize: '1rem',
    color: '#15803d',
  },
  company: {
    fontSize: '0.9rem',
    color: '#374151',
    marginTop: '0.2rem',
  },
  location: {
    fontSize: '0.8rem',
    color: '#6b7280',
    marginTop: '0.1rem',
  },
  loading: { color: '#888' },
  error:   { color: '#dc2626' },
}
