/**
 * ContentHubPage.jsx  —  US 5.1.1 Articles & Meetups browsing
 *
 * Two tabs: מאמרים | מפגשים
 * Articles tab: search + category filter + card grid + detail modal
 * Meetups tab:  search + upcoming toggle + card grid + link out
 *
 * Data: src/services/contentApi.js (USE_MOCK flag there)
 */

import React, { useEffect, useState, useCallback } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  getArticles,
  getMeetups,
  ARTICLE_CATEGORIES,
  formatArticleDate,
} from '../services/contentApi'
import './ContentHubPage.css'

const CATEGORY_COLOR = {
  'interviews': { bg: '#fef9c3', color: '#854d0e' },
  'career':     { bg: '#ede9fe', color: '#6b21a8' },
}

const DEFAULT_CATEGORY_STYLE = { bg: '#f3f4f6', color: '#374151' }

function categoryStyle(cat) {
  return CATEGORY_COLOR[cat] || DEFAULT_CATEGORY_STYLE
}

// ── Main page ────────────────────────────────────────────────────
export default function ContentHubPage() {
  const navigate = useNavigate()
  const [tab, setTab] = useState('articles')

  return (
    <div className="hub-page">
      <header className="hub-header">
        <div className="hub-header__top">
          <h1 className="hub-title">📚 מאמרים ומפגשים</h1>
          <button className="hub-back-btn" onClick={() => navigate('/dashboard')} type="button" aria-label="חזרה לדשבורד">
            ← חזרה לדשבורד
          </button>
        </div>
        <p className="hub-subtitle">תוכן מקצועי ואירועים לג'וניורים</p>
      </header>

      <hr className="hub-divider" />

      {/* Tabs */}
      <nav className="hub-tabs" role="tablist" aria-label="קטגוריות תוכן">
        <button
          className={`hub-tab ${tab === 'articles' ? 'hub-tab--active' : ''}`}
          onClick={() => setTab('articles')}
          type="button"
          role="tab"
          aria-selected={tab === 'articles'}
          aria-controls="hub-panel-articles"
          id="hub-tab-articles"
        >
          📝 מאמרים
        </button>
        <button
          className={`hub-tab ${tab === 'meetups' ? 'hub-tab--active' : ''}`}
          onClick={() => setTab('meetups')}
          type="button"
          role="tab"
          aria-selected={tab === 'meetups'}
          aria-controls="hub-panel-meetups"
          id="hub-tab-meetups"
        >
          📅 מפגשים
        </button>
      </nav>

      <div className="hub-content">
        <div
          id="hub-panel-articles"
          role="tabpanel"
          aria-labelledby="hub-tab-articles"
          hidden={tab !== 'articles'}
        >
          <ArticlesTab />
        </div>
        <div
          id="hub-panel-meetups"
          role="tabpanel"
          aria-labelledby="hub-tab-meetups"
          hidden={tab !== 'meetups'}
        >
          <MeetupsTab />
        </div>
      </div>
    </div>
  )
}

// ── Articles tab ─────────────────────────────────────────────────
function ArticlesTab() {
  const [articles, setArticles] = useState([])
  const [loading,  setLoading]  = useState(true)
  const [error,    setError]    = useState(null)
  const [search,   setSearch]   = useState('')
  const [category, setCategory] = useState('')
  const [selected, setSelected] = useState(null)   // article detail modal

  const load = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const data = await getArticles({ search, category })
      setArticles(data.articles)
    } catch (err) {
      setError(err.message || 'שגיאה בטעינת המאמרים')
    } finally {
      setLoading(false)
    }
  }, [search, category])

  useEffect(() => { load() }, [load])

  return (
    <div>
      {/* Filters */}
      <div className="hub-filters">
        <input
          className="hub-search"
          type="text"
          placeholder="🔍 חיפוש מאמרים..."
          value={search}
          onChange={e => setSearch(e.target.value)}
          aria-label="חיפוש מאמרים"
        />
        <select
          className="hub-select"
          value={category}
          onChange={e => setCategory(e.target.value)}
          aria-label="סינון לפי קטגוריה"
        >
          <option value="">כל הקטגוריות</option>
          {ARTICLE_CATEGORIES.map(c => (
            <option key={c} value={c}>{c}</option>
          ))}
        </select>
        {(search || category) && (
          <button className="hub-reset-btn" onClick={() => { setSearch(''); setCategory('') }} type="button">
            ✕ איפוס
          </button>
        )}
      </div>

      {/* Count */}
      {!loading && !error && (
        <p className="hub-count">
          {articles.length === 0 ? 'לא נמצאו מאמרים' : `${articles.length} מאמרים`}
        </p>
      )}

      <StateShell loading={loading} error={error} empty={articles.length === 0} onRetry={load} emptyMsg="לא נמצאו מאמרים התואמים את החיפוש">
        <div className="hub-grid">
          {articles.map(article => (
            <ArticleCard key={article.id} article={article} onOpen={setSelected} />
          ))}
        </div>
      </StateShell>

      {selected && (
        <ArticleModal article={selected} onClose={() => setSelected(null)} />
      )}
    </div>
  )
}

