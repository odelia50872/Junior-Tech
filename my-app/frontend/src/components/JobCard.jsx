/**
 * JobCard.jsx  —  Single job listing card for US 2.1.1
 *
 * Displays all visible fields of a job object.
 * Pure presentational component — receives a job object, renders nothing else.
 */

import React from 'react'
import { Link } from 'react-router-dom'
import './JobCard.css'

/** Maps domain names to a consistent accent colour class. */
const DOMAIN_CLASS = {
  Fullstack: 'domain--fullstack',
  Backend:   'domain--backend',
  Frontend:  'domain--frontend',
  QA:        'domain--qa',
  Data:      'domain--data',
}

/**
 * @param {{ job: {
 *   id: number, title: string, company: string, location: string,
 *   domain: string, scope: string, experience_level: string,
 *   description: string, posted_at: string
 * }}} props
 */
export default function JobCard({ job }) {
  const domainClass = DOMAIN_CLASS[job.domain] || 'domain--default'

  return (
    /* The whole card is one link to S6 (job details + apply). */
    <Link
      className="job-card-link"
      to={`/jobs/${job.id}`}
      aria-label={`לפרטי המשרה: ${job.title} ב-${job.company}`}
    >
    <article className="job-card">

      {/* ── Top row: title + domain badge ────────────────────── */}
      <div className="job-card__top">
        <h3 className="job-card__title">{job.title}</h3>
        <span className={`job-card__domain-badge ${domainClass}`}>{job.domain}</span>
      </div>

      {/* ── Company + location ───────────────────────────────── */}
      <p className="job-card__meta">
        <span className="job-card__company">🏢 {job.company}</span>
        <span className="job-card__sep">·</span>
        <span className="job-card__location">📍 {job.location}</span>
      </p>

      {/* ── Description ─────────────────────────────────────── */}
      <p className="job-card__description">{job.description}</p>

      {/* ── Tags: scope + experience ─────────────────────────── */}
      <div className="job-card__tags">
        {job.scope && <span className="job-card__tag">{job.scope}</span>}
        {job.experience_level && <span className="job-card__tag">{job.experience_level}</span>}
      </div>

      {/* ── Posted date ─────────────────────────────────────── */}
      <p className="job-card__posted">פורסם: {formatDate(job.posted_at)}</p>

    </article>
    </Link>
  )
}

/** Format ISO date string to Hebrew-friendly DD/MM/YYYY. */
function formatDate(isoString) {
  if (!isoString) return ''
  const [y, m, d] = isoString.split('-')
  return `${d}/${m}/${y}`
}
