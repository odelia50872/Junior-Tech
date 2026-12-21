/**
 * RegisterForm.jsx  —  S2 Registration form
 *
 * Owner: Developer #2
 * API:   POST /api/auth/register
 *
 * Fields: full_name, email, password, career_stage, data_consent (checkbox)
 * On success: navigates to /dashboard (S3)
 */

import React, { useState } from 'react'
import { useNavigate, Link } from 'react-router-dom'
import axios from 'axios'
import './RegisterForm.css'

const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8001'

// Set to true to skip the real API call and use a mock response instead
const USE_MOCK = false

const CAREER_STAGE_OPTIONS = [
  { label: 'בחר/י שלב בקריירה', value: '' },
  { label: 'סטודנט/ית',         value: 'student' },
  { label: 'בוגר/ת',            value: 'graduate' },
  { label: 'בוגר/ת קורס',       value: 'bootcamp_graduate' },
]

export default function RegisterForm() {
  const navigate = useNavigate()

  const [form, setForm] = useState({
    full_name:    '',
    email:        '',
    password:     '',
    career_stage: '',
    data_consent: false,
  })

  const [errors,  setErrors]  = useState({})
  const [status,  setStatus]  = useState(null)   // null | 'loading' | 'error'
  const [apiError, setApiError] = useState('')

  function handleChange(e) {
    const { name, value, type, checked } = e.target
    setForm(prev => ({ ...prev, [name]: type === 'checkbox' ? checked : value }))
    setErrors(prev => ({ ...prev, [name]: '' }))
  }

  function validate() {
    const newErrors = {}
    if (!form.full_name.trim())
      newErrors.full_name = 'שם מלא הוא שדה חובה'
    if (!form.email.trim())
      newErrors.email = 'אימייל הוא שדה חובה'
    else if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(form.email))
      newErrors.email = 'פורמט האימייל אינו תקין'
    if (!form.password)
      newErrors.password = 'סיסמה היא שדה חובה'
    else if (form.password.length < 6)
      newErrors.password = 'הסיסמה חייבת להכיל לפחות 6 תווים'
    if (!form.career_stage)
      newErrors.career_stage = 'יש לבחור שלב בקריירה'
    if (!form.data_consent)
      newErrors.data_consent = 'יש לאשר שימוש אנונימי בנתונים'
    return newErrors
  }

  async function handleSubmit(e) {
    e.preventDefault()
    setApiError('')

    const newErrors = validate()
    if (Object.keys(newErrors).length > 0) {
      setErrors(newErrors)
      return
    }

    setStatus('loading')

    try {
      if (USE_MOCK) {
        // Mock: simulate a successful response
        await new Promise(r => setTimeout(r, 600))
      } else {
        await axios.post(`${API_URL}/api/auth/register`, {
          full_name:    form.full_name,
          email:        form.email,
          password:     form.password,
          career_stage: form.career_stage,
        })
      }
      navigate('/dashboard')
    } catch (err) {
      setStatus('error')
      setApiError(err.response?.data?.detail || 'שגיאה בהרשמה, נסה/י שנית')
    }
  }

  return (
    <div className="register-card">
      <h2 className="register-title">הרשמה</h2>

      {apiError && <p className="register-api-error">{apiError}</p>}

      <form onSubmit={handleSubmit} className="register-form" noValidate>

        <div className="register-field">
          <label className="register-label">שם מלא</label>
          <input
            type="text"
            name="full_name"
            value={form.full_name}
            onChange={handleChange}
            placeholder="ישראל ישראלי"
            className={`register-input${errors.full_name ? ' register-input--error' : ''}`}
          />
          {errors.full_name && <span className="register-error">{errors.full_name}</span>}
        </div>

        <div className="register-field">
          <label className="register-label">אימייל</label>
          <input
            type="email"
            name="email"
            value={form.email}
            onChange={handleChange}
            placeholder="your@email.com"
            className={`register-input${errors.email ? ' register-input--error' : ''}`}
          />
          {errors.email && <span className="register-error">{errors.email}</span>}
        </div>

        <div className="register-field">
          <label className="register-label">סיסמה</label>
          <input
            type="password"
            name="password"
            value={form.password}
            onChange={handleChange}
            placeholder="לפחות 6 תווים"
            className={`register-input${errors.password ? ' register-input--error' : ''}`}
          />
          {errors.password && <span className="register-error">{errors.password}</span>}
        </div>

        <div className="register-field">
          <label className="register-label">שלב בקריירה</label>
          <select
            name="career_stage"
            value={form.career_stage}
            onChange={handleChange}
            className={`register-input${errors.career_stage ? ' register-input--error' : ''}`}
          >
            {CAREER_STAGE_OPTIONS.map(opt => (
              <option key={opt.value} value={opt.value}>{opt.label}</option>
            ))}
          </select>
          {errors.career_stage && <span className="register-error">{errors.career_stage}</span>}
        </div>

        <div className="register-checkbox-row">
          <input
            type="checkbox"
            name="data_consent"
            id="data_consent"
            checked={form.data_consent}
            onChange={handleChange}
            className="register-checkbox"
          />
          <label htmlFor="data_consent" className="register-checkbox-label">
            אני מאשר/ת שימוש אנונימי בנתונים <span className="register-required">*</span>
          </label>
        </div>
        {errors.data_consent && <span className="register-error">{errors.data_consent}</span>}

        <button
          type="submit"
          disabled={status === 'loading'}
          className="register-button"
        >
          {status === 'loading' ? 'שולח...' : 'הרשמה'}
        </button>
      </form>

      <p className="register-login-hint">
        כבר רשום/ה?{' '}
        <Link to="/" className="register-login-link">התחברות</Link>
      </p>
    </div>
  )
}