function ArticleCard({ article, onOpen }) {
  const style = categoryStyle(article.topic)
  return (
    <article className="hub-card" onClick={() => onOpen(article)} role="button" tabIndex={0}
      onKeyDown={e => e.key === 'Enter' && onOpen(article)}
      aria-label={`מאמר: ${article.title}`}>
      <div className="hub-card__top">
        <span className="hub-category-badge" style={{ background: style.bg, color: style.color }}>
          {article.topic || 'כללי'}
        </span>
        <span className="hub-card__date">{formatArticleDate(article.created_at)}</span>
      </div>
      <h3 className="hub-card__title" dir="auto">{article.title}</h3>
      <p className="hub-card__summary" dir="auto">{(article.body || '').slice(0, 100)}{(article.body || '').length > 100 ? '...' : ''}</p>
      <span className="hub-card__cta">← קרא עוד</span>
    </article>
  )
}

function ArticleModal({ article, onClose }) {
  const style = categoryStyle(article.topic)

  // Close on Escape
  React.useEffect(() => {
    function onKey(e) { if (e.key === 'Escape') onClose() }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [onClose])

  return (
    <div className="hub-modal-overlay" onClick={e => e.target === e.currentTarget && onClose()}>
      <div className="hub-modal" role="dialog" aria-modal="true" aria-labelledby="hub-modal-title">
        <div className="hub-modal__header">
          <span className="hub-category-badge" style={{ background: style.bg, color: style.color }}>
            {article.topic || 'כללי'}
          </span>
          <button className="hub-modal__close" onClick={onClose} aria-label="סגור חלון">✕</button>
        </div>
        <h2 className="hub-modal__title" id="hub-modal-title" dir="auto">{article.title}</h2>
        <p className="hub-modal__date">פורסם: {formatArticleDate(article.created_at)}</p>
        <div className="hub-modal__body" dir="auto">{article.body || 'אין תוכן זמין.'}</div>
      </div>
    </div>
  )
}

// ── Meetups tab ──────────────────────────────────────────────────
function MeetupsTab() {
  const [meetups,      setMeetups]      = useState([])
  const [loading,      setLoading]      = useState(true)
  const [error,        setError]        = useState(null)
  const [search,       setSearch]       = useState('')
  const [upcomingOnly, setUpcomingOnly] = useState(false)

  const load = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const data = await getMeetups({ search, upcomingOnly })
      setMeetups(data.meetups)
    } catch (err) {
      setError(err.message || 'שגיאה בטעינת המפגשים')
    } finally {
      setLoading(false)
    }
  }, [search, upcomingOnly])

  useEffect(() => { load() }, [load])

  return (
    <div>
      {/* Filters */}
      <div className="hub-filters">
        <input
          className="hub-search"
          type="text"
          placeholder="🔍 חיפוש מפגשים..."
          value={search}
          onChange={e => setSearch(e.target.value)}
          aria-label="חיפוש מפגשים"
        />
        <label className="hub-toggle-label">
          <input
            type="checkbox"
            checked={upcomingOnly}
            onChange={e => setUpcomingOnly(e.target.checked)}
          />
          <span>הצג רק עתידיים</span>
        </label>
        {(search) && (
          <button className="hub-reset-btn" onClick={() => setSearch('')} type="button">
            ✕ איפוס
          </button>
        )}
      </div>

      {/* Count */}
      {!loading && !error && (
        <p className="hub-count">
          {meetups.length === 0 ? 'לא נמצאו מפגשים' : `${meetups.length} מפגשים`}
        </p>
      )}

      <StateShell loading={loading} error={error} empty={meetups.length === 0} onRetry={load} emptyMsg="לא נמצאו מפגשים התואמים את החיפוש">
        <div className="hub-grid">
          {meetups.map(meetup => (
            <MeetupCard key={meetup.id} meetup={meetup} />
          ))}
        </div>
      </StateShell>
    </div>
  )
}

function MeetupCard({ meetup }) {
  return (
    <article className="hub-card hub-card--meetup" aria-label={`מפגש: ${meetup.title}`}>
      <div className="hub-card__top">
        <span className="hub-category-badge" style={{ background: '#dbeafe', color: '#1d4ed8' }}>
          {meetup.topic || 'meetup'}
        </span>
        <span className="hub-card__date">{formatArticleDate(meetup.created_at)}</span>
      </div>
      <h3 className="hub-card__title" dir="auto">{meetup.title}</h3>
      <p className="hub-card__summary" dir="auto">{meetup.body || ''}</p>
    </article>
  )
}

// ── Shared state shell ───────────────────────────────────────────
function StateShell({ loading, error, empty, onRetry, emptyMsg, children }) {
  if (loading) return <p className="hub-state-msg">טוען...</p>
  if (error)   return (
    <div className="hub-error-banner" role="alert">
      ❌ {error}
      <button className="hub-retry-btn" onClick={onRetry}>נסה שנית</button>
    </div>
  )
  if (empty)   return <p className="hub-state-msg">{emptyMsg}</p>
  return children
}
