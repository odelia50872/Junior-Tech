/**
 * JobsBoardPage.jsx  —  Jobs Board (US 2.1.1)
 *
 * Integrates: JobFilters, JobCard, pagination, result count, empty state.
 *
 * Data: one page at a time from GET /api/jobs, see hooks/useJobFilters.js.
 */

import React from 'react'
import { useNavigate } from 'react-router-dom'
import useJobFilters    from '../hooks/useJobFilters'
import JobFilters       from '../components/JobFilters'
import JobCard          from '../components/JobCard'
import Pagination       from '../components/Pagination'
import './JobsBoardPage.css'

export default function JobsBoardPage() {
  const {
    filters,
    setFilters,
    resetFilters,
    page,
    setPage,
    jobs,
    total,
    totalPages,
    loading,
    error,
  } = useJobFilters()

  const navigate = useNavigate()

  return (
    <div className="jobs-board">

      {/* ── Page header ────────────────────────────────────── */}
      <header className="jobs-board__header">
        <div className="jobs-board__header-top">
          <h1 className="jobs-board__title">💼 לוח משרות</h1>
          <button
            className="jobs-board__back-btn"
            onClick={() => navigate('/dashboard')}
            type="button"
          >
            ← חזרה לדשבורד
          </button>
        </div>
        <p className="jobs-board__subtitle">
          חפש/י וסנן/י משרות ג'וניורים מותאמות אישית
        </p>
      </header>

      <hr className="jobs-board__divider" />

      {/* ── Filters ────────────────────────────────────────── */}
      <JobFilters
        filters={filters}
        onChange={setFilters}
        onReset={resetFilters}
      />

      {loading && <p className="jobs-board__count">טוען משרות...</p>}
      {!loading && error && (
        <p className="jobs-board__count" role="alert">{error}</p>
      )}

      {!loading && !error && (<>
      {/* ── Result count ───────────────────────────────────── */}
      <p className="jobs-board__count">
        {total === 0
          ? 'לא נמצאו משרות'
          : `נמצאו ${total} משרות`}
        {total > 0 && (
          <span className="jobs-board__page-info">
            {' '}— עמוד {page} מתוך {totalPages}
          </span>
        )}
      </p>

      {/* ── Job grid / empty state ──────────────────────────── */}
      {jobs.length === 0 ? (
        <EmptyState onReset={resetFilters} />
      ) : (
        <div className="jobs-board__grid">
          {jobs.map(job => (
            <JobCard key={job.id} job={job} />
          ))}
        </div>
      )}

      {/* ── Pagination ─────────────────────────────────────── */}
      <Pagination page={page} totalPages={totalPages} onPageChange={setPage} />
      </>)}

    </div>
  )
}

/** Empty state shown when filters yield no results. */
function EmptyState({ onReset }) {
  return (
    <div className="jobs-board__empty">
      <span className="jobs-board__empty-icon">🔍</span>
      <p className="jobs-board__empty-text">לא נמצאו משרות התואמות את הסינון</p>
      <button
        className="jobs-board__empty-reset"
        onClick={onReset}
        type="button"
      >
        איפוס מסננים
      </button>
    </div>
  )
}
