/**
 * App.jsx  —  Router Shell
 *
 * / (AuthPage)  — login / register tabs (replaces the old mixed S1Landing)
 *
 * Original S1Landing sections (StatsWidget, JobsPreview, FeaturedContent)
 * are preserved as components and can be restored or moved to other routes.
 * We do NOT delete them — teammates own those files.
 *
 * To add a new screen or route, extend the router here — do NOT move
 * business logic into this file.
 */

import React, { useState } from 'react'
import { Routes, Route } from 'react-router-dom'
import LoginForm               from './components/LoginForm'
import RegisterForm            from './components/RegisterForm'
import ProtectedRoute          from './components/ProtectedRoute'
import RegisterPage            from './pages/RegisterPage'
import JuniorDashboard         from './pages/JuniorDashboard'
import ApplicationsTracker     from './pages/ApplicationsTracker'
import ContentManagerDashboard from './pages/ContentManagerDashboard'
import JobsBoardPage           from './pages/JobsBoardPage'
import ProfilePage             from './pages/ProfilePage'
import AdminDashboard          from './pages/AdminDashboard'
import AdminRoute              from './components/AdminRoute'
import ContentHubPage          from './pages/ContentHubPage'
import JobSummarizerPage       from './pages/JobSummarizerPage'
import JobDetailsPage          from './pages/JobDetailsPage'
import InterviewSimulatorPage  from './pages/InterviewSimulatorPage'

export default function App() {
  return (
    <Routes>
      {/* ── Auth entry point ───────────────────────────────────── */}
      <Route path="/" element={<AuthPage />} />

      {/* ── S2: Registration (direct URL still works) ──────────── */}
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

      {/* ── US 2.1.1: Jobs board (protected) ───────────────────── */}
      <Route path="/jobs" element={
        <ProtectedRoute role="junior">
          <JobsBoardPage />
        </ProtectedRoute>
      } />

      {/* ── S6: Job details (protected — junior + content manager) ─ */}
      <Route path="/jobs/:jobId" element={
        <ProtectedRoute>
          <JobDetailsPage />
        </ProtectedRoute>
      } />

      {/* ── US 1.2.1: Profile & preferences (protected) ────────── */}
      <Route path="/profile" element={
        <ProtectedRoute role="junior">
          <ProfilePage />
        </ProtectedRoute>
      } />

      {/* ── US 5.2.1: Admin dashboard (content_manager / admin) ── */}
      <Route path="/admin" element={
        <AdminRoute>
          <AdminDashboard />
        </AdminRoute>
      } />

      {/* ── US 5.1.1: Content hub — articles & meetups ──────────── */}
      <Route path="/hub" element={
        <ProtectedRoute role="junior">
          <ContentHubPage />
        </ProtectedRoute>
      } />

      {/* ── US 2.2.1: AI job summarization (protected) ──────────── */}
      <Route path="/summarize" element={
        <ProtectedRoute role="junior">
          <JobSummarizerPage />
        </ProtectedRoute>
      } />

      {/* ── US 4.1.1 / US 4.1.2: AI Interview Simulator (protected) ── */}
      <Route path="/interview" element={
        <ProtectedRoute role="junior">
          <InterviewSimulatorPage />
        </ProtectedRoute>
      } />
    </Routes>
  )
}

/**
 * AuthPage — clean entry screen with Login / Register tabs.
 * Replaces the old S1Landing for the / route.
 */
function AuthPage() {
  const [tab, setTab] = useState('login')

  return (
    <div style={authStyles.page}>
      <header style={authStyles.header}>
        <h1 style={authStyles.logo}>JuniorTech 🚀</h1>
        <p style={authStyles.tagline}>פלטפורמת חיפוש עבודה וניהול קריירה לג'וניורים</p>
      </header>

      {/* ── Tab switcher ─────────────────────────────────────── */}
      <div style={authStyles.tabs}>
        <button
          style={{ ...authStyles.tab, ...(tab === 'login'    ? authStyles.tabActive : {}) }}
          onClick={() => setTab('login')}
        >
          כניסה
        </button>
        <button
          style={{ ...authStyles.tab, ...(tab === 'register' ? authStyles.tabActive : {}) }}
          onClick={() => setTab('register')}
        >
          הרשמה
        </button>
      </div>

      {/* ── Form panel ───────────────────────────────────────── */}
      <div style={authStyles.card}>
        {tab === 'login'
          ? <LoginForm />
          : <RegisterForm />
        }
      </div>
    </div>
  )
}

const authStyles = {
  page: {
    fontFamily: 'sans-serif',
    direction: 'rtl',
    minHeight: '100vh',
    background: '#f8fafc',
    display: 'flex',
    flexDirection: 'column',
    alignItems: 'center',
    justifyContent: 'center',
    padding: '2rem',
  },
  header: {
    textAlign: 'center',
    marginBottom: '1.5rem',
  },
  logo: {
    fontSize: '2.2rem',
    color: '#1e3a5f',
    margin: '0 0 0.3rem',
  },
  tagline: {
    fontSize: '1rem',
    color: '#6b7280',
    margin: 0,
  },
  tabs: {
    display: 'flex',
    gap: '0',
    marginBottom: '0',
    background: '#e5e7eb',
    borderRadius: '10px 10px 0 0',
    padding: '4px',
    width: '100%',
    maxWidth: '420px',
    boxSizing: 'border-box',
  },
  tab: {
    flex: 1,
    padding: '0.55rem 0',
    border: 'none',
    background: 'transparent',
    borderRadius: '7px',
    fontSize: '0.95rem',
    fontWeight: '600',
    color: '#6b7280',
    cursor: 'pointer',
    transition: 'background 0.15s ease, color 0.15s ease',
  },
  tabActive: {
    background: '#ffffff',
    color: '#1e3a5f',
    boxShadow: '0 1px 4px rgba(0,0,0,0.08)',
  },
  card: {
    background: '#ffffff',
    borderRadius: '0 0 12px 12px',
    padding: '1.75rem 2rem',
    width: '100%',
    maxWidth: '420px',
    boxSizing: 'border-box',
    boxShadow: '0 4px 16px rgba(0,0,0,0.08)',
  },
}