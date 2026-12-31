/**
 * AdminModal.jsx  —  Reusable Add/Edit modal for admin tables (US 5.2.1)
 *
 * Props:
 *   title       string               — modal heading
 *   fields      FieldDef[]           — form field definitions (see below)
 *   initialData object               — pre-filled values for edit mode (empty obj for add)
 *   onSave      (data) => Promise    — called with form data on submit
 *   onClose     () => void
 *
 * FieldDef shape:
 *   { key: string, label: string, type: 'text'|'textarea'|'select'|'checkbox'|'datetime-local', options?: string[], required?: bool }
 */

import React, { useState, useEffect } from 'react'
import './AdminModal.css'

export default function AdminModal({ title, fields, initialData = {}, onSave, onClose }) {
  const [form,    setForm]    = useState(() => {
    const init = {}
    fields.forEach(f => {
      init[f.key] = initialData[f.key] ?? (f.type === 'checkbox' ? false : '')
    })
    return init
  })
  const [errors,  setErrors]  = useState({})
  const [saving,  setSaving]  = useState(false)
  const [apiError, setApiError] = useState('')

  // Close on Escape
  useEffect(() => {
    function onKey(e) { if (e.key === 'Escape') onClose() }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [onClose])

  function handleChange(key, value) {
    setForm(prev => ({ ...prev, [key]: value }))
    setErrors(prev => ({ ...prev, [key]: '' }))
  }

  function validate() {
    const errs = {}
    fields.forEach(f => {
      if (f.required && !form[f.key] && form[f.key] !== false) {
        errs[f.key] = `${f.label} הוא שדה חובה`
      }
    })
    return errs
  }

  async function handleSubmit(e) {
    e.preventDefault()
    setApiError('')
    const errs = validate()
    if (Object.keys(errs).length) { setErrors(errs); return }
    setSaving(true)
    try {
      await onSave(form)
    } catch (err) {
      setApiError(err.message || 'שגיאה בשמירה, נסה שנית')
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="admin-modal-overlay" onClick={e => e.target === e.currentTarget && onClose()}>
      <div className="admin-modal" role="dialog" aria-modal="true" aria-labelledby="admin-modal-title">

        <div className="admin-modal__header">
          <h2 className="admin-modal__title" id="admin-modal-title">{title}</h2>
          <button className="admin-modal__close" onClick={onClose} type="button" aria-label="סגור חלון">✕</button>
        </div>

        {apiError && (
          <div className="admin-modal__error" role="alert">❌ {apiError}</div>
        )}

        <form onSubmit={handleSubmit} noValidate>
          <div className="admin-modal__body">
            {fields.map(f => (
              <div key={f.key} className="admin-modal__field">
                {f.type !== 'checkbox' && (
                  <label className="admin-modal__label">
                    {f.label}{f.required && <span className="admin-modal__req"> *</span>}
                  </label>
                )}

                {f.type === 'textarea' && (
                  <textarea
                    className={`admin-modal__input admin-modal__textarea${errors[f.key] ? ' admin-modal__input--err' : ''}`}
                    value={form[f.key]}
                    onChange={e => handleChange(f.key, e.target.value)}
                    rows={3}
                    placeholder={f.placeholder || ''}
                  />
                )}

                {f.type === 'select' && (
                  <select
                    className={`admin-modal__input${errors[f.key] ? ' admin-modal__input--err' : ''}`}
                    value={form[f.key]}
                    onChange={e => handleChange(f.key, e.target.value)}
                  >
                    <option value="">בחר...</option>
                    {f.options.map(opt => (
                      <option key={opt} value={opt}>{opt}</option>
                    ))}
                  </select>
                )}

                {f.type === 'checkbox' && (
                  <label className="admin-modal__checkbox-row">
                    <input
                      type="checkbox"
                      checked={!!form[f.key]}
                      onChange={e => handleChange(f.key, e.target.checked)}
                    />
                    <span>{f.label}</span>
                  </label>
                )}

                {(f.type === 'text' || f.type === 'datetime-local') && (
                  <input
                    type={f.type}
                    className={`admin-modal__input${errors[f.key] ? ' admin-modal__input--err' : ''}`}
                    value={form[f.key]}
                    onChange={e => handleChange(f.key, e.target.value)}
                    placeholder={f.placeholder || ''}
                  />
                )}

                {errors[f.key] && (
                  <span className="admin-modal__field-err">{errors[f.key]}</span>
                )}
              </div>
            ))}
          </div>

          <div className="admin-modal__footer">
            <button type="button" className="admin-modal__btn-cancel" onClick={onClose}>ביטול</button>
            <button type="submit" className="admin-modal__btn-save" disabled={saving}>
              {saving ? 'שומר...' : 'שמור'}
            </button>
          </div>
        </form>

      </div>
    </div>
  )
}
