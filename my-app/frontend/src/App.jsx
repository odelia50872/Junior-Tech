import { useEffect, useState } from 'react'
import LoginForm from './components/LoginForm'

const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8001'

function App() {
  const [stats, setStats] = useState(null)
  const [error, setError] = useState(false)

  useEffect(() => {
    fetch(`${API_URL}/api/system/stats`)
      .then(res => {
        if (!res.ok) throw new Error()
        return res.json()
      })
      .then(data => setStats(data))
      .catch(() => setError(true))
  }, [])

  return (
    <div style={styles.page}>
      <h1 style={styles.title}>JuniorTech 🚀</h1>
      <p style={styles.subtitle}>פלטפורמת חיפוש עבודה וניהול קריירה לג'וניורים</p>

      <hr style={styles.divider} />

      {/* Stats מבת 1 */}
      <div style={styles.statBox}>
        {error ? (
          <p style={styles.error}>לא ניתן לטעון נתוני המערכת</p>
        ) : !stats ? (
          <p style={styles.loading}>טוען נתונים...</p>
        ) : (
          <>
            <StatItem value={stats.active_jobs}     label="משרות פעילות במערכת" />
            <StatItem value={stats.total_users}     label="משתמשים רשומים"       />
            <StatItem value={stats.total_companies} label="חברות במערכת"         />
          </>
        )}
      </div>

      <hr style={styles.divider} />

      {/* טופס התחברות מבת 3 */}
      <LoginForm />
    </div>
  )
}

function StatItem({ value, label }) {
  return (
    <div style={styles.statItem}>
      <span style={styles.statValue}>{value}</span>
      <span style={styles.statLabel}>{label}</span>
    </div>
  )
}

const styles = {
  page: {
    fontFamily: 'sans-serif',
    padding: '3rem 2rem',
    direction: 'rtl',
    maxWidth: '600px',
    margin: '0 auto',
    textAlign: 'center',
  },
  title: {
    fontSize: '2.5rem',
    marginBottom: '0.5rem',
  },
  subtitle: {
    fontSize: '1.1rem',
    color: '#555',
    marginBottom: '1.5rem',
  },
  divider: {
    marginBottom: '2rem',
    borderColor: '#eee',
  },
  statBox: {
    display: 'flex',
    justifyContent: 'center',
    gap: '2rem',
    flexWrap: 'wrap',
    marginBottom: '2rem',
  },
  statItem: {
    display: 'flex',
    flexDirection: 'column',
    alignItems: 'center',
    backgroundColor: '#f4f7ff',
    borderRadius: '12px',
    padding: '1.2rem 2rem',
    minWidth: '140px',
  },
  statValue: {
    fontSize: '2.5rem',
    fontWeight: 'bold',
    color: '#2563eb',
  },
  statLabel: {
    fontSize: '0.9rem',
    color: '#444',
    marginTop: '0.3rem',
  },
  loading: { color: '#888' },
  error:   { color: '#dc2626' },
}

export default App
