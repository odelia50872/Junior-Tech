/**
 * JuniorDashboard.jsx  —  Personal Dashboard (S3 + Sprint 2 US 3.1.3)
 *
 * Landing page for junior users after a successful login.
 *
 * Sprint 2 additions:
 *   - Live metric cards computed from the logged-in user's applications
 *     (GET /api/applications — mock until backend merges)
 *   - Status distribution chart (CSS bars, no chart library)
 *   - Feature cards are now clickable links; the tracker card leads
 *     to /tracker (US 3.1.2)
 *
 * Owner: Dev #2 (auth flow routing) + Sprint 2 frontend tasks
 */

import React, { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  getApplications,
  STATUS_OPTIONS,
} from '../services/applicationsApi'
import './JuniorDashboard.css'

export default function JuniorDashboard() {
  const navigate = useNavigate()
  const user = JSON.parse(localStorage.getItem('jt_user') || '{}')

  const [applications, setApplications] = useState([])
  const [statsError, setStatsError] = useState(false)

  useEffect(() => {
    // Metrics reflect ONLY the logged-in user's applications
    getApplications()
      .then(data => setApplications(data.applications))
      .catch(() => setStatsError(true))
  }, [])

  function handleLogout() {
    localStorage.removeItem('jt_token')
    localStorage.removeItem('jt_user')
    window.location.href = '/'
  }

  // ── Metric cards (US 3.1.3) ──────────────────────────────────
  const total = applications.length
  const open = applications.filter(a =>
    a.status === 'applied' || a.status === 'interview'
  ).length
  const interviews = applications.filter(a => a.status === 'interview').length
  const offers = applications.filter(a => a.status === 'offer').length

  const metrics = [
    { label: 'סה״כ מועמדויות', value: total, emoji: '📋' },
    { label: 'מועמדויות פתוחות', value: open, emoji: '⏳' },
    { label: 'בשלב ראיון', value: interviews, emoji: '🎤' },
    { label: 'הצעות', value: offers, emoji: '🎉' },
  ]

  // ── Status distribution (CSS bar chart) ──────────────────────
  const statusCounts = STATUS_OPTIONS.map(s => ({
    ...s,
    count: applications.filter(a => a.status === s.value).length,
  }))
  const maxCount = Math.max(...statusCounts.map(s => s.count), 1)

  return (
    <div className="dashboard-page">
      <header className="dashboard-header">
        <h1 className="dashboard-title">JuniorTech 🚀</h1>
        <div className="dashboard-header__user">
          <div className="dashboard-user-badge">
            <span className="dashboard-user-avatar">
              {(user.full_name || 'J').charAt(0).toUpperCase()}
            </span>
            <div className="dashboard-user-info">
              <span className="dashboard-user-name">{user.full_name || 'ג\'וניור'}</span>
              <span className="dashboard-user-email">{user.email || ''}</span>
            </div>
          </div>
          <button onClick={handleLogout} className="logout-btn">התנתקות</button>
        </div>
      </header>

      <hr className="dashboard-divider" />

      <div className="dashboard-welcome">
        <h2 className="welcome-title">שלום, {user.full_name || 'ג\'וניור'} 👋</h2>
        <p className="welcome-subtitle">ברוך הבא ללוח הבקרה האישי שלך</p>
      </div>

      {/* ── Metric cards (US 3.1.3) ───────────────────────────── */}
      <section className="metrics-section">
        <h3 className="section-heading">המדדים שלי</h3>
        {statsError && (
          <p className="metrics-error">לא ניתן לטעון את המדדים כרגע</p>
        )}
        {!statsError && total === 0 && (
          <p className="metrics-loading">טוען מדדים...</p>
        )}
        {!statsError && total > 0 && (
          <div className="metrics-grid">
            {metrics.map(m => (
              <div key={m.label} className="metric-card">
                <span className="metric-emoji">{m.emoji}</span>
                <span className="metric-value">{m.value}</span>
                <span className="metric-label">{m.label}</span>
              </div>
            ))}
          </div>
        )}
      </section>

      {/* ── Status distribution chart (US 3.1.3) ─────────────── */}
      {total > 0 && (
        <section className="chart-section">
          <h3 className="section-heading">התפלגות סטטוסים</h3>
          <div className="chart-bars">
            {statusCounts.map(s => (
              <div key={s.value} className="chart-row">
                <span className="chart-label">{s.label}</span>
                <div className="chart-track">
                  <div
                    className="chart-fill"
                    style={{
                      width: `${(s.count / maxCount) * 100}%`,
                      background: s.color,
                    }}
                  />
                </div>
                <span className="chart-count">{s.count}</span>
              </div>
            ))}
          </div>
        </section>
      )}

      <hr className="dashboard-divider" />

      <div className="feature-grid">
        <FeatureCard emoji="💼" title="לוח משרות"       desc="חפש וסנן משרות ג'וניורים" onClick={() => navigate('/jobs')} />
        <FeatureCard emoji="📋" title="טבלת המעקב"     desc="עקוב אחר המועמדויות שלך"  onClick={() => navigate('/tracker')} />
        <FeatureCard emoji="📚" title="מאמרים ומפגשים" desc="תוכן מקצועי ואירועים"      onClick={() => navigate('/hub')} />
        <FeatureCard emoji="🤖" title="סיכום AI"        desc="סכם משרות חיצוניות"       />
        <FeatureCard emoji="🎤" title="סימולציית ראיון" desc="התאמן לפני הראיון"         />
        <FeatureCard emoji="👤" title="הפרופיל שלי"     desc="פרטים אישיים והעדפות חיפוש" onClick={() => navigate('/profile')} />
      </div>

      <p className="wip-note">🚧 דף זה בפיתוח — פיצ'רים יתווספו בהמשך</p>
    </div>
  )
}

function FeatureCard({ emoji, title, desc, onClick }) {
  const clickable = typeof onClick === 'function'
  return (
    <div
      className={'feature-card' + (clickable ? ' feature-card-clickable' : '')}
      onClick={onClick}
      role={clickable ? 'button' : undefined}
      tabIndex={clickable ? 0 : undefined}
      onKeyDown={clickable ? e => (e.key === 'Enter' && onClick()) : undefined}
    >
      <span className="card-emoji">{emoji}</span>
      <span className="card-title">{title}</span>
      <span className="card-desc">{desc}</span>
    </div>
  )
}
