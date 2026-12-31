/**
 * AdminRoute.jsx  —  Route guard for admin/content_manager pages
 *
 * - Not logged in           → redirect to /
 * - Logged in, wrong role   → show 403 message with back button
 * - Logged in, correct role → render children
 *
 * Accepted roles: 'admin', 'content_manager'
 */

import React from 'react'
import { Navigate } from 'react-router-dom'

export default function AdminRoute({ children }) {
  const token = localStorage.getItem('jt_token')
  const user  = JSON.parse(localStorage.getItem('jt_user') || 'null')

  if (!token || !user) {
    return <Navigate to="/" replace />
  }

  if (user.role !== 'admin' && user.role !== 'content_manager') {
    return <Forbidden />
  }

  return children
}

function Forbidden() {
  return (
    <div style={styles.page}>
      <span style={styles.icon}>🔒</span>
      <h1 style={styles.title}>403 — אין הרשאה</h1>
      <p style={styles.message}>אין לך הרשאה לגשת לעמוד זה</p>
      <button style={styles.btn} onClick={() => window.location.href = '/'}>
        חזרה לדף הבית
      </button>
    </div>
  )
}

const styles = {
  page: {
    fontFamily: 'sans-serif',
    direction: 'rtl',
    minHeight: '100vh',
    display: 'flex',
    flexDirection: 'column',
    alignItems: 'center',
    justifyContent: 'center',
    gap: '1rem',
    background: '#f8fafc',
    padding: '2rem',
  },
  icon:    { fontSize: '3.5rem' },
  title:   { fontSize: '1.8rem', color: '#1e3a5f', margin: 0 },
  message: { fontSize: '1rem', color: '#6b7280', margin: 0 },
  btn: {
    marginTop: '0.5rem',
    padding: '0.6rem 1.5rem',
    borderRadius: '8px',
    border: 'none',
    background: '#2563eb',
    color: '#fff',
    fontSize: '1rem',
    cursor: 'pointer',
  },
}
