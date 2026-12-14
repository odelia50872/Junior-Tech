/**
 * CategoryEditor.jsx
 *
 * Owner : Developer #5 — Categories feature
 * APIs  :
 *   GET   /api/jobs/categories          → fetch allowed category values
 *   PATCH /api/jobs/{job_id}/category   → update a job's category
 *
 * Props:
 *   jobId        {string}          — UUID of the job to update
 *   currentCategory {string|null}  — the category already stored (may be empty)
 *   onUpdated    {function}        — called with the updated job object after
 *                                    a successful save, so the parent can
 *                                    refresh its own state
 */

import React, { useEffect, useState } from 'react'

const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000'

export default function CategoryEditor({ jobId, currentCategory, onUpdated }) {
  // ── local state ────────────────────────────────────────────────────────────
  const [categories, setCategories]   = useState([])   // allowed values from server
  const [selected,   setSelected]     = useState(currentCategory || '')
  const [status,     setStatus]       = useState(null) // null | 'loading' | 'success' | 'error'
  const [message,    setMessage]      = useState('')
  const [loadError,  setLoadError]    = useState(false)

  // ── fetch allowed categories on mount ─────────────────────────────────────
  useEffect(() => {
    fetch(`${API_URL}/api/jobs/categories`)
      .then(res => {
        if (!res.ok) throw new Error('categories fetch failed')
        return res.json()
      })
      .then(data => setCategories(data.categories || []))
      .catch(() => setLoadError(true))
  }, [])

  // keep selector in sync if parent passes a new currentCategory
  useEffect(() => {
    setSelected(currentCategory || '')
  }, [currentCategory])

  // ── submit ─────────────────────────────────────────────────────────────────
  async function handleSubmit(e) {
    e.preventDefault()
    if (!selected) return

    setStatus('loading')
    setMessage('')

    try {
      const res = await fetch(`${API_URL}/api/jobs/${jobId}/category`, {
        method:  'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body:    JSON.stringify({ category: selected }),
      })

      const data = await res.json()

      if (!res.ok) {
        throw new Error(data.detail || `HTTP ${res.status}`)
      }

      setStatus('success')
      setMessage('הקטגוריה עודכנה בהצלחה ✓')
      if (typeof onUpdated === 'function') onUpdated(data.job)
    } catch (err) {
      setStatus('error')
      setMessage(err.message || 'שגיאה בעדכון הקטגוריה')
    }
  }

  // ── render ─────────────────────────────────────────────────────────────────
  if (loadError) {
    return (
      <p style={styles.error}>
        לא ניתן לטעון את רשימת הקטגוריות מהשרת
      </p>
    )
  }

  return (
    <div style={styles.container}>
      <form onSubmit={handleSubmit} style={styles.form}>
        <label htmlFor={`cat-select-${jobId}`} style={styles.label}>
          קטגוריה:
        </label>

        <select
          id={`cat-select-${jobId}`}
          value={selected}
          onChange={e => {
            setSelected(e.target.value)
            setStatus(null)
            setMessage('')
          }}
          required
          style={styles.select}
          disabled={status === 'loading' || categories.length === 0}
        >
          <option value="">— בחר קטגוריה —</option>
          {categories.map(cat => (
            <option key={cat} value={cat}>
              {CATEGORY_LABELS[cat] || cat}
            </option>
          ))}
        </select>

        <button
          type="submit"
          disabled={!selected || status === 'loading'}
          style={{
            ...styles.button,
            ...(status === 'loading' ? styles.buttonDisabled : {}),
          }}
        >
          {status === 'loading' ? 'שומר...' : 'שמור קטגוריה'}
        </button>
      </form>

      {/* status feedback */}
      {message && (
        <p style={status === 'success' ? styles.success : styles.error}>
          {message}
        </p>
      )}
    </div>
  )
}

/** Hebrew display labels for each category value */
const CATEGORY_LABELS = {
  frontend:  'פרונטאנד',
  backend:   'בקאנד',
  fullstack: 'פול-סטאק',
  mobile:    'מובייל',
  devops:    'DevOps',
  data:      'דאטה / ML',
  design:    'עיצוב UX/UI',
  qa:        'QA / בדיקות',
  other:     'אחר',
}

const styles = {
  container: {
    marginTop: '0.5rem',
  },
  form: {
    display:        'flex',
    flexDirection:  'row',
    alignItems:     'center',
    gap:            '0.6rem',
    flexWrap:       'wrap',
  },
  label: {
    fontSize:    '0.85rem',
    color:       '#374151',
    whiteSpace:  'nowrap',
  },
  select: {
    padding:      '0.4rem 0.6rem',
    borderRadius: '8px',
    border:       '1px solid #d1d5db',
    fontSize:     '0.9rem',
    color:        '#111827',
    background:   '#fff',
    cursor:       'pointer',
    minWidth:     '150px',
  },
  button: {
    padding:      '0.4rem 1rem',
    borderRadius: '8px',
    border:       'none',
    background:   '#2563eb',
    color:        '#fff',
    fontSize:     '0.85rem',
    cursor:       'pointer',
    whiteSpace:   'nowrap',
  },
  buttonDisabled: {
    background: '#93c5fd',
    cursor:     'not-allowed',
  },
  success: {
    marginTop:  '0.4rem',
    fontSize:   '0.85rem',
    color:      '#16a34a',
    fontWeight: 'bold',
  },
  error: {
    marginTop:  '0.4rem',
    fontSize:   '0.85rem',
    color:      '#dc2626',
    fontWeight: 'bold',
  },
}
