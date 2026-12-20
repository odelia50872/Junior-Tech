/**
 * JuniorDashboard.jsx  —  Personal Dashboard (S3)
 *
 * Landing page for junior users after a successful login.
 * Owner: Dev #2 (auth flow routing)
 */

import React from 'react'
import './JuniorDashboard.css'

export default function JuniorDashboard() {
  const user = JSON.parse(localStorage.getItem('jt_user') || '{}')

  function handleLogout() {
    localStorage.removeItem('jt_token')
    localStorage.removeItem('jt_user')
    window.location.href = '/'
  }

  return (
    <div className="dashboard-page">
      <header className="dashboard-header">
        <h1 className="dashboard-title">JuniorTech 🚀</h1>
        <button onClick={handleLogout} className="logout-btn">התנתקות</button>
      </header>

      <hr className="dashboard-divider" />

      <div className="dashboard-welcome">
        <h2 className="welcome-title">שלום, {user.full_name || 'ג\'וניור'} 👋</h2>
        <p className="welcome-subtitle">ברוך הבא ללוח הבקרה האישי שלך</p>
      </div>

      <div className="feature-grid">
        <FeatureCard emoji="💼" title="לוח משרות"       desc="חפש וסנן משרות ג'וניורים" />
        <FeatureCard emoji="📋" title="טבלת המעקב"     desc="עקוב אחר המועמדויות שלך"  />
        <FeatureCard emoji="🤖" title="סיכום AI"        desc="סכם משרות חיצוניות"       />
        <FeatureCard emoji="🎤" title="סימולציית ראיון" desc="התאמן לפני הראיון"         />
      </div>

      <p className="wip-note">🚧 דף זה בפיתוח — פיצ'רים יתווספו בהמשך</p>
    </div>
  )
}

function FeatureCard({ emoji, title, desc }) {
  return (
    <div className="feature-card">
      <span className="card-emoji">{emoji}</span>
      <span className="card-title">{title}</span>
      <span className="card-desc">{desc}</span>
    </div>
  )
}
