/**
 * JobsPreview.jsx
 *
 * Owner: Developer #4 (you - E2E task)
 * API:   GET /api/jobs/preview
 *
 * Displays a preview of 3 available jobs fetched from Supabase via
 * the backend. Renders a card per job with title, company, and location.
 *
 * Response shape expected from /api/jobs/preview:
 *   { jobs: [{ id, title, company_name, location }, ...] }   (up to 3 items)
 */

import React, { useEffect, useState } from 'react'
import './JobsPreview.css'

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
    return <p className="jobs-preview-error">לא ניתן לטעון משרות כרגע</p>
  }

  if (jobs.length === 0) {
    return <p className="jobs-preview-loading">טוען משרות...</p>
  }

  return (
    <div className="jobs-preview-container">
      {jobs.map(job => (
        <div key={job.id} className="jobs-preview-card">
          <span className="jobs-preview-title">{job.title}</span>
          <span className="jobs-preview-company">{job.company_name}</span>
          <span className="jobs-preview-location">{job.location}</span>
        </div>
      ))}
    </div>
  )
}