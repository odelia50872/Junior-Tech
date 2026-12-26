const fs = require('fs');
const path = require('path');

const filePath = path.join(__dirname, 'my-app/frontend/src/components/JobsPreview.jsx');

const content = `/**
 * JobsPreview.jsx
 *
 * Owner: Developer #4
 * API:   GET /api/jobs/preview
 *
 * Displays 3 recent active jobs from Supabase.
 * Response shape: { jobs: [{ id, title, company_name, location }] }
 */

import React, { useEffect, useState } from 'react'
import './JobsPreview.css'

const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8001'

export default function JobsPreview() {
  const [jobs,  setJobs]  = useState([])
  const [error, setError] = useState(false)

  useEffect(() => {
    fetch(\`\${API_URL}/api/jobs/preview\`)
      .then(res => {
        if (!res.ok) throw new Error('jobs preview fetch failed')
        return res.json()
      })
      .then(data => setJobs(data.jobs))
      .catch(() => setError(true))
  }, [])

  if (error) {
    return <p className="jobs-preview-error">\u05DC\u05D0 \u05E0\u05D9\u05EA\u05DF \u05DC\u05D8\u05E2\u05D5\u05DF \u05DE\u05E9\u05E8\u05D5\u05EA \u05DB\u05E8\u05D2\u05E2</p>
  }

  if (jobs.length === 0) {
    return <p className="jobs-preview-loading">\u05D8\u05D5\u05E2\u05DF \u05DE\u05E9\u05E8\u05D5\u05EA...</p>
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
`;

fs.writeFileSync(filePath, content, 'utf8');
console.log('done');
