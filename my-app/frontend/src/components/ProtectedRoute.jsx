/**
 * ProtectedRoute.jsx
 *
 * Wraps a route and redirects to / if the user is not logged in
 * or does not have the required role.
 *
 * Usage:
 *   <ProtectedRoute role="junior">
 *     <JuniorDashboard />
 *   </ProtectedRoute>
 *
 *   <ProtectedRoute role="content_manager">
 *     <ContentManagerDashboard />
 *   </ProtectedRoute>
 */

import React from 'react'
import { Navigate } from 'react-router-dom'

export default function ProtectedRoute({ role, children }) {
  const token = localStorage.getItem('jt_token')
  const user  = JSON.parse(localStorage.getItem('jt_user') || 'null')

  // Not logged in → back to landing page
  if (!token || !user) {
    return <Navigate to="/" replace />
  }

  // Wrong role → back to landing page
  if (role && user.role !== role) {
    return <Navigate to="/" replace />
  }

  return children
}
