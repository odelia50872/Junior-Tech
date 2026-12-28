/**
 * JobsBoardPage.jsx  —  Jobs Board (US 2.1.1)
 *
 * Integrates: JobFilters, JobCard, pagination, result count, empty state.
 *
 * DATA SWAP GUIDE — when GET /api/jobs is ready:
 *   1. Remove the `mockJobs` import and the `const [allJobs]` line.
 *   2. Add a useEffect that calls GET /api/jobs (optionally with query params)
 *      and sets `allJobs` state from the response.
 *   3. No other changes needed — useJobFilters receives allJobs as an arg.
 */

import React, { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { getJobs }      from '../services/jobsApi'
import useJobFilters, { JOBS_PER_PAGE } from '../hooks/useJobFilters'
import JobFilters       from '../components/JobFilters'
import JobCard          from '../components/JobCard'
import './JobsBoardPage.css'

export default function JobsBoardPage() {
  // ── Data source: real jobs from GET /api/jobs ─────────────
  const [allJobs,   setAllJobs]   = useState([])
  const [loading,   setLoading]   = useState(true)
  const [loadError, setLoadError] = useState('')

  useEffect(() => {
    let cancelled = false
    getJobs()
      .then(jobs => { if (!cancelled) setAllJobs(jobs) })
      .catch(err => { if (!cancelled) setLoadError(err.message || 'טעינת המשרות נכשלה') })
      .finally(() => { if (!cancelled) setLoading(false) })
    return () => { cancelled = true }
  }, [])

  // ── Filtering + pagination state ──────────────────────────
  const {
    filters,
    setFilters,
    resetFilters,
    page,
    setPage,
    paginatedJobs,
    totalMatches,
    totalPages,
  } = useJobFilters(allJobs)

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
      {!loading && loadError && (
        <p className="jobs-board__count" role="alert">{loadError}</p>
      )}

      {!loading && !loadError && (<>
      {/* ── Result count ───────────────────────────────────── */}
      <p className="jobs-board__count">
        {totalMatches === 0
          ? 'לא נמצאו משרות'
          : `נמצאו ${totalMatches} משרות`}
        {totalMatches > 0 && (
          <span className="jobs-board__page-info">
            {' '}— עמוד {page} מתוך {totalPages}
          </span>
        )}
      </p>

      {/* ── Job grid / empty state ──────────────────────────── */}
      {paginatedJobs.length === 0 ? (
        <EmptyState onReset={resetFilters} />
      ) : (
        <div className="jobs-board__grid">
          {paginatedJobs.map(job => (
            <JobCard key={job.id} job={job} />
          ))}
        </div>
      )}

      {/* ── Pagination ─────────────────────────────────────── */}
      {totalPages > 1 && (
        <Pagination page={page} totalPages={totalPages} onPageChange={setPage} />
      )}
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

/** Numeric page buttons. */
function Pagination({ page, totalPages, onPageChange }) {
  const pages = Array.from({ length: totalPages }, (_, i) => i + 1)

  return (
    <nav className="jobs-board__pagination" aria-label="ניווט עמודים">
      <button
        className="pagination__btn"
        onClick={() => onPageChange(page - 1)}
        disabled={page === 1}
        aria-label="עמוד קודם"
      >
        ›
      </button>

      {pages.map(p => (
        <button
          key={p}
          className={`pagination__btn ${p === page ? 'pagination__btn--active' : ''}`}
          onClick={() => onPageChange(p)}
          aria-current={p === page ? 'page' : undefined}
        >
          {p}
        </button>
      ))}

      <button
        className="pagination__btn"
        onClick={() => onPageChange(page + 1)}
        disabled={page === totalPages}
        aria-label="עמוד הבא"
      >
        ‹
      </button>
    </nav>
  )
}
