/**
 * StatsWidget.jsx
 *
 * Owner: Developer #1
 * API:   GET /api/system/stats
 *
 * Displays live platform statistics: active jobs, registered users,
 * and companies. Fetches from the backend on mount and handles
 * loading / error states in Hebrew.
 */

import React, { useEffect, useState } from 'react'

const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000'

export default function StatsWidget() {
  const [stats, setStats]   = useState(null)
  const [error, setError]   = useState(false)

  useEffect(() => {
    fetch(`${API_URL}/api/system/stats`)
      .then(res => {
        if (!res.ok) throw new Error('stats fetch failed')
        return res.json()
      })
      .then(data => setStats(data))
      .catch(() => setError(true))
  }, [])

  if (error) {
    return <p style={styles.error}>לא ניתן לטעון נתונים מהשרת</p>
  }

  if (!stats) {
    return <p style={styles.loading}>טוען נתונים...</p>
  }

  return (
    <div style={styles.container}>
      <StatItem value={stats.active_jobs}     label="משרות פעילות" />
      <StatItem value={stats.total_users}     label="משתמשים רשומים" />
      <StatItem value={stats.total_companies} label="חברות במערכת" />
    </div>
  )
}

function StatItem({ value, label }) {
  return (
    <div style={styles.card}>
      <span style={styles.value}>{value}</span>
      <span style={styles.label}>{label}</span>
    </div>
  )
}

const styles = {
  container: {
    display: 'flex',
    justifyContent: 'center',
    gap: '2rem',
    flexWrap: 'wrap',
  },
  card: {
    display: 'flex',
    flexDirection: 'column',
    alignItems: 'center',
    backgroundColor: '#f4f7ff',
    borderRadius: '12px',
    padding: '1.2rem 2rem',
    minWidth: '140px',
  },
  value: {
    fontSize: '2.5rem',
    fontWeight: 'bold',
    color: '#2563eb',
  },
  label: {
    fontSize: '0.9rem',
    color: '#444',
    marginTop: '0.3rem',
  },
  loading: { color: '#888' },
  error:   { color: '#dc2626' },
}
