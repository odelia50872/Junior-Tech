/**
 * InterviewFeedbackCard.jsx  —  Reusable structured feedback display (US 4.1.x)
 *
 * Renders the three sections of an InterviewFeedback object in Hebrew RTL:
 *   - נקודות חוזק   (strengths)
 *   - נקודות לשיפור (improvements)
 *   - נושאים מומלצים לחזרה (topics_to_review)
 *
 * Technical terms inside each item are mixed Hebrew/English; BiDi is handled
 * with dir="auto" on each list item so the paragraph direction resolves
 * against the item's own first strong character.
 *
 * Used in:
 *   - InterviewSimulatorPage (feedback summary state, S14)
 *   - ApplicationsTracker   (saved feedback view, S8/S9)
 *
 * @param {{
 *   feedback: {
 *     strengths: string[],
 *     improvements: string[],
 *     topics_to_review: string[]
 *   }
 * }} props
 */

import React from 'react'
import './InterviewFeedbackCard.css'

const SECTIONS = [
  {
    key:   'strengths',
    label: 'נקודות חוזק',
    icon:  '✅',
    className: 'feedback-section--strengths',
  },
  {
    key:   'improvements',
    label: 'נקודות לשיפור',
    icon:  '📈',
    className: 'feedback-section--improvements',
  },
  {
    key:   'topics_to_review',
    label: 'נושאים מומלצים לחזרה',
    icon:  '📚',
    className: 'feedback-section--topics',
  },
]

export default function InterviewFeedbackCard({ feedback }) {
  if (!feedback) return null

  return (
    <article className="feedback-card" dir="rtl" aria-label="משוב ראיון">
      {SECTIONS.map(({ key, label, icon, className }) => {
        const items = feedback[key]
        if (!items || items.length === 0) return null

        return (
          <section key={key} className={`feedback-section ${className}`}>
            <h3 className="feedback-section__heading">
              <span className="feedback-section__icon" aria-hidden="true">{icon}</span>
              {label}
            </h3>
            <ul className="feedback-section__list">
              {items.map((item, idx) => (
                <li key={idx} className="feedback-section__item" dir="auto">
                  {item}
                </li>
              ))}
            </ul>
          </section>
        )
      })}
    </article>
  )
}
