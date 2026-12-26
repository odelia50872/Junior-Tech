/**
 * useJobFilters.js  —  Filtering, search, and pagination logic for US 2.1.1
 *
 * Encapsulates all client-side filtering so the data source can be swapped:
 *
 *   NOW  → pass `mockJobs` as `allJobs`
 *   LATER → fetch from GET /api/jobs?search=&domain=&location=&scope=
 *            &experience_level=&page= and pass the response array instead.
 *
 * Returns the filtered slice for the current page plus pagination metadata.
 */

import { useMemo, useState } from 'react'

export const JOBS_PER_PAGE = 6

/** Default filter state — exported so JobFilters can initialise from it. */
export const EMPTY_FILTERS = {
  search: '',
  domain: '',
  location: '',
  scope: '',
  experience_level: '',
}

/**
 * @param {object[]} allJobs  - Full job array (mock or API-fetched)
 * @returns {{
 *   filters: object,
 *   setFilters: function,
 *   resetFilters: function,
 *   page: number,
 *   setPage: function,
 *   paginatedJobs: object[],
 *   totalMatches: number,
 *   totalPages: number,
 * }}
 */
export default function useJobFilters(allJobs) {
  const [filters, setFilters] = useState(EMPTY_FILTERS)
  const [page, setPage]       = useState(1)

  /** Wrap setFilters to also reset pagination when filters change. */
  function updateFilters(newFilters) {
    setFilters(newFilters)
    setPage(1)
  }

  function resetFilters() {
    setFilters(EMPTY_FILTERS)
    setPage(1)
  }

  const filteredJobs = useMemo(() => {
    const q = filters.search.trim().toLowerCase()

    return allJobs.filter(job => {
      if (q) {
        const haystack = `${job.title} ${job.company} ${job.description}`.toLowerCase()
        if (!haystack.includes(q)) return false
      }
      if (filters.domain           && job.domain           !== filters.domain)           return false
      if (filters.location         && job.location         !== filters.location)         return false
      if (filters.scope            && job.scope            !== filters.scope)            return false
      if (filters.experience_level && job.experience_level !== filters.experience_level) return false
      return true
    })
  }, [allJobs, filters])

  const totalMatches = filteredJobs.length
  const totalPages   = Math.max(1, Math.ceil(totalMatches / JOBS_PER_PAGE))

  // Clamp page to valid range (e.g. filters narrowed total pages)
  const safePage = Math.min(page, totalPages)

  const paginatedJobs = useMemo(() => {
    const start = (safePage - 1) * JOBS_PER_PAGE
    return filteredJobs.slice(start, start + JOBS_PER_PAGE)
  }, [filteredJobs, safePage])

  return {
    filters,
    setFilters: updateFilters,
    resetFilters,
    page: safePage,
    setPage,
    paginatedJobs,
    totalMatches,
    totalPages,
  }
}
