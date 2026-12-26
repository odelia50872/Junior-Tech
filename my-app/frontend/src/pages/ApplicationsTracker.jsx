/**
 * ApplicationsTracker.jsx  —  US 3.1.2 (Task #69)
 *
 * Personal applications tracking table for the logged-in junior user.
 *
 *   - Lists all of the user's applications (GET /api/applications)
 *   - Filter by status via filter chips
 *   - Inline editing of status (select) and notes (textarea) per row
 *     (PATCH /api/applications/{id})
 *   - "Add application" button opens AddApplicationModal (US 3.1.1)
 *
 * API used: services/applicationsApi.js (mock mode until backend merges)
 */

import React, { useCallback, useEffect, useState } from 'react'
import AddApplicationModal from '../components/AddApplicationModal'
import {
  getApplications,
  patchApplication,
  STATUS_OPTIONS,
  getStatusMeta,
} from '../services/applicationsApi'
import './ApplicationsTracker.css'

export default function ApplicationsTracker() {
  const [applications, setApplications] = useState([])
  const [loading,   setLoading]   = useState(true)
  const [error,     setError]     = useState(false)
  const [filter,    setFilter]    = useState('all')
  const [showModal, setShowModal] = useState(false)
  const [savingId,  setSavingId]  = useState(null)

  function handleLogout() {
    localStorage.removeItem('jt_token')
    localStorage.removeItem('jt_user')
    window.location.href = '/'
  }

  const loadApplications = useCallback(async () => {
    setLoading(true)
    setError(false)
    try {
      const data = await getApplications()
      setApplications(data.applications)
    } catch {
      setError(true)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    loadApplications()
  }, [loadApplications])

  async function handleStatusChange(app, newStatus) {
    setSavingId(app.id)
    try {
      const updatedList = applications.map(a =>
        a.id === app.id ? { ...a, status: newStatus } : a
      )
      setApplications(updatedList) // optimistic update
      await patchApplication(app.id, { status: newStatus })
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

  const visible =
    filter === 'all'
      ? applications
      : applications.filter(a => a.status === filter)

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
        <h2 className="welcome-title">טבלת מעקב מועמדויות</h2>
        <p className="tracker-subtitle">
          המעקב אחר המועמדויות שלך — סנני לפי סטטוס וערכי הערות
        </p>
      </div>

      <div className="tracker-toolbar">
        <div className="tracker-filters">
          {filterChips.map(chip => {
            const count =
              chip.value === 'all'
                ? applications.length
                : applications.filter(a => a.status === chip.value).length
            return (
              <button
                key={chip.value}
                type="button"
                className={
                  'tracker-chip' +
                  (filter === chip.value ? ' tracker-chip-active' : '')
                }
                onClick={() => setFilter(chip.value)}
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

      {!error && !loading && visible.length === 0 && (
        <p className="tracker-empty">
          {applications.length === 0
            ? 'עדיין אין מועמדויות — הוסיפי את הראשונה! 🎯'
            : 'אין מועמדויות בסטטוס זה'}
        </p>
      )}

      {!error && !loading && visible.length > 0 && (
        <div className="tracker-table-wrap">
          <table className="tracker-table">
            <thead>
              <tr>
                <th>תפקיד</th>
                <th>חברה</th>
                <th>תאריך הגשה</th>
                <th>סטטוס</th>
                <th>הערות</th>
              </tr>
            </thead>
            <tbody>
              {visible.map(app => {
                const meta = getStatusMeta(app.status)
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
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}

      {showModal && (
        <AddApplicationModal
          onClose={() => setShowModal(false)}
          onAdded={() => {
            setShowModal(false)
            loadApplications()
          }}
        />
      )}
    </div>
  )
}
