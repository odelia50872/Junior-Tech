/**
 * FeaturedContent.jsx
 *
 * Owner: Developer #5
 * API:   GET /api/content/featured
 *
 * Currently a placeholder. Replace with implementation that fetches
 * and renders a recommended article or Meetup event for junior developers.
 *
 * Response shape expected from /api/content/featured:
 *   { id, type, title, url, description }
 */

import React from 'react'

export default function FeaturedContent() {
  return (
    <div style={styles.container}>
      <p style={styles.placeholder}>
        {/* TODO (Dev #5): fetch and render featured article/Meetup — GET /api/content/featured */}
        📰 כאן יופיע תוכן מומלץ — מאמר או מיטאפ
      </p>
    </div>
  )
}

const styles = {
  container: {
    border: '2px dashed #a7f3d0',
    borderRadius: '12px',
    padding: '2rem',
    textAlign: 'center',
    backgroundColor: '#f0fdf4',
  },
  placeholder: {
    color: '#059669',
    fontSize: '1rem',
    margin: 0,
  },
}
