/**
 * ContentManagerDashboard.jsx  —  Content Management Screen (S12)
 *
 * Landing page for content_manager users after a successful login.
 * Owner: Dev #2 (auth flow routing)
 */

import React from 'react'
import './ContentManagerDashboard.css'

export default function ContentManagerDashboard() {
  const user = JSON.parse(localStorage.getItem('jt_user') || '{}')

  function handleLogout() {
    localStorage.removeItem('jt_token')
    localStorage.removeItem('jt_user')
    window.location.href = '/'
  }

  return (
    <div className="cm-page">
      <header className="cm-header">
        <h1 className="cm-title">JuniorTech 🚀 — ניהול תוכן</h1>
        <button onClick={handleLogout} className="logout-btn">התנתקות</button>
      </header>

      <hr className="cm-divider" />

      <div className="cm-welcome">
        <h2 className="welcome-title">שלום, {user.full_name || 'מנהל'} 👋</h2>
        <p className="welcome-subtitle">מסך ניהול התוכן</p>
      </div>

      <div className="manage-grid">
        <ManageCard emoji="💼" title="ניהול משרות"  desc="פרסם, ערוך והסר משרות"  />
        <ManageCard emoji="📝" title="ניהול מאמרים" desc="פרסם תכנים מקצועיים"    />
        <ManageCard emoji="📅" title="ניהול מפגשים" desc="נהל Meetups ואירועים"   />
      </div>

      <p className="wip-note">🚧 דף זה בפיתוח — פיצ'רים יתווספו בהמשך</p>
    </div>
  )
}

function ManageCard({ emoji, title, desc }) {
  return (
    <div className="manage-card">
      <span className="card-emoji">{emoji}</span>
      <span className="card-title">{title}</span>
      <span className="card-desc">{desc}</span>
    </div>
  )
}
