/**
 * JobFilters.jsx  —  Search input + filter dropdowns for US 2.1.1
 *
 * Receives current filter state and updater from the parent (JobsBoardPage).
 * Stateless: all state lives in useJobFilters so the parent controls it.
 */

import React from 'react'
import './JobFilters.css'

const DOMAINS = ['Fullstack', 'Backend', 'Frontend', 'QA', 'Data']

const LOCATIONS = [
  'ירושלים',
  'תל אביב',
  'מרכז',
  'צפון',
  'חיפה',
  'היברידי/מרחוק',
]

const SCOPES = ['משרה מלאה', 'משרת סטודנט', 'חלקית']

const EXPERIENCE_LEVELS = ['ללא ניסיון', '0–1 שנים', '1–2 שנים']

/**
 * @param {{
 *   filters: object,
 *   onChange: (filters: object) => void,
 *   onReset: () => void,
 * }} props
 */
export default function JobFilters({ filters, onChange, onReset }) {
  function handleField(field, value) {
    onChange({ ...filters, [field]: value })
  }

  const isActive =
    filters.search ||
    filters.domain ||
    filters.location ||
    filters.scope ||
    filters.experience_level

  return (
    <div className="job-filters">
      {/* ── Free-text search ─────────────────────────────────── */}
      <div className="job-filters__search-row">
        <input
          type="text"
          className="job-filters__search"
          placeholder="🔍 חיפוש לפי תפקיד, חברה או מילת מפתח..."
          value={filters.search}
          onChange={e => handleField('search', e.target.value)}
          aria-label="חיפוש משרות"
        />
        {isActive && (
          <button
            className="job-filters__reset"
            onClick={onReset}
            type="button"
          >
            ✕ איפוס מסננים
          </button>
        )}
      </div>

      {/* ── Dropdowns row ────────────────────────────────────── */}
      <div className="job-filters__dropdowns">
        <Select
          label="תחום"
          value={filters.domain}
          onChange={v => handleField('domain', v)}
          options={DOMAINS}
          placeholder="כל התחומים"
        />
        <Select
          label="מיקום"
          value={filters.location}
          onChange={v => handleField('location', v)}
          options={LOCATIONS}
          placeholder="כל המיקומים"
        />
        <Select
          label="היקף משרה"
          value={filters.scope}
          onChange={v => handleField('scope', v)}
          options={SCOPES}
          placeholder="כל ההיקפים"
        />
        <Select
          label="ניסיון"
          value={filters.experience_level}
          onChange={v => handleField('experience_level', v)}
          options={EXPERIENCE_LEVELS}
          placeholder="כל הרמות"
        />
      </div>
    </div>
  )
}

/** Reusable labelled select, internal to this module. */
function Select({ label, value, onChange, options, placeholder }) {
  return (
    <label className="job-filters__select-wrap">
      <span className="job-filters__select-label">{label}</span>
      <select
        className="job-filters__select"
        value={value}
        onChange={e => onChange(e.target.value)}
        aria-label={label}
      >
        <option value="">{placeholder}</option>
        {options.map(opt => (
          <option key={opt} value={opt}>{opt}</option>
        ))}
      </select>
    </label>
  )
}
