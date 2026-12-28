/**
 * LoginForm.jsx  —  Login form component (S1)
 *
 * Owner : Dev #2
 * API   : POST /api/auth/login
 *
 * On success:
 *   - Saves access_token to localStorage as 'jt_token'
 *   - Saves user object to localStorage as 'jt_user'
 *   - Redirects by role:
 *       junior          → /dashboard  (S3)
 *       content_manager → /content    (S12)
 *
 * On failure:
 *   - Displays a unified error message in Hebrew.
 */

import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import axios from 'axios'
import './LoginForm.css'

const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8001'

export default function LoginForm() {
  const navigate = useNavigate()

  const [email,    setEmail]    = useState('')
  const [password, setPassword] = useState('')
  const [loading,  setLoading]  = useState(false)
  const [error,    setError]    = useState('')

  async function handleSubmit(e) {
    e.preventDefault()
    setLoading(true)
    setError('')

    try {
      const res = await axios.post(`${API_URL}/api/auth/login`, { email, password })
      const { access_token, user } = res.data

      // Save token and user to localStorage
      localStorage.setItem('jt_token', access_token)
      localStorage.setItem('jt_user',  JSON.stringify(user))

      // Route by role
      if (user.role === 'content_manager') {
        navigate('/content')
      } else {
        navigate('/dashboard')
      }

    } catch (err) {
      // One unified message for any credentials failure — never reveal
      // whether the email or the password was wrong.
      const status = err.response?.status
      if (status === 401 || status === 422) {
        setError('אימייל או סיסמה שגויים')
      } else {
        setError('אירעה שגיאה בהתחברות, נסה שוב מאוחר יותר')
      }
    } finally {
      setLoading(false)
    }
  }

  return (
    <form onSubmit={handleSubmit} className="login-form">

      <div className="form-field">
        <label className="form-label">אימייל</label>
        <input
          type="email"
          value={email}
          onChange={e => setEmail(e.target.value)}
          required
          placeholder="your@email.com"
          className="form-input"
          autoComplete="email"
        />
      </div>

      <div className="form-field">
        <label className="form-label">סיסמה</label>
        <input
          type="password"
          value={password}
          onChange={e => setPassword(e.target.value)}
          required
          placeholder="הכנס סיסמה"
          className="form-input"
          autoComplete="current-password"
        />
      </div>

      {error && (
        <p className="form-error" role="alert">{error}</p>
      )}

      <button type="submit" disabled={loading} className="submit-btn">
        {loading ? 'מתחבר...' : 'התחבר'}
      </button>

    </form>
  )
}
