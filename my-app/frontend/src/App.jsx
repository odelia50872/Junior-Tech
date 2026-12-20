/**
 * App.jsx  —  Router shell
 *
 * Routes:
 *   /            → S1 Landing page
 *   /register    → S2 Registration screen
 *   /dashboard   → S3 Dashboard (post-login/register)
 */

import React from 'react'
import { Routes, Route } from 'react-router-dom'
import LandingPage   from './pages/LandingPage'
import RegisterPage  from './pages/RegisterPage'
import Dashboard     from './pages/Dashboard'

export default function App() {
  return (
    <Routes>
      <Route path="/"          element={<LandingPage />} />
      <Route path="/register"  element={<RegisterPage />} />
      <Route path="/dashboard" element={<Dashboard />} />
    </Routes>
  )
}