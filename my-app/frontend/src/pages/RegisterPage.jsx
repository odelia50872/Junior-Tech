/**
 * RegisterPage.jsx  —  S2
 * Route: /register
 */

import React from 'react'
import RegisterForm from '../components/RegisterForm'

export default function RegisterPage() {
  return (
    <div style={styles.page}>
      <h1 style={styles.logo}>JuniorTech 🚀</h1>
      <RegisterForm />
    </div>
  )
}

const styles = {
  page: {
    fontFamily: 'sans-serif',
    direction: 'rtl',
    padding: '2rem',
    minHeight: '100vh',
    background: '#f8fafc',
  },
  logo: {
    textAlign: 'center',
    fontSize: '1.8rem',
    marginBottom: '0.5rem',
    color: '#1e3a5f',
  },
}