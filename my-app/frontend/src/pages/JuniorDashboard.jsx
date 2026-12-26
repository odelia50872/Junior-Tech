/**
 * JuniorDashboard.jsx  —  Personal Dashboard (S3)
 *
 * Landing page for junior users after a successful login.
 * Owner: Dev #2 (auth flow routing)
 */

import React from 'react'
import { useNavigate } from 'react-router-dom'
import './JuniorDashboard.css'

export default function JuniorDashboard() {
  const user = JSON.parse(localStorage.getItem('jt_user') || '{}')
  const navigate = useNavigate()

  function handleLogout() {
    localStorage.removeItem('jt_token')
    localStorage.removeItem('jt_user')
    window.location.href = '/'
  }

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

      <div className="feature-grid">
        <FeatureCard emoji="💼" title="לוח משרות"       desc="חפש וסנן משרות ג'וניורים" onClick={() => navigate('/jobs')} />
        <FeatureCard emoji="📋" title="טבלת המעקב"     desc="עקוב אחר המועמדויות שלך"  />
        <FeatureCard emoji="🤖" title="סיכום AI"        desc="סכם משרות חיצוניות"       />
        <FeatureCard emoji="🎤" title="סימולציית ראיון" desc="התאמן לפני הראיון"         />
        <FeatureCard emoji="👤" title="הפרופיל שלי"     desc="פרטים אישיים והעדפות חיפוש" onClick={() => navigate('/profile')} />
      </div>

      <p className="wip-note">🚧 דף זה בפיתוח — פיצ'רים יתווספו בהמשך</p>
    </div>
  )
}

function FeatureCard({ emoji, title, desc, onClick }) {
  return (
    <div className="feature-card" onClick={onClick} style={onClick ? { cursor: 'pointer' } : {}}>
      <span className="card-emoji">{emoji}</span>
      <span className="card-title">{title}</span>
      <span className="card-desc">{desc}</span>
    </div>
  )
}
