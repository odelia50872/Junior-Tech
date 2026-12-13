import { useEffect, useState } from 'react'
import LoginForm from './components/LoginForm'

function App() {
  const [backendStatus, setBackendStatus] = useState('בודק...')

  useEffect(() => {
    const apiUrl = import.meta.env.VITE_API_URL || 'http://localhost:8000'
    fetch(`${apiUrl}/health`)
      .then(res => res.json())
      .then(data => setBackendStatus(data.status === 'ok' ? '✅ מחובר' : '⚠️ ' + data.status))
      .catch(() => setBackendStatus('❌ לא זמין'))
  }, [])

  return (
    <div style={{ fontFamily: 'sans-serif', padding: '2rem', direction: 'rtl', background: '#f5f5f5', minHeight: '100vh' }}>
      <h1>JuniorTech 🚀</h1>
      <p>פלטפורמת חיפוש עבודה לג'וניורים</p>
      <p style={{ fontSize: '0.85rem', color: '#666' }}>סטטוס שרת: <strong>{backendStatus}</strong></p>

      <hr style={{ margin: '1.5rem 0' }} />

      <LoginForm />
    </div>
  )
}

export default App
