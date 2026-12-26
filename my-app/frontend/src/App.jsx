/**
 * App.jsx  —  Landing / Login Screen (S1) & Router Shell
 *
 * This file is the top-level layout shell only.
 * Each section is owned by a separate developer in its own component file:
 *
 *   StatsWidget      → Developer #1   (src/components/StatsWidget.jsx)
 *   LoginBox         → Developers #2 & #3  (src/components/LoginBox.jsx)
 *   JobsPreview      → Developer #4   (src/components/JobsPreview.jsx)
 *   FeaturedContent  → Developer #5   (src/components/FeaturedContent.jsx)
 *
 * To add a new screen or route, extend the router here — do NOT move
 * business logic into this file.
 */

import React from 'react'
import { Routes, Route } from 'react-router-dom'
import StatsWidget             from './components/StatsWidget'
import LoginBox                from './components/LoginBox'
import JobsPreview             from './components/JobsPreview'
import FeaturedContent         from './components/FeaturedContent'
import ProtectedRoute          from './components/ProtectedRoute'
import RegisterPage            from './pages/RegisterPage'
import JuniorDashboard         from './pages/JuniorDashboard'
import ApplicationsTracker     from './pages/ApplicationsTracker'
import ContentManagerDashboard from './pages/ContentManagerDashboard'

export default function App() {
  return (
    <Routes>
      {/* ── S1: Landing page ───────────────────────────────────── */}
      <Route path="/" element={<S1Landing />} />

      {/* ── S2: Registration screen ────────────────────────────── */}
      <Route path="/register" element={<RegisterPage />} />

      {/* ── S3: Junior dashboard (protected) ───────────────────── */}
      <Route path="/dashboard" element={
        <ProtectedRoute role="junior">
          <JuniorDashboard />
        </ProtectedRoute>
      } />

      {/* ── Sprint 2: Applications tracker (protected) ──────────── */}
      <Route path="/tracker" element={
        <ProtectedRoute role="junior">
          <ApplicationsTracker />
        </ProtectedRoute>
      } />

      {/* ── S12: Content manager (protected) ───────────────────── */}
      <Route path="/content" element={
        <ProtectedRoute role="content_manager">
          <ContentManagerDashboard />
        </ProtectedRoute>
      } />
    </Routes>
  )
}

function S1Landing() {
  return (
    <div style={styles.page}>

      {/* ── Header ───────────────────────────────────────────── */}
      <header style={styles.header}>
        <h1 style={styles.title}>JuniorTech 🚀</h1>
        <p style={styles.subtitle}>
          פלטפורמת חיפוש עבודה וניהול קריירה לג'וניורים
        </p>
      </header>

      <hr style={styles.divider} />

      {/* ── Live stats (Dev #1) ───────────────────────────────── */}
      <section style={styles.section}>
        <SectionTitle>סטטיסטיקות מערכת</SectionTitle>
        <StatsWidget />
      </section>

      <hr style={styles.divider} />

      {/* ── Login / Register (Dev #2 & #3) ───────────────────── */}
      <section style={styles.section}>
        <SectionTitle>כניסה למערכת</SectionTitle>
        <LoginBox />
      </section>

      <hr style={styles.divider} />

      {/* ── Jobs preview (Dev #4) ────────────────────────────── */}
      <section style={styles.section}>
        <SectionTitle>משרות אחרונות</SectionTitle>
        <JobsPreview />
      </section>

      <hr style={styles.divider} />

      {/* ── Featured content (Dev #5) ─────────────────────────── */}
      <section style={styles.section}>
        <SectionTitle>תוכן מומלץ</SectionTitle>
        <FeaturedContent />
      </section>

    </div>
  )
}

/** Uniform section heading, RTL-aligned. */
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
  header: {
    textAlign: 'center',
    marginBottom: '1rem',
  },
  title: {
    fontSize: '2.5rem',
    marginBottom: '0.4rem',
  },
  subtitle: {
    fontSize: '1.1rem',
    color: '#555',
  },
  divider: {
    margin: '2rem 0',
    borderColor: '#e5e7eb',
  },
  section: {
    marginBottom: '0.5rem',
  },
  sectionTitle: {
    fontSize: '1.2rem',
    color: '#1e3a5f',
    marginBottom: '1rem',
    borderRight: '4px solid #2563eb',
    paddingRight: '0.6rem',
  },
}