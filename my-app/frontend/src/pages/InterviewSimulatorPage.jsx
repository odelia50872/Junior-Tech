/**
 * InterviewSimulatorPage.jsx  —  AI Interview Simulator (S14 / US 4.1.1 & US 4.1.2)
 *
 * Route: /interview
 *
 * URL params:
 *   ?mode=tailored&applicationId=<uuid>  → tailored flow (from ApplicationsTracker)
 *   (no params)                          → general domain-selection flow
 *
 * Flow states (view):
 *   'mode-select'      Default when no query params. User picks domain.
 *   'loading-q'        API call in progress for question generation.
 *   'qa'               Active Q&A — 1-of-5 cards with textarea.
 *   'loading-fb'       API call in progress for feedback generation.
 *   'feedback'         Feedback summary (InterviewFeedbackCard).
 *   'error'            Recoverable error — answers preserved.
 *
 * Key design decisions
 * --------------------
 * • Tailored start: driven by an explicit "התחלת הראיון" button click,
 *   never auto-fired on mount, so React StrictMode double-invoke is safe.
 * • No answers are lost on 429 / 502: the error view keeps state intact
 *   and the retry button re-attempts with the same payload.
 * • MAX_ANSWER_CHARS (2000) sourced from the backend constant in
 *   interview_simulator.py — do not change without changing the backend.
 */

import React, { useCallback, useEffect, useRef, useState } from 'react'
import { useNavigate, useSearchParams, Link } from 'react-router-dom'
import {
  startTailoredInterview,
  startGeneralInterview,
  submitInterviewFeedback,
  InterviewApiError,
} from '../services/interviewsApi'
import InterviewFeedbackCard from '../components/InterviewFeedbackCard'
import './InterviewSimulatorPage.css'

// ── Constants ──────────────────────────────────────────────────────────────
const MAX_ANSWER_CHARS = 2000  // matches backend services/interview_simulator.py
const QUESTION_COUNT   = 5

const DOMAINS = [
  { value: 'Frontend',  label: 'Frontend',  icon: '🖥️' },
  { value: 'Backend',   label: 'Backend',   icon: '⚙️' },
  { value: 'QA',        label: 'QA',        icon: '🧪' },
  { value: 'Fullstack', label: 'Fullstack', icon: '🔗' },
]

const TYPE_LABELS = {
  technical:  'שאלה טכנית',
  behavioral: 'שאלה התנהגותית',
}

// ── Error message mapper ───────────────────────────────────────────────────

/**
 * @param {InterviewApiError} error
 * @param {'questions'|'feedback'} phase  — which API call failed
 * @returns {{ heading: string, body: string, canRetry: boolean }}
 */
function mapError(error, phase) {
  const retryMsg = error.retryAfter
    ? ` (ניתן לנסות שוב בעוד ${error.retryAfter} שניות)`
    : ''

  switch (error.status) {
    case 429:
      return {
        heading:  'יותר מדי בקשות',
        body:     `בוצעו יותר מדי בקשות בזמן קצר. אנא המתן/י ונסה/י שוב.${retryMsg}`,
        canRetry: true,
      }
    case 502:
      return {
        heading:  'שגיאה זמנית בשרת ה-AI',
        body:     'שגיאה זמנית בשרת ה-AI. אנא נסה/י שוב מאוחר יותר.',
        canRetry: true,
      }
    case null:
      return {
        heading:  'אין חיבור לשרת',
        body:     'לא ניתן להתחבר לשרת. בדוק/י את החיבור לאינטרנט ונסה/י שוב.',
        canRetry: true,
      }
    case 400:
      return {
        heading:  'לא ניתן להתחיל ראיון',
        body:     'סימולציית הראיון זמינה רק למועמדויות בסטטוס "הוזמן/ה לראיון". שנה/י את הסטטוס בטבלת המעקב.',
        canRetry: false,
      }
    case 403:
      return {
        heading:  'אין הרשאה',
        body:     'אין לך הרשאה לגשת למועמדות זו.',
        canRetry: false,
      }
    case 404:
      return {
        heading:  'מועמדות לא נמצאה',
        body:     'המועמדות לא נמצאה. ייתכן שנמחקה. חזור/י לטבלת המעקב.',
        canRetry: false,
      }
    case 401:
      return {
        heading:  'פג תוקף ההתחברות',
        body:     'נדרשת התחברות מחדש.',
        canRetry: false,
      }
    default:
      return {
        heading:  'שגיאה בלתי צפויה',
        body:     error.detail || 'אירעה שגיאה. אנא נסה/י שוב מאוחר יותר.',
        canRetry: true,
      }
  }
}

