import React, { useEffect, useState } from 'react'

function App() {
  const [backendStatus, setBackendStatus] = useState('checking...')

  useEffect(() => {
    const apiUrl = import.meta.env.VITE_API_URL || 'http://localhost:8000'
    fetch(`${apiUrl}/health`)
      .then(res => res.json())
      .then(data => setBackendStatus(data.status))
      .catch(() => setBackendStatus('unreachable'))
  }, [])

  return (
    <div style={{ fontFamily: 'sans-serif', padding: '2rem', direction: 'rtl' }}>
      <h1>JuniorTech 🚀</h1>
      <p>פלטפורמת חיפוש עבודה לג'וניורים</p>
      <hr />
      <p>סטטוס Backend: <strong>{backendStatus}</strong></p>
    </div>
  )
}

export default App
