/**
 * AddApplicationModal.jsx  —  US 3.1.1 (Task #68)
 *
 * Modal form for adding a new job application to the personal tracker.
 *
 * Two entry modes:
 *   1. Manual    → <AddApplicationModal onClose={...} onAdded={...} />
 *   2. From job  → <AddApplicationModal onClose={...} onAdded={...}
 *                       job={{ id, title, company_name }} />
 *                  (title/company arrive pre-filled and read-only)
 *
 * API used: services/applicationsApi.js → addApplication()
 */

import React, { useEffect, useState } from 'react'
import { addApplication, STATUS_OPTIONS } from '../services/applicationsApi'
import './AddApplicationModal.css'

export default function AddApplicationModal({ job = null, onClose, onAdded }) {
  // Pre-fill from the job card when provided
  const [jobTitle,    setJobTitle]    = useState(job?.title    || '')
  const [companyName, setCompanyName] = useState(job?.company_name || '')
  const [appliedAt,   setAppliedAt]   = useState(new Date().toISOString().slice(0, 10))
  const [status,      setStatus]      = useState('applied')
  const [notes,       setNotes]       = useState('')
  const [loading,     setLoading]     = useState(false)
  const [error,       setError]       = useState('')

  // Close on Escape key
  useEffect(() => {
    function handleKey(e) {
      if (e.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', handleKey)
    return () => window.removeEventListener('keydown', handleKey)
  }, [onClose])

  async function handleSubmit(e) {
    e.preventDefault()
    setLoading(true)
    setError('')

    try {
      await addApplication({
        job_title:    jobTitle,
        company_name: companyName,
        applied_at:   appliedAt,
        status,
        notes,
        job_id:       job?.id ?? null,
      })
      onAdded()
    } catch (err) {
      setError(err.message || 'שמירת המועמדות נכשלה')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="add-app-overlay" onClick={onClose}>
      <div
        className="add-app-modal"
        role="dialog"
        aria-modal="true"
        aria-label="הוספת מועמדות חדשה"
        onClick={e => e.stopPropagation()}
      >
        <header className="add-app-header">
          <h3 className="add-app-title">הוספת מועמדות חדשה</h3>
          <button
            type="button"
            className="add-app-close"
            onClick={onClose}
            aria-label="סגירה"
          >
            ✕
          </button>
        </header>

        <form onSubmit={handleSubmit} className="add-app-form">

          <div className="form-field">
            <label className="form-label">תפקיד</label>
            <input
              type="text"
              value={jobTitle}
              onChange={e => setJobTitle(e.target.value)}
              required
              placeholder="לדוגמה: Frontend Developer"
              className="form-input"
              readOnly={!!job}
            />
          </div>

          <div className="form-field">
            <label className="form-label">חברה</label>
            <input
              type="text"
              value={companyName}
              onChange={e => setCompanyName(e.target.value)}
              required
              placeholder="שם החברה"
              className="form-input"
              readOnly={!!job}
            />
          </div>

          <div className="add-app-row">
            <div className="form-field">
              <label className="form-label">תאריך הגשה</label>
              <input
                type="date"
                value={appliedAt}
                onChange={e => setAppliedAt(e.target.value)}
                required
                className="form-input"
              />
            </div>

            <div className="form-field">
              <label className="form-label">סטטוס</label>
              <select
                value={status}
                onChange={e => setStatus(e.target.value)}
                className="form-input"
              >
                {STATUS_OPTIONS.map(s => (
                  <option key={s.value} value={s.value}>{s.label}</option>
                ))}
              </select>
            </div>
          </div>

          <div className="form-field">
            <label className="form-label">הערות (לא חובה)</label>
            <textarea
              value={notes}
              onChange={e => setNotes(e.target.value)}
              placeholder="לדוגמה: נשלח קו״ח דרך האתר, מחכים לתשובה"
              className="form-input add-app-notes"
              rows={3}
            />
          </div>

          {error && <p className="form-error" role="alert">{error}</p>}

          <div className="add-app-actions">
            <button type="button" onClick={onClose} className="add-app-cancel-btn" disabled={loading}>
              ביטול
            </button>
            <button type="submit" className="submit-btn" disabled={loading}>
              {loading ? 'שומר...' : 'שמור מועמדות'}
            </button>
          </div>

        </form>
      </div>
    </div>
  )
}
