import React from 'react'
import { Link } from 'react-router-dom'
import './JobCard.css'

const DOMAIN_CLASS = {
  Fullstack: 'domain--fullstack',
  Backend:   'domain--backend',
  Frontend:  'domain--frontend',
  QA:        'domain--qa',
  Data:      'domain--data',
}

export default function JobCard({ job }) {
  const domainClass = DOMAIN_CLASS[job.domain] || 'domain--default'

  return (
    <Link
      className="job-card-link"
      to={`/jobs/${job.id}`}
      aria-label={`לפרטי המשרה: ${job.title} ב-${job.company}`}
    >
      <article className="job-card">

        <div className="job-card__top">
          <h3 className="job-card__title">{job.title}</h3>
          <span className={`job-card__domain-badge ${domainClass}`}>{job.domain}</span>
        </div>

        <p className="job-card__meta">
          <span className="job-card__company">🏢 {job.company}</span>
          <span className="job-card__sep">·</span>
          <span className="job-card__location">📍 {job.location}</span>
        </p>

        <p className="job-card__description">{job.description}</p>

        <div className="job-card__tags">
          {job.scope && <span className="job-card__tag">{job.scope}</span>}
          {job.experience_level && <span className="job-card__tag">{job.experience_level}</span>}
        </div>

        <p className="job-card__posted">פורסם: {formatDate(job.posted_at)}</p>

      </article>
    </Link>
  )
}

function formatDate(isoString) {
  if (!isoString) return ''
  const [y, m, d] = isoString.split('-')
  return `${d}/${m}/${y}`
}
