/**
 * Pagination.jsx  —  Page buttons for server-side paging.
 *
 * Shared by the jobs board and the applications tracker. Shows the first,
 * last and nearby pages only, since there can be hundreds of pages.
 */

import React from 'react'
import './Pagination.css'

/** Page numbers to show; null marks a gap, e.g. [1, null, 6, 7, 8, null, 250]. */
function visiblePages(page, totalPages) {
  const wanted = [1, page - 1, page, page + 1, totalPages]
  const pages = [...new Set(wanted)]
    .filter(p => p >= 1 && p <= totalPages)
    .sort((a, b) => a - b)
  return pages.flatMap((p, i) => (i > 0 && p - pages[i - 1] > 1 ? [null, p] : [p]))
}

export default function Pagination({ page, totalPages, onPageChange }) {
  if (totalPages <= 1) return null

  return (
    <nav className="pagination" aria-label="ניווט עמודים">
      <button
        type="button"
        className="pagination__btn"
        onClick={() => onPageChange(page - 1)}
        disabled={page <= 1}
        aria-label="עמוד קודם"
      >
        ‹
      </button>

      {visiblePages(page, totalPages).map((p, i) =>
        p === null ? (
          <span key={`gap-${i}`} className="pagination__gap">…</span>
        ) : (
          <button
            key={p}
            type="button"
            className={`pagination__btn ${p === page ? 'pagination__btn--active' : ''}`}
            onClick={() => onPageChange(p)}
            aria-current={p === page ? 'page' : undefined}
          >
            {p}
          </button>
        )
      )}

      <button
        type="button"
        className="pagination__btn"
        onClick={() => onPageChange(page + 1)}
        disabled={page >= totalPages}
        aria-label="עמוד הבא"
      >
        ›
      </button>
    </nav>
  )
}
