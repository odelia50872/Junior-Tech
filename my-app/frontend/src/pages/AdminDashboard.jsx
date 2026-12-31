/**
 * AdminDashboard.jsx  —  US 5.2.1 Admin Management Interface
 *
 * Three tabs: Jobs | Articles | Meetups
 * Each tab: table with Edit / Delete + "+ הוסף חדש" button → AdminModal
 *
 * Protected by AdminRoute (content_manager or admin role).
 * Data layer: src/services/adminApi.js (USE_MOCK flag there).
 */

import React, { useCallback, useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import AdminModal from '../components/AdminModal'
import {
  getJobs,    createJob,    updateJob,    deleteJob,
  getArticles, createArticle, updateArticle, deleteArticle,
  getMeetups,  createMeetup,  updateMeetup,  deleteMeetup,
} from '../services/adminApi'
import './AdminDashboard.css'

// ── Tab config ───────────────────────────────────────────────────
const TABS = [
  { key: 'jobs',     label: '💼 משרות'  },
  { key: 'articles', label: '📝 מאמרים' },
  { key: 'meetups',  label: '📅 מפגשים' },
]

// ── Field definitions per entity ─────────────────────────────────
const JOB_FIELDS = [
  { key: 'title',        label: 'כותרת',         type: 'text',   required: true },
  { key: 'company_name', label: 'חברה',           type: 'text',   required: true },
  { key: 'location',     label: 'מיקום',          type: 'text' },
  { key: 'job_type',     label: 'סוג משרה',       type: 'select', options: ['משרה מלאה', 'חלקית', 'משרת סטודנט', 'פרילנס'] },
  { key: 'external_url', label: 'קישור חיצוני',   type: 'text',   placeholder: 'https://...' },
  { key: 'is_active',    label: 'פעיל',           type: 'checkbox' },
]

const ARTICLE_FIELDS = [
  { key: 'title', label: 'כותרת',  type: 'text',     required: true },
  { key: 'body',  label: 'תוכן',   type: 'textarea' },
  { key: 'topic', label: 'נושא',   type: 'select',   options: ['interviews', 'career'] },
]

const MEETUP_FIELDS = [
  { key: 'title', label: 'שם האירוע', type: 'text',     required: true },
  { key: 'body',  label: 'תיאור',     type: 'textarea' },
  { key: 'topic', label: 'נושא',      type: 'select',   options: ['interviews', 'career'] },
]

// ── Main component ────────────────────────────────────────────────
export default function AdminDashboard() {
  const navigate  = useNavigate()
  const user      = JSON.parse(localStorage.getItem('jt_user') || '{}')
  const [tab, setTab] = useState('jobs')

  function handleLogout() {
    localStorage.removeItem('jt_token')
    localStorage.removeItem('jt_user')
    window.location.href = '/'
  }

  return (
    <div className="admin-page">

      {/* ── Header ─────────────────────────────────────────── */}
      <header className="admin-header">
        <div className="admin-header__right">
          <h1 className="admin-title">JuniorTech 🚀 — ניהול תוכן</h1>
          <span className="admin-role-badge">
            {user.role === 'admin' ? 'מנהל' : 'מנהל תוכן'}
          </span>
        </div>
        <div className="admin-header__left">
          <span className="admin-username">{user.full_name || user.email || ''}</span>
          <button className="admin-logout-btn" onClick={handleLogout}>התנתקות</button>
        </div>
      </header>

      <hr className="admin-divider" />

      {/* ── Tabs ───────────────────────────────────────────── */}
      <nav className="admin-tabs" role="tablist" aria-label="קטגוריות ניהול">
        {TABS.map(t => (
          <button
            key={t.key}
            className={`admin-tab ${tab === t.key ? 'admin-tab--active' : ''}`}
            onClick={() => setTab(t.key)}
            type="button"
            role="tab"
            aria-selected={tab === t.key}
            aria-controls={`admin-panel-${t.key}`}
            id={`admin-tab-${t.key}`}
          >
            {t.label}
          </button>
        ))}
      </nav>

      {/* ── Tab content ────────────────────────────────────── */}
      <div className="admin-content">
        <div id="admin-panel-jobs" role="tabpanel" aria-labelledby="admin-tab-jobs" hidden={tab !== 'jobs'}>
          <JobsTab />
        </div>
        <div id="admin-panel-articles" role="tabpanel" aria-labelledby="admin-tab-articles" hidden={tab !== 'articles'}>
          <ArticlesTab />
        </div>
        <div id="admin-panel-meetups" role="tabpanel" aria-labelledby="admin-tab-meetups" hidden={tab !== 'meetups'}>
          <MeetupsTab />
        </div>
      </div>

    </div>
  )
}

// ════════════════════════════════════════════════════════════════
// Generic tab shell — handles load / empty / error states
// ════════════════════════════════════════════════════════════════
function TabShell({ fetchFn, createFn, updateFn, deleteFn, fields, columns, rowKey, addLabel, children }) {
  const [items,   setItems]   = useState([])
  const [loading, setLoading] = useState(true)
  const [error,   setError]   = useState(null)
  const [modal,   setModal]   = useState(null)   // null | { mode: 'add'|'edit', item?: object }
  const [confirm, setConfirm] = useState(null)   // null | { id }
  const [toast,   setToast]   = useState(null)   // null | { type, msg }

  const load = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const data = await fetchFn()
      // fetchFn returns { jobs|articles|meetups: [...] } — grab the first array value
      const list = Object.values(data)[0]
      setItems(Array.isArray(list) ? list : [])
    } catch (err) {
      setError(err.message || 'שגיאה בטעינת הנתונים')
    } finally {
      setLoading(false)
    }
  }, [fetchFn])

  useEffect(() => { load() }, [load])

  // Auto-dismiss toast
  useEffect(() => {
    if (!toast) return
    const t = setTimeout(() => setToast(null), 3000)
    return () => clearTimeout(t)
  }, [toast])

  // Close modal/confirm on Escape
  useEffect(() => {
    function handleKey(e) {
      if (e.key !== 'Escape') return
      if (modal) setModal(null)
      else if (confirm) setConfirm(null)
    }
    document.addEventListener('keydown', handleKey)
    return () => document.removeEventListener('keydown', handleKey)
  }, [modal, confirm])

  async function handleSave(formData) {
    if (modal.mode === 'add') {
      const result = await createFn(formData)
      const newItem = Object.values(result)[0]
      setItems(prev => [newItem, ...prev])
    } else {
      const result = await updateFn(modal.item.id, formData)
      const updated = Object.values(result)[0]
      setItems(prev => prev.map(i => i.id === updated.id ? updated : i))
    }
    setModal(null)
    setToast({ type: 'success', msg: modal.mode === 'add' ? 'הפריט נוסף בהצלחה ✅' : 'הפריט עודכן בהצלחה ✅' })
  }

  async function handleDelete(id) {
    try {
      await deleteFn(id)
      setItems(prev => prev.filter(i => i.id !== id))
      setToast({ type: 'success', msg: 'הפריט נמחק ✅' })
    } catch (err) {
      setToast({ type: 'error', msg: err.message || 'שגיאה במחיקה' })
    } finally {
      setConfirm(null)
    }
  }

  return (
    <div>
      {/* Toast */}
      {toast && (
        <div className={`admin-toast admin-toast--${toast.type}`} role="status">
          {toast.msg}
        </div>
      )}

      {/* Toolbar */}
      <div className="admin-toolbar">
        <button
          className="admin-add-btn"
          type="button"
          onClick={() => setModal({ mode: 'add' })}
        >
          + {addLabel}
        </button>
      </div>

      {/* States */}
      {loading && <p className="admin-state-msg">טוען...</p>}
      {error   && (
        <div className="admin-error-banner" role="alert">
          ❌ {error}
          <button className="admin-retry-btn" onClick={load}>נסה שנית</button>
        </div>
      )}
      {!loading && !error && items.length === 0 && (
        <p className="admin-state-msg">אין פריטים עדיין — הוסף/י ראשון!</p>
      )}

      {/* Table */}
      {!loading && !error && items.length > 0 && (
        <div className="admin-table-wrap">
          <table className="admin-table">
            <thead>
              <tr>
                {columns.map(c => <th key={c.key}>{c.label}</th>)}
                <th>פעולות</th>
              </tr>
            </thead>
            <tbody>
              {items.map(item => (
                <tr key={item[rowKey] ?? item.id}>
                  {columns.map(c => (
                    <td key={c.key} className="admin-td">
                      {c.render ? c.render(item[c.key], item) : (item[c.key] ?? '—')}
                    </td>
                  ))}
                  <td className="admin-td admin-td--actions">
                    <button
                      className="admin-action-btn admin-action-btn--edit"
                      onClick={() => setModal({ mode: 'edit', item })}
                      type="button"
                      aria-label={`ערוך פריט`}
                    >
                      ✏️ ערוך
                    </button>
                    <button
                      className="admin-action-btn admin-action-btn--delete"
                      onClick={() => setConfirm({ id: item.id })}
                      type="button"
                      aria-label={`מחק פריט`}
                    >
                      🗑️ מחק
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* Add / Edit modal */}
      {modal && (
        <AdminModal
          title={modal.mode === 'add' ? addLabel : `עריכה`}
          fields={fields}
          initialData={modal.item || {}}
          onSave={handleSave}
          onClose={() => setModal(null)}
        />
      )}

      {/* Delete confirmation */}
      {confirm && (
        <div className="admin-modal-overlay" onClick={e => e.target === e.currentTarget && setConfirm(null)}>
          <div className="admin-confirm" role="dialog" aria-modal="true" aria-labelledby="confirm-title">
            <p className="admin-confirm__msg" id="confirm-title">האם למחוק את הפריט? פעולה זו אינה הפיכה.</p>
            <div className="admin-confirm__actions">
              <button className="admin-modal__btn-cancel" onClick={() => setConfirm(null)}>ביטול</button>
              <button className="admin-confirm__delete-btn" onClick={() => handleDelete(confirm.id)}>מחק</button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}

// ════════════════════════════════════════════════════════════════
// JOBS TAB
// ════════════════════════════════════════════════════════════════
const JOB_COLUMNS = [
  { key: 'title',        label: 'כותרת' },
  { key: 'company_name', label: 'חברה' },
  { key: 'location',     label: 'מיקום' },
  { key: 'job_type',     label: 'סוג' },
  { key: 'is_active',    label: 'סטטוס', render: v => (
    <span className={`admin-status-badge ${v ? 'admin-status-badge--active' : 'admin-status-badge--inactive'}`}>
      {v ? 'פעיל' : 'לא פעיל'}
    </span>
  )},
]

function JobsTab() {
  return (
    <TabShell
      fetchFn={getJobs}
      createFn={createJob}
      updateFn={updateJob}
      deleteFn={deleteJob}
      fields={JOB_FIELDS}
      columns={JOB_COLUMNS}
      rowKey="id"
      addLabel="הוסף משרה"
    />
  )
}

// ════════════════════════════════════════════════════════════════
// ARTICLES TAB
// ════════════════════════════════════════════════════════════════
const ARTICLE_COLUMNS = [
  { key: 'title', label: 'כותרת' },
  { key: 'topic', label: 'נושא' },
  { key: 'type',  label: 'סוג', render: () => 'article' },
]

function ArticlesTab() {
  return (
    <TabShell
      fetchFn={getArticles}
      createFn={createArticle}
      updateFn={updateArticle}
      deleteFn={deleteArticle}
      fields={ARTICLE_FIELDS}
      columns={ARTICLE_COLUMNS}
      rowKey="id"
      addLabel="הוסף מאמר"
    />
  )
}

// ════════════════════════════════════════════════════════════════
// MEETUPS TAB
// ════════════════════════════════════════════════════════════════
const MEETUP_COLUMNS = [
  { key: 'title', label: 'שם האירוע' },
  { key: 'topic', label: 'נושא' },
  { key: 'type',  label: 'סוג', render: () => 'meetup' },
]

function MeetupsTab() {
  return (
    <TabShell
      fetchFn={getMeetups}
      createFn={createMeetup}
      updateFn={updateMeetup}
      deleteFn={deleteMeetup}
      fields={MEETUP_FIELDS}
      columns={MEETUP_COLUMNS}
      rowKey="id"
      addLabel="הוסף מפגש"
    />
  )
}
