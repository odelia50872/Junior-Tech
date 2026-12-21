/**
 * Dashboard.jsx  —  S3
 * Post-login / post-register landing screen (placeholder).
 */

import React from 'react'
import { useNavigate } from 'react-router-dom'

export default function Dashboard() {
  const navigate = useNavigate()

  return (
    <div style={styles.page}>
      <h1 style={styles.title}>JuniorTech 🚀</h1>
      <div style={styles.card}>
        <h2 style={styles.heading}>ברוך/ה הבא/ה לדשבורד!</h2>
        <p style={styles.text}>זהו מסך S3 — הפרופיל והדשבורד שלך יופיעו כאן בקרוב.</p>
        <button style={styles.button} onClick={() => navigate('/')}>חזרה לדף הבית</button>
      </div>
    </div>
  )
}

const styles = {
  page: {
    fontFamily: 'sans-serif',
    direction: 'rtl',
    padding: '3rem 2rem',
    maxWidth: '680px',
    margin: '0 auto',
    textAlign: 'center',
  },
  title: { fontSize: '2rem', marginBottom: '2rem' },
  card: {
    background: '#f0fdf4',
    border: '1px solid #bbf7d0',
    borderRadius: '12px',
    padding: '2rem',
  },
  heading: { fontSize: '1.4rem', color: '#15803d', marginBottom: '1rem' },
  text: { color: '#374151', marginBottom: '1.5rem' },
  button: {
    padding: '0.65rem 1.5rem',
    background: '#4f46e5',
    color: '#fff',
    border: 'none',
    borderRadius: '8px',
    fontSize: '1rem',
    cursor: 'pointer',
  },
}