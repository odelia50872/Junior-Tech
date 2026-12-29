/**
 * useJobFilters.js  —  Search, filters and paging for the jobs board (US 2.1.1)
 *
 * All of the work happens in the database: every change asks
 * GET /api/jobs for a single page (20 jobs at most).
 */

import { useCallback, useEffect, useState } from 'react'
import { getJobs } from '../services/jobsApi'

/** Wait for a pause in typing before searching. */
const SEARCH_DELAY_MS = 300

/** Default filter state — exported so JobFilters can initialise from it. */
export const EMPTY_FILTERS = {
  search: '',
  domain: '',
  location: '',
  scope: '',
}

const EMPTY_RESULT = { jobs: [], total: 0, totalPages: 0 }

export default function useJobFilters() {
  // One state object, so changing a filter and going back to page 1 is one request.
  const [query, setQuery]     = useState({ filters: EMPTY_FILTERS, page: 1, delay: 0 })
  const [result, setResult]   = useState(EMPTY_RESULT)
  const [loading, setLoading] = useState(true)
  const [error, setError]     = useState('')

  useEffect(() => {
    const controller = new AbortController()
    setLoading(true)
    const timer = setTimeout(async () => {
      try {
        const data = await getJobs({
          ...query.filters, page: query.page, signal: controller.signal,
        })
        if (controller.signal.aborted) return
        setResult(data)
        setError('')
      } catch (err) {
        if (controller.signal.aborted) return
        setError(err.message || 'טעינת המשרות נכשלה')
      }
      setLoading(false)
    }, query.delay)

    // A newer query replaces this one, so an old answer never overwrites it.
    return () => {
      clearTimeout(timer)
      controller.abort()
    }
  }, [query])

  const setFilters = useCallback(filters => {
    setQuery(q => ({
      filters,
      page: 1,
      delay: filters.search !== q.filters.search ? SEARCH_DELAY_MS : 0,
    }))
  }, [])

  const resetFilters = useCallback(() => {
    setQuery({ filters: EMPTY_FILTERS, page: 1, delay: 0 })
  }, [])

  const setPage = useCallback(page => {
    setQuery(q => ({ ...q, page, delay: 0 }))
  }, [])

  return {
    filters: query.filters,
    setFilters,
    resetFilters,
    page: query.page,
    setPage,
    ...result,
    loading,
    error,
  }
}
