/**
 * ApplicationsTracker.jsx  —  US 3.1.2 (Task #69)
 *
 * Personal applications tracking table for the logged-in junior user.
 *
 *   - Lists the user's applications, 20 per page (GET /api/applications)
 *   - Filter by status via filter chips; the server filters and counts
 *   - Inline editing of status (select) and notes (textarea) per row
 *     (PATCH /api/applications/{id})
 *   - "Add application" button opens AddApplicationModal (US 3.1.1)
 *
 * API used: services/applicationsApi.js
 */

import React, { useCallback, useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import AddApplicationModal from '../components/AddApplicationModal'
import Pagination from '../components/Pagination'
import InterviewFeedbackCard from '../components/InterviewFeedbackCard'
import {
  getApplications,
  getApplicationsSummary,
  patchApplication,
  STATUS_OPTIONS,
  getStatusMeta,
} from '../services/applicationsApi'
import './ApplicationsTracker.css'

export default function ApplicationsTracker() {
  const navigate = useNavigate()
  const [applications, setApplications] = useState([])
  const [totalPages, setTotalPages] = useState(0)
  const [summary,   setSummary]   = useState({ total: 0, by_status: {} })
  const [loading,   setLoading]   = useState(true)
  const [error,     setError]     = useState(false)
  // One state object, so a new filter and page 1 are loaded in one request.
  const [query,     setQuery]     = useState({ filter: 'all', page: 1 })
  const [showModal, setShowModal] = useState(false)
  const [savingId,  setSavingId]  = useState(null)
  // Feedback modal: holds the parsed feedback object (or null when closed)
  const [feedbackModal, setFeedbackModal] = useState(null)

  function handleLogout() {
    localStorage.removeItem('jt_token')
    localStorage.removeItem('jt_user')
    window.location.href = '/'
  }

  const loadSummary = useCallback(async () => {
    try {
      setSummary(await getApplicationsSummary())
    } catch {
      // the table still works without the counts
    }
  }, [])

  const latestLoad = useRef(0)
  const loadApplications = useCallback(async () => {
    const thisLoad = ++latestLoad.current
    const isLatest = () => thisLoad === latestLoad.current
    setLoading(true)
    setError(false)
    try {
      const data = await getApplications({
        status: query.filter === 'all' ? undefined : query.filter,
        page: query.page,
      })
      if (!isLatest()) return
      setApplications(data.applications)
      setTotalPages(data.totalPages)
    } catch {
      if (isLatest()) setError(true)
    } finally {
      if (isLatest()) setLoading(false)
    }
  }, [query])

  useEffect(() => {
    loadApplications()
  }, [loadApplications])

  useEffect(() => {
    loadSummary()
  }, [loadSummary])

  async function handleStatusChange(app, newStatus) {
    setSavingId(app.id)
    try {
      const updatedList = applications.map(a =>
        a.id === app.id ? { ...a, status: newStatus } : a
      )
      setApplications(updatedList) // optimistic update
      await patchApplication(app.id, { status: newStatus })
      loadSummary()
      if (query.filter !== 'all') loadApplications() // the row left this filter
    } catch {
      // revert on failure
      setApplications(prev =>
        prev.map(a => (a.id === app.id ? { ...a, status: app.status } : a))
      )
    } finally {
      setSavingId(null)
    }
  }

  async function handleNotesChange(app, newNotes) {
    setSavingId(app.id)
    try {
      await patchApplication(app.id, { notes: newNotes })
      setApplications(prev =>
        prev.map(a => (a.id === app.id ? { ...a, notes: newNotes } : a))
      )
    } catch {
      // keep old notes in state — the patch failed
    } finally {
      setSavingId(null)
    }
  }

  const filterChips = [
    { value: 'all', label: 'הכל' },
    ...STATUS_OPTIONS.map(s => ({ value: s.value, label: s.label })),
  ]

  return (
    <div className="tracker-page">
      <header className="dashboard-header">
        <h1 className="dashboard-title">JuniorTech 🚀</h1>
        <button onClick={handleLogout} className="logout-btn">התנתקות</button>
      </header>

      <hr className="dashboard-divider" />

      <div className="tracker-welcome">
        <div className="tracker-welcome__top">
          <h2 className="welcome-title">טבלת מעקב מועמדויות</h2>
          <button
            className="tracker-back-btn"
            onClick={() => navigate('/dashboard')}
            type="button"
            aria-label="חזרה לדשבורד"
          >
            ← חזרה לדשבורד
          </button>
        </div>
        <p className="tracker-subtitle">
          המעקב אחר המועמדויות שלך — סנני לפי סטטוס וערכי הערות
        </p>
      </div>

      <div className="tracker-toolbar">
        <div className="tracker-filters">
          {filterChips.map(chip => {
            const count =
              chip.value === 'all'
                ? summary.total
                : summary.by_status[chip.value] || 0
            return (
              <button
                key={chip.value}
                type="button"
                className={
                  'tracker-chip' +
                  (query.filter === chip.value ? ' tracker-chip-active' : '')
                }
                onClick={() => setQuery({ filter: chip.value, page: 1 })}
              >
                {chip.label} ({count})
              </button>
            )
          })}
        </div>

        <button
          type="button"
          className="tracker-add-btn"
          onClick={() => setShowModal(true)}
        >
          + הוספת מועמדות
        </button>
      </div>

      {error && (
        <p className="tracker-error">לא ניתן לטעון את המועמדויות כרגע</p>
      )}

      {!error && loading && <p className="tracker-loading">טוען מועמדויות...</p>}

      {!error && !loading && applications.length === 0 && (
        <p className="tracker-empty">
          {query.filter === 'all'
            ? 'עדיין אין מועמדויות — הוסיפי את הראשונה! 🎯'
            : 'אין מועמדויות בסטטוס זה'}
        </p>
      )}

      {!error && !loading && applications.length > 0 && (
        <div className="tracker-table-wrap">
          <table className="tracker-table">
            <thead>
              <tr>
                <th>תפקיד</th>
                <th>חברה</th>
                <th>תאריך הגשה</th>
                <th>סטטוס</th>
                <th>הערות</th>
                <th>ראיון</th>
              </tr>
            </thead>
            <tbody>
              {applications.map(app => {
                const meta = getStatusMeta(app.status)
                const isInterview = app.status === 'interview'
                const hasFeedback = Boolean(app.interview_feedback)
                // Parse saved feedback (may be a JSON string from the DB)
                let parsedFeedback = null
                if (hasFeedback) {
                  try {
                    parsedFeedback = typeof app.interview_feedback === 'string'
                      ? JSON.parse(app.interview_feedback)
                      : app.interview_feedback
                  } catch {
                    parsedFeedback = null
                  }
                }

                return (
                  <tr key={app.id} className={savingId === app.id ? 'tracker-row-saving' : ''}>
                    <td className="tracker-cell-title">{app.job_title}</td>
                    <td className="tracker-cell-company">{app.company_name}</td>
                    <td className="tracker-cell-date">{app.applied_at}</td>
                    <td>
                      <select
                        className="tracker-status-select"
                        style={{ color: meta.color, borderColor: meta.color }}
                        value={app.status}
                        onChange={e => handleStatusChange(app, e.target.value)}
                      >
                        {STATUS_OPTIONS.map(s => (
                          <option key={s.value} value={s.value}>{s.label}</option>
                        ))}
                      </select>
                    </td>
                    <td>
                      <textarea
                        className="tracker-notes"
                        rows={2}
                        defaultValue={app.notes}
                        onBlur={e => {
                          if (e.target.value !== app.notes) {
                            handleNotesChange(app, e.target.value)
                          }
                        }}
                      />
                    </td>
                    <td className="tracker-cell-interview">
                      {isInterview && (
                        <button
                          type="button"
                          className="tracker-interview-btn"
                          onClick={() => navigate(`/interview?mode=tailored&applicationId=${app.id}`)}
                          title="התכונן/י לראיון"
                        >
                          🎤 התכונן/י
                        </button>
                      )}
                      {!isInterview && (
                        <span className="tracker-interview-hint" title="זמין בסטטוס הוזמן/ה לראיון">
                          🔒
                        </span>
                      )}
                      {hasFeedback && parsedFeedback && (
                        <button
                          type="button"
                          className="tracker-feedback-btn"
                          onClick={() => setFeedbackModal(parsedFeedback)}
                          title="צפייה במשוב האחרון"
                        >
                          📋 משוב
                        </button>
                      )}
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}

      {!error && !loading && (
        <Pagination
          page={query.page}
          totalPages={totalPages}
          onPageChange={page => setQuery(q => ({ ...q, page }))}
        />
      )}

      {showModal && (
        <AddApplicationModal
          onClose={() => setShowModal(false)}
          onAdded={() => {
            setShowModal(false)
            setQuery({ filter: 'all', page: 1 }) // reloads the list
            loadSummary()
          }}
        />
      )}

      {feedbackModal && (
        <div className="tracker-feedback-overlay" role="dialog" aria-modal="true" aria-label="משוב ראיון">
          <div className="tracker-feedback-modal">
            <div className="tracker-feedback-modal__header">
              <h2 className="tracker-feedback-modal__title">משוב ראיון אחרון</h2>
              <button
                type="button"
                className="tracker-feedback-modal__close"
                onClick={() => setFeedbackModal(null)}
                aria-label="סגור"
              >
                ✕
              </button>
            </div>
            <div className="tracker-feedback-modal__body">
              <InterviewFeedbackCard feedback={feedbackModal} />
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
