/**
 * LandingPage.jsx  —  S1
 * The original landing page content, now living at route "/"
 */

import React from 'react'
import StatsWidget     from '../components/StatsWidget'
import LoginForm       from '../components/LoginForm'
import JobsPreview     from '../components/JobsPreview'
import FeaturedContent from '../components/FeaturedContent'
import { Link } from 'react-router-dom'

export default function LandingPage() {
  return (
    <div style={styles.page}>

      <header style={styles.header}>
        <h1 style={styles.title}>JuniorTech 🚀</h1>
        <p style={styles.subtitle}>
          פלטפורמת חיפוש עבודה וניהול קריירה לג'וניורים
        </p>
      </header>

      <hr style={styles.divider} />

      <section style={styles.section}>
        <SectionTitle>סטטיסטיקות מערכת</SectionTitle>
        <StatsWidget />
      </section>

      <hr style={styles.divider} />

      <section style={styles.section}>
        <SectionTitle>כניסה למערכת</SectionTitle>
        <LoginForm />
        <p style={styles.registerHint}>
          עדיין לא רשום/ה?{' '}
          <Link to="/register" style={styles.registerLink}>הרשמה</Link>
        </p>
      </section>

      <hr style={styles.divider} />

      <section style={styles.section}>
        <SectionTitle>משרות אחרונות</SectionTitle>
        <JobsPreview />
      </section>

      <hr style={styles.divider} />

      <section style={styles.section}>
        <SectionTitle>תוכן מומלץ</SectionTitle>
        <FeaturedContent />
      </section>

    </div>
  )
}

function SectionTitle({ children }) {
  return <h2 style={styles.sectionTitle}>{children}</h2>
}

const styles = {
  page: {
    fontFamily: 'sans-serif',
    padding: '3rem 2rem',
    direction: 'rtl',
    maxWidth: '680px',
    margin: '0 auto',
  },
  header: { textAlign: 'center', marginBottom: '1rem' },
  title:  { fontSize: '2.5rem', marginBottom: '0.4rem' },
  subtitle: { fontSize: '1.1rem', color: '#555' },
  divider: { margin: '2rem 0', borderColor: '#e5e7eb' },
  section: { marginBottom: '0.5rem' },
  sectionTitle: {
    fontSize: '1.2rem',
    color: '#1e3a5f',
    marginBottom: '1rem',
    borderRight: '4px solid #2563eb',
    paddingRight: '0.6rem',
  },
  registerHint: {
    textAlign: 'center',
    marginTop: '1rem',
    fontSize: '0.95rem',
    color: '#555',
  },
  registerLink: {
    color: '#4f46e5',
    fontWeight: 'bold',
    textDecoration: 'none',
  },
}