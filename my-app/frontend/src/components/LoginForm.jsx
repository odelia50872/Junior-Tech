import { useState } from 'react'
import axios from 'axios'

const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000'

export default function LoginForm() {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [status, setStatus] = useState(null) // null | 'loading' | 'success' | 'error'
  const [message, setMessage] = useState('')

  async function handleSubmit(e) {
    e.preventDefault()
    setStatus('loading')
    setMessage('')

    try {
      const res = await axios.post(`${API_URL}/api/auth/login`, { email, password })
      setStatus('success')
      setMessage(`ברוך הבא, ${res.data.user.full_name}!`)
    } catch (err) {
      setStatus('error')
      setMessage(err.response?.data?.detail || 'שגיאה בהתחברות, נסה שנית')
    }
  }

  return (
    <div style={styles.card}>
      <h2 style={styles.title}>התחברות</h2>

      <form onSubmit={handleSubmit} style={styles.form}>
        <label style={styles.label}>אימייל</label>
        <input
          type="email"
          value={email}
          onChange={e => setEmail(e.target.value)}
          required
          placeholder="your@email.com"
          style={styles.input}
        />

        <label style={styles.label}>סיסמה</label>
        <input
          type="password"
          value={password}
          onChange={e => setPassword(e.target.value)}
          required
          placeholder="הכנס סיסמה"
          style={styles.input}
        />

        <button type="submit" disabled={status === 'loading'} style={styles.button}>
          {status === 'loading' ? 'מתחבר...' : 'התחבר'}
        </button>
      </form>

      {message && (
        <p style={status === 'success' ? styles.success : styles.error}>
          {message}
        </p>
      )}
    </div>
  )
}

const styles = {
  card: {
    background: '#fff',
    borderRadius: '12px',
    padding: '2rem',
    maxWidth: '400px',
    margin: '2rem auto',
    boxShadow: '0 2px 12px rgba(0,0,0,0.1)',
    direction: 'rtl',
  },
  title: {
    marginBottom: '1.5rem',
    fontSize: '1.4rem',
    color: '#1a1a2e',
  },
  form: {
    display: 'flex',
    flexDirection: 'column',
    gap: '0.75rem',
  },
  label: {
    fontSize: '0.9rem',
    color: '#444',
    marginBottom: '0.1rem',
  },
  input: {
    padding: '0.6rem 0.8rem',
    borderRadius: '8px',
    border: '1px solid #ccc',
    fontSize: '1rem',
    textAlign: 'right',
  },
  button: {
    marginTop: '0.5rem',
    padding: '0.75rem',
    borderRadius: '8px',
    border: 'none',
    background: '#4f46e5',
    color: '#fff',
    fontSize: '1rem',
    cursor: 'pointer',
  },
  success: {
    marginTop: '1rem',
    color: '#16a34a',
    fontWeight: 'bold',
  },
  error: {
    marginTop: '1rem',
    color: '#dc2626',
    fontWeight: 'bold',
  },
}
