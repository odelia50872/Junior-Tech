/**
 * LoginBox.jsx
 *
 * Owners: Developer #2 (login — S1) & Developer #3 (registration toggle — S2)
 * APIs:
 *   POST /api/auth/login    (S1)
 *   POST /api/auth/register (S2 — TODO Dev #3)
 */

import React from 'react'
import LoginForm from './LoginForm'
import './LoginBox.css'

export default function LoginBox() {
  return (
    <div className="login-box">
      <h3 className="login-box-title">כניסה למערכת 🔐</h3>
      <LoginForm />
      {/* TODO (Dev #3): add registration toggle here */}
    </div>
  )
}
