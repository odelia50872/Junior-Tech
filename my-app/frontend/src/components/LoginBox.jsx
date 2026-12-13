/**
 * LoginBox.jsx
 *
 * Owners: Developer #2 (login — S1) & Developer #3 (registration toggle — S2)
 * APIs:
 *   POST /api/auth/login    (S1)
 *   POST /api/auth/register (S2)
 *
 * Currently a placeholder. Replace this comment block and the placeholder
 * content below with the real login / registration form implementation.
 *
 * Expected final behaviour:
 *   - Default view: email + password fields, "התחבר" button  → POST /api/auth/login
 *   - Toggle link:  switch to registration form              → POST /api/auth/register
 */

import React from 'react'

export default function LoginBox() {
  return (
    <div style={styles.container}>
      <p style={styles.placeholder}>
        {/* TODO (Dev #2): login form — POST /api/auth/login */}
        {/* TODO (Dev #3): registration toggle — POST /api/auth/register */}
        🔐 כאן יופיע טופס ההתחברות / הרשמה
      </p>
    </div>
  )
}

const styles = {
  container: {
    border: '2px dashed #93c5fd',
    borderRadius: '12px',
    padding: '2rem',
    textAlign: 'center',
    backgroundColor: '#eff6ff',
  },
  placeholder: {
    color: '#3b82f6',
    fontSize: '1rem',
    margin: 0,
  },
}