// ── Main component ─────────────────────────────────────────────────────────

export default function InterviewSimulatorPage() {
  const navigate       = useNavigate()
  const [params]       = useSearchParams()

  // URL-driven mode
  const urlMode          = params.get('mode')          // 'tailored' | null
  const urlApplicationId = params.get('applicationId') // UUID | null

  const isTailored = urlMode === 'tailored' && Boolean(urlApplicationId)

  // ── View state ───────────────────────────────────────────────
  // 'mode-select' | 'loading-q' | 'qa' | 'loading-fb' | 'feedback' | 'error'
  const [view, setView] = useState(isTailored ? 'loading-q' : 'mode-select')

  // ── Session data ─────────────────────────────────────────────
  const [selectedDomain, setSelectedDomain] = useState(null)
  const [questions,      setQuestions]      = useState([])
  const [answers,        setAnswers]        = useState(Array(QUESTION_COUNT).fill(''))
  const [currentQ,       setCurrentQ]       = useState(0)   // 0-based index
  const [jobTitle,       setJobTitle]       = useState(null)
  const [companyName,    setCompanyName]    = useState(null)
  const [feedbackData,   setFeedbackData]   = useState(null) // { feedback, saved }

  // ── Error state ──────────────────────────────────────────────
  const [errorInfo,   setErrorInfo]   = useState(null)  // { heading, body, canRetry }
  const [errorPhase,  setErrorPhase]  = useState(null)  // 'questions' | 'feedback'

  // ── Guard against double API calls (tailored mode + StrictMode) ──────────
  const tailoredStarted = useRef(false)

  // ── Auto-start tailored session on mount ─────────────────────
  useEffect(() => {
    if (!isTailored) return
    if (tailoredStarted.current) return
    tailoredStarted.current = true
    fetchTailoredQuestions()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  // ── Handle expired session ────────────────────────────────────
  useEffect(() => {
    if (errorInfo && errorPhase && mapError({ status: 401 }, errorPhase).heading === errorInfo.heading) {
      localStorage.removeItem('jt_token')
      localStorage.removeItem('jt_user')
      navigate('/')
    }
  }, [errorInfo, errorPhase, navigate])

  // ── Confirm before leaving mid-session ───────────────────────
  useEffect(() => {
    const hasAnswers = answers.some(a => a.trim())
    if (!hasAnswers || view === 'feedback') return

    const handler = (e) => {
      e.preventDefault()
      e.returnValue = ''
    }
    window.addEventListener('beforeunload', handler)
    return () => window.removeEventListener('beforeunload', handler)
  }, [answers, view])

  // ── API: fetch tailored questions ─────────────────────────────
  async function fetchTailoredQuestions() {
    setView('loading-q')
    setErrorInfo(null)
    try {
      const data = await startTailoredInterview(urlApplicationId)
      setQuestions(data.questions)
      setAnswers(Array(QUESTION_COUNT).fill(''))
      setCurrentQ(0)
      setJobTitle(data.job_title || null)
      setCompanyName(data.company_name || null)
      setView('qa')
    } catch (err) {
      const info = mapError(err, 'questions')
      setErrorInfo(info)
      setErrorPhase('questions')
      if (err.status === 401) {
        localStorage.removeItem('jt_token')
        localStorage.removeItem('jt_user')
        navigate('/')
      }
      setView('error')
    }
  }

  // ── API: fetch general questions ──────────────────────────────
  async function fetchGeneralQuestions(domain) {
    setView('loading-q')
    setErrorInfo(null)
    try {
      const data = await startGeneralInterview(domain)
      setQuestions(data.questions)
      setAnswers(Array(QUESTION_COUNT).fill(''))
      setCurrentQ(0)
      setView('qa')
    } catch (err) {
      const info = mapError(err, 'questions')
      setErrorInfo(info)
      setErrorPhase('questions')
      if (err.status === 401) {
        localStorage.removeItem('jt_token')
        localStorage.removeItem('jt_user')
        navigate('/')
      }
      setView('error')
    }
  }

  // ── API: submit feedback ──────────────────────────────────────
  async function fetchFeedback(currentAnswers) {
    setView('loading-fb')
    setErrorInfo(null)
    try {
      const payload = {
        mode:      isTailored ? 'tailored' : 'general',
        questions: questions.map(q => ({ id: q.id, text: q.text, type: q.type })),
        answers:   currentAnswers,
      }
      if (isTailored) {
        payload.application_id = urlApplicationId
        if (jobTitle) payload.job_title = jobTitle
      } else {
        payload.domain = selectedDomain
      }

      const data = await submitInterviewFeedback(payload)
      setFeedbackData({ feedback: data.feedback, saved: data.saved })
      setView('feedback')
    } catch (err) {
      const info = mapError(err, 'feedback')
      setErrorInfo(info)
      setErrorPhase('feedback')
      if (err.status === 401) {
        localStorage.removeItem('jt_token')
        localStorage.removeItem('jt_user')
        navigate('/')
      }
      // Preserve answers — go back to qa view on retryable errors, error view otherwise
      setView('error')
    }
  }

  // ── Handler: domain card selection + start ────────────────────
  function handleDomainStart() {
    if (!selectedDomain) return
    fetchGeneralQuestions(selectedDomain)
  }

  // ── Handler: answer change ────────────────────────────────────
  function handleAnswerChange(value) {
    if (value.length > MAX_ANSWER_CHARS) return
    setAnswers(prev => {
      const next = [...prev]
      next[currentQ] = value
      return next
    })
  }

  // ── Handler: next / previous question ────────────────────────
  function handleNext() {
    if (currentQ < QUESTION_COUNT - 1) {
      setCurrentQ(c => c + 1)
    }
  }

  function handlePrev() {
    if (currentQ > 0) {
      setCurrentQ(c => c - 1)
    }
  }

  // ── Handler: submit all answers ───────────────────────────────
  function handleSubmitAll() {
    fetchFeedback(answers)
  }

  // ── Handler: retry ────────────────────────────────────────────
  function handleRetry() {
    if (errorPhase === 'questions') {
      if (isTailored) {
        tailoredStarted.current = false
        fetchTailoredQuestions()
      } else {
        fetchGeneralQuestions(selectedDomain)
      }
    } else if (errorPhase === 'feedback') {
      fetchFeedback(answers)
    }
  }

  // ── Handler: exit mid-session ────────────────────────────────
  function handleExit() {
    const hasAnswers = answers.some(a => a.trim())
    if (hasAnswers) {
      if (!window.confirm('יציאה מהסימולציה תמחק את כל התשובות שהזנת. להמשיך?')) return
    }
    navigate(-1)
  }

  // ── Handler: start new session ────────────────────────────────
  function handleNewSession() {
    setSelectedDomain(null)
    setQuestions([])
    setAnswers(Array(QUESTION_COUNT).fill(''))
    setCurrentQ(0)
    setJobTitle(null)
    setCompanyName(null)
    setFeedbackData(null)
    setErrorInfo(null)
    tailoredStarted.current = false
    setView(isTailored ? 'loading-q' : 'mode-select')
    if (isTailored) {
      tailoredStarted.current = true
      fetchTailoredQuestions()
    }
  }

  // ── Render ────────────────────────────────────────────────────
  return (
    <div className="interview-page">
      <PageHeader onLogout={() => { localStorage.removeItem('jt_token'); localStorage.removeItem('jt_user'); window.location.href = '/' }} />
      <hr className="interview-divider" />

      {view === 'mode-select'  && <ModeSelectView  selectedDomain={selectedDomain} onSelectDomain={setSelectedDomain} onStart={handleDomainStart} />}
      {view === 'loading-q'   && <LoadingQView isTailored={isTailored} />}
      {view === 'qa'          && (
        <QAView
          questions={questions}
          answers={answers}
          currentQ={currentQ}
          isTailored={isTailored}
          jobTitle={jobTitle}
          companyName={companyName}
          selectedDomain={selectedDomain}
          onAnswerChange={handleAnswerChange}
          onNext={handleNext}
          onPrev={handlePrev}
          onSubmitAll={handleSubmitAll}
          onExit={handleExit}
        />
      )}
      {view === 'loading-fb'  && <LoadingFeedbackView />}
      {view === 'feedback'    && (
        <FeedbackView
          feedbackData={feedbackData}
          isTailored={isTailored}
          jobTitle={jobTitle}
          companyName={companyName}
          selectedDomain={selectedDomain}
          onNewSession={handleNewSession}
          onGoTracker={() => navigate('/tracker')}
          onGoDashboard={() => navigate('/dashboard')}
        />
      )}
      {view === 'error'       && (
        <ErrorView
          errorInfo={errorInfo}
          errorPhase={errorPhase}
          isTailored={isTailored}
          onRetry={handleRetry}
        />
      )}
    </div>
  )
}

// ── Sub-views ──────────────────────────────────────────────────────────────

function PageHeader({ onLogout }) {
  return (
    <header className="interview-header">
      <h1 className="interview-logo">JuniorTech 🚀</h1>
      <button className="logout-btn" onClick={onLogout}>התנתקות</button>
    </header>
  )
}

// ── Mode Selection ─────────────────────────────────────────────────────────

function ModeSelectView({ selectedDomain, onSelectDomain, onStart }) {
  return (
    <main className="interview-main">
      <div className="interview-section-heading-block">
        <h2 className="interview-page-title">🎤 סימולציית ראיון AI</h2>
        <p className="interview-page-subtitle">תרגול ראיון לפי תחום</p>
      </div>

      <section className="interview-domain-section" aria-label="בחירת תחום">
        <h3 className="interview-label">בחר/י תחום לתרגול</h3>
        <div className="interview-domain-grid" role="listbox" aria-label="תחומים">
          {DOMAINS.map(d => (
            <button
              key={d.value}
              role="option"
              aria-selected={selectedDomain === d.value}
              className={
                'interview-domain-card' +
                (selectedDomain === d.value ? ' interview-domain-card--selected' : '')
              }
              onClick={() => onSelectDomain(d.value)}
              onKeyDown={e => e.key === 'Enter' && onSelectDomain(d.value)}
            >
              <span className="interview-domain-icon" aria-hidden="true">{d.icon}</span>
              <span className="interview-domain-label">{d.label}</span>
            </button>
          ))}
        </div>

        <button
          className="interview-primary-btn"
          disabled={!selectedDomain}
          onClick={onStart}
          aria-disabled={!selectedDomain}
        >
          התחלת התרגול
        </button>
      </section>

      <p className="interview-tailored-note">
        💡 לראיון מותאם אישית למשרה ספציפית, שנה/י את סטטוס המועמדות ל"הוזמן/ה לראיון" ב
        <Link to="/tracker" className="interview-link"> טבלת המעקב</Link>
        {' '}ולחץ/י על "התכונן/י לראיון".
      </p>
    </main>
  )
}

// ── Loading Questions ──────────────────────────────────────────────────────

function LoadingQView({ isTailored }) {
  return (
    <main className="interview-main interview-centered" aria-live="polite">
      <span className="interview-spinner" aria-hidden="true" />
      <p className="interview-loading-msg">מכינים עבורך {QUESTION_COUNT} שאלות...</p>
      {isTailored && (
        <p className="interview-loading-sub">מנתחים את פרטי המשרה כדי להתאים שאלות רלוונטיות</p>
      )}
    </main>
  )
}

// ── Loading Feedback ───────────────────────────────────────────────────────

function LoadingFeedbackView() {
  return (
    <main className="interview-main interview-centered" aria-live="polite">
      <span className="interview-spinner" aria-hidden="true" />
      <p className="interview-loading-msg">מנתחים את התשובות ומכינים משוב מסכם...</p>
      <p className="interview-loading-sub">זה עשוי לקחת כמה שניות</p>
    </main>
  )
}

// ── Q&A View ───────────────────────────────────────────────────────────────

function QAView({
  questions, answers, currentQ,
  isTailored, jobTitle, companyName, selectedDomain,
  onAnswerChange, onNext, onPrev, onSubmitAll, onExit,
}) {
  const question       = questions[currentQ]
  const currentAnswer  = answers[currentQ] || ''
  const isLast         = currentQ === QUESTION_COUNT - 1
  const isFirst        = currentQ === 0
  const answerTrimmed  = currentAnswer.trim()
  const canAdvance     = answerTrimmed.length > 0
  const progressPct    = ((currentQ + 1) / QUESTION_COUNT) * 100

  // Context label
  const contextLabel = isTailored
    ? [jobTitle, companyName].filter(Boolean).join(' · ')
    : selectedDomain

  const modeBadge = isTailored ? 'ראיון מותאם אישית' : 'תרגול כללי'

  return (
    <main className="interview-main">
      {/* Context header */}
      <div className="qa-context-header">
        <div className="qa-context-info">
          {contextLabel && (
            <span className="qa-context-label" dir="auto">{contextLabel}</span>
          )}
          <span className="qa-mode-badge">{modeBadge}</span>
        </div>
        <button
          className="interview-exit-btn"
          onClick={onExit}
          aria-label="יציאה מהסימולציה"
        >
          ✕ יציאה
        </button>
      </div>

      {/* Progress */}
      <div className="qa-progress-block" aria-label={`שאלה ${currentQ + 1} מתוך ${QUESTION_COUNT}`}>
        <div className="qa-progress-bar" role="progressbar" aria-valuenow={currentQ + 1} aria-valuemin={1} aria-valuemax={QUESTION_COUNT}>
          <div className="qa-progress-fill" style={{ width: `${progressPct}%` }} />
        </div>
        <span className="qa-progress-text">שאלה {currentQ + 1} מתוך {QUESTION_COUNT}</span>
      </div>

      {/* Question card */}
      {question && (
        <article className="qa-question-card" aria-live="polite">
          <span className={`qa-type-badge qa-type-badge--${question.type}`}>
            {TYPE_LABELS[question.type] || question.type}
          </span>
          <p className="qa-question-text" dir="auto">{question.text}</p>
        </article>
      )}

      {/* Answer textarea */}
      <div className="qa-answer-block">
        <label className="qa-answer-label" htmlFor="qa-answer-input">
          התשובה שלך
        </label>
        <textarea
          id="qa-answer-input"
          className="qa-answer-textarea"
          rows={6}
          value={currentAnswer}
          onChange={e => onAnswerChange(e.target.value)}
          placeholder="הקלד/י את תשובתך כאן..."
          maxLength={MAX_ANSWER_CHARS}
          aria-describedby="qa-char-counter"
        />
        <span
          id="qa-char-counter"
          className={'qa-char-counter' + (currentAnswer.length >= MAX_ANSWER_CHARS ? ' qa-char-counter--limit' : '')}
          aria-live="polite"
        >
          {currentAnswer.length} / {MAX_ANSWER_CHARS}
        </span>
      </div>

      {/* Navigation */}
      <div className="qa-nav">
        {!isFirst && (
          <button
            className="interview-secondary-btn"
            onClick={onPrev}
          >
            ← שאלה קודמת
          </button>
        )}

        {!isLast ? (
          <button
            className="interview-primary-btn"
            onClick={onNext}
            disabled={!canAdvance}
            aria-disabled={!canAdvance}
          >
            לשאלה הבאה →
          </button>
        ) : (
          <button
            className="interview-primary-btn interview-primary-btn--finish"
            onClick={onSubmitAll}
            disabled={!canAdvance}
            aria-disabled={!canAdvance}
          >
            סיום וקבלת משוב ✓
          </button>
        )}
      </div>
    </main>
  )
}

// ── Feedback View ──────────────────────────────────────────────────────────

function FeedbackView({
  feedbackData, isTailored, jobTitle, companyName, selectedDomain,
  onNewSession, onGoTracker, onGoDashboard,
}) {
  const { feedback, saved } = feedbackData

  const contextLabel = isTailored
    ? [jobTitle, companyName].filter(Boolean).join(' · ')
    : selectedDomain

  return (
    <main className="interview-main">
      <div className="interview-section-heading-block">
        <h2 className="interview-page-title">משוב הסימולציה 🎯</h2>
        {contextLabel && <p className="interview-page-subtitle" dir="auto">{contextLabel}</p>}
      </div>

      {/* Saved/unsaved banner */}
      <div
        className={'interview-save-banner ' + (saved ? 'interview-save-banner--saved' : 'interview-save-banner--unsaved')}
        role="status"
        aria-live="polite"
      >
        {saved
          ? '✅ המשוב נשמר במועמדות שלך'
          : 'ℹ️ תרגול כללי — המשוב אינו נשמר'
        }
      </div>

      {/* Feedback sections */}
      <InterviewFeedbackCard feedback={feedback} />

      {/* Action buttons */}
      <div className="interview-feedback-actions">
        <button className="interview-secondary-btn" onClick={onGoDashboard}>
          חזרה לדשבורד
        </button>
        {saved && (
          <button className="interview-secondary-btn" onClick={onGoTracker}>
            לטבלת המעקב
          </button>
        )}
        <button className="interview-primary-btn" onClick={onNewSession}>
          סימולציה חדשה
        </button>
      </div>
    </main>
  )
}

// ── Error View ─────────────────────────────────────────────────────────────

function ErrorView({ errorInfo, errorPhase, isTailored, onRetry }) {
  if (!errorInfo) return null

  return (
    <main className="interview-main" role="alert" aria-live="assertive">
      <div className="interview-error-box">
        <h2 className="interview-error-heading">⚠️ {errorInfo.heading}</h2>
        <p className="interview-error-body">{errorInfo.body}</p>

        <div className="interview-error-actions">
          {errorInfo.canRetry && (
            <button className="interview-primary-btn" onClick={onRetry}>
              נסה/י שוב
            </button>
          )}
          <Link to="/tracker" className="interview-secondary-btn interview-secondary-btn--link">
            לטבלת המעקב
          </Link>
          <Link to="/dashboard" className="interview-secondary-btn interview-secondary-btn--link">
            לדשבורד
          </Link>
        </div>
      </div>
    </main>
  )
}
