import { useCallback, useEffect, useState } from 'react'
import { ShieldCheck } from 'lucide-react'
import { apiRequest } from '../../../services/api.js'
import WorkspaceNav from '../../../components/layout/WorkspaceNav.jsx'

export default function Dashboard({ user, onLogout }) {
  const [view, setView] = useState('flagged')
  const [attempts, setAttempts] = useState([])
  const [error, setError] = useState('')
  const [analytics, setAnalytics] = useState(null)
  const [selected, setSelected] = useState(null)
  const [eventType, setEventType] = useState('')
  const [reviewStatus, setReviewStatus] = useState('pending')
  const [startAfter, setStartAfter] = useState('')
  const [startBefore, setStartBefore] = useState('')
  const [examId, setExamId] = useState('')
  const [reviewDecision, setReviewDecision] = useState('Cleared')
  const [reviewNotes, setReviewNotes] = useState('')
  const [reviewMessage, setReviewMessage] = useState('')

  const loadAttempts = useCallback(async () => {
    setError('')
    const query = new URLSearchParams()
    if (eventType) query.set('event_type', eventType)
    if (reviewStatus && view === 'flagged') query.set('review_status', reviewStatus)
    if (examId) query.set('exam_id', examId)
    if (startAfter) query.set('start_after', `${startAfter}T00:00:00Z`)
    if (startBefore) query.set('start_before', `${startBefore}T23:59:59Z`)
    const suffix = query.size ? `?${query}` : ''
    const response = await apiRequest(`/api/v1/proctoring/${view}${suffix}`)
    if (!response.ok) throw new Error(`Unable to load ${view} attempts.`)
    setAttempts(await response.json())
  }, [eventType, examId, reviewStatus, startAfter, startBefore, view])

  useEffect(() => {
    Promise.resolve().then(loadAttempts).catch((requestError) => setError(requestError.message))
  }, [loadAttempts])
  useEffect(() => {
    apiRequest('/api/v1/proctoring/analytics')
      .then(async (response) => {
        if (!response.ok) throw new Error('Unable to load proctoring analytics.')
        setAnalytics(await response.json())
      })
      .catch((requestError) => setError(requestError.message))
  }, [])

  const openAttempt = async (attemptId) => {
    setError('')
    try {
      const response = await apiRequest(`/api/v1/proctoring/attempt/${attemptId}`)
      const data = await response.json()
      if (!response.ok) throw new Error(data.detail || 'Unable to load attempt details.')
      setSelected(data)
    } catch (requestError) {
      setError(requestError.message)
    }
  }

  const saveReview = async (event) => {
    event.preventDefault()
    if (!selected || !reviewNotes.trim()) return
    setError('')
    setReviewMessage('')
    try {
      const response = await apiRequest(`/api/v1/proctoring/review/${selected.attempt.id}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ review_decision: reviewDecision, reviewer_notes: reviewNotes }),
      })
      const data = await response.json()
      if (!response.ok) throw new Error(data.detail || 'Unable to save review.')
      setReviewMessage(`Review recorded: ${data.review_decision}`)
      setReviewNotes('')
      await openAttempt(selected.attempt.id)
      await loadAttempts()
      const analyticsResponse = await apiRequest('/api/v1/proctoring/analytics')
      if (analyticsResponse.ok) setAnalytics(await analyticsResponse.json())
    } catch (requestError) {
      setError(requestError.message)
    }
  }

  return (
    <main className="dashboard">
      <header className="dashboard-header">
        <div><span className="brand-mark">RP</span><strong>Recruiter Console · {user?.display_name || 'Recruiter'}</strong></div>
        <WorkspaceNav user={user} onLogout={onLogout} />
      </header>
      <div className="dashboard-content">
        {analytics && <div className="analytics-cards">
          <div><span>Total attempts</span><strong>{analytics.total_attempts}</strong></div>
          <div><span>Normal</span><strong>{analytics.normal_attempts}</strong></div>
          <div><span>Flagged · manual review</span><strong>{analytics.flagged_attempts}</strong></div>
          <div><span>Pending review</span><strong>{analytics.pending_manual_reviews}</strong></div>
          <div><span>Confirmed violations</span><strong>{analytics.confirmed_violations}</strong></div>
          <div><span>Normal avg / median</span><strong>{analytics.normal_score_distribution.average ?? '—'} / {analytics.normal_score_distribution.median ?? '—'}</strong></div>
          <div><span>Flagged avg / median</span><strong>{analytics.flagged_score_distribution.average ?? '—'} / {analytics.flagged_score_distribution.median ?? '—'}</strong></div>
        </div>}
        <div className="dashboard-title">
          <div>
            <span className="section-label">AI proctoring · every flag requires human judgment</span>
            <h1>{view === 'flagged' ? 'Flagged attempts' : 'Normal attempts'}</h1>
          </div>
        </div>
        {error && <div className="error-banner" role="alert">{error}</div>}
        <div className="proctor-filters">
          <label>Attempt group<select value={view} onChange={(event) => setView(event.target.value)}><option value="normal">Normal</option><option value="flagged">Flagged</option></select></label>
          {view === 'flagged' && <label>Review status<select value={reviewStatus} onChange={(event) => setReviewStatus(event.target.value)}><option value="">All statuses</option><option value="pending">Pending</option><option value="Cleared">Cleared</option><option value="Inconclusive">Inconclusive</option><option value="Confirmed Violation">Confirmed violation</option></select></label>}
          <label>Exam ID<input type="number" min="1" value={examId} onChange={(event) => setExamId(event.target.value)} placeholder="Any" /></label>
          <label>Event type<select value={eventType} onChange={(event) => setEventType(event.target.value)}><option value="">All events</option><option value="multiple_faces">Multiple faces</option><option value="no_face">No face</option><option value="detector_unsupported">Detector unsupported</option><option value="camera_detection_error">Camera technical error</option></select></label>
          <label>From<input type="date" value={startAfter} onChange={(event) => setStartAfter(event.target.value)} /></label>
          <label>To<input type="date" value={startBefore} onChange={(event) => setStartBefore(event.target.value)} /></label>
        </div>
        <div className="attempt-table">
          <div className="attempt-row attempt-head">
            <span>Candidate</span>
            <span>Exam</span>
            <span>Warnings</span>
            <span>Review</span>
            <span>Score</span>
          </div>
          {attempts.map((item) => (
            <button type="button" className="attempt-row attempt-row-button" key={item.attempt.id} onClick={() => openAttempt(item.attempt.id)}>
              <span><strong>{item.candidate_name}</strong><small>{item.candidate_email}</small></span>
              <span>{item.attempt.exam_id}</span>
              <span>{item.attempt.total_warnings}</span>
              <span><span className="status-pill">{item.attempt.review_status}</span></span>
              <span>{item.attempt.final_score ?? '—'}</span>
            </button>
          ))}
          {attempts.length === 0 && !error && <div className="empty-state">No attempts match this view.</div>}
        </div>
        {selected && <section className="attempt-detail">
          <button className="close-detail" type="button" onClick={() => setSelected(null)}>Close</button>
          <h2>{selected.candidate.candidate_name} · Exam {selected.attempt.exam_id}</h2>
          <p>{selected.candidate.email} · {selected.attempt.exam_status} · Score {selected.attempt.final_score ?? 'not submitted'} · {selected.attempt.total_warnings} warning(s)</p>
          {selected.events.map((event) => <article className="event-history-row" key={event.id}>
            <span>{new Date(event.event_timestamp).toLocaleString()}</span><strong>{event.event_type}</strong>
            <span>{event.technical_error ? `Technical issue: ${event.technical_error}` : event.event_description}</span>
            {event.confidence_score !== null && <small>Confidence {Math.round(event.confidence_score * 100)}%</small>}
          </article>)}
          <h3>Manual review audit</h3>
          {selected.reviews.map((review) => <article className="event-history-row" key={review.id}><strong>{review.review_decision}</strong><span>Reviewer {review.reviewer_id} · {new Date(review.reviewed_at).toLocaleString()}</span><p>{review.reviewer_notes}</p></article>)}
          {view === 'flagged' && <form className="review-form" onSubmit={saveReview}>
            <h3>Add reviewer decision</h3>
            <label>Decision<select value={reviewDecision} onChange={(event) => setReviewDecision(event.target.value)}><option>Cleared</option><option>Inconclusive</option><option>Confirmed Violation</option></select></label>
            <label>Reviewer notes<textarea required minLength="1" maxLength="5000" value={reviewNotes} onChange={(event) => setReviewNotes(event.target.value)} /></label>
            <button className="primary-button" type="submit">Save review decision</button>
            {reviewMessage && <span role="status">{reviewMessage}</span>}
          </form>}
        </section>}
        <p className="score-disclaimer"><ShieldCheck size={15} /> A flagged attempt is not a finding of misconduct. Scores are unchanged; group comparisons do not set hiring cutoffs.</p>
      </div>
    </main>
  )
}
