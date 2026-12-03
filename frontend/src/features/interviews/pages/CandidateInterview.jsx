import { useEffect, useState } from 'react'
import { apiRequest } from '../../../services/api.js'

export default function CandidateInterview({ token }) {
  const [interview, setInterview] = useState(null)
  const [answers, setAnswers] = useState({})
  const [saved, setSaved] = useState({})
  const [error, setError] = useState('')
  const [busyQuestion, setBusyQuestion] = useState(null)
  const [submitted, setSubmitted] = useState(false)

  useEffect(() => {
    apiRequest(`/api/v1/interviews/invitation/${token}`)
      .then(async (response) => {
        const data = await response.json()
        if (!response.ok) throw new Error(data.detail || 'This invitation is not available.')
        setInterview(data)
        const priorAnswers = {}
        const savedIds = {}
        data.questions.forEach((question) => {
          priorAnswers[question.id] = question.answer_text || ''
          if (question.answer_text) savedIds[question.id] = question
        })
        setAnswers(priorAnswers)
        setSaved(savedIds)
        setSubmitted(data.status === 'completed')
      })
      .catch((requestError) => setError(requestError.message))
  }, [token])

  const saveAnswer = async (question) => {
    setError('')
    setBusyQuestion(question.id)
    try {
      const response = await apiRequest(`/api/v1/interviews/invitation/${token}/answers/${question.id}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ answer_text: answers[question.id] || '' }),
      })
      const data = await response.json()
      if (!response.ok) throw new Error(data.detail || 'Unable to save this response.')
      setSaved((current) => ({ ...current, [question.id]: data }))
    } catch (requestError) {
      setError(requestError.message)
    } finally {
      setBusyQuestion(null)
    }
  }

  const submitInterview = async () => {
    setError('')
    try {
      const response = await apiRequest(`/api/v1/interviews/invitation/${token}/submit`, { method: 'POST' })
      const data = await response.json()
      if (!response.ok) throw new Error(data.detail || 'Save every answer before submitting.')
      setSubmitted(true)
    } catch (requestError) {
      setError(requestError.message)
    }
  }

  return (
    <main className="candidate-layout">
      <header className="exam-header"><div><span className="brand-mark">RP</span><strong>AI-assisted interview</strong></div><span>Private invitation</span></header>
      <section className="interview-candidate-content">
        {error && <div className="error-banner" role="alert">{error}</div>}
        {!interview ? <div className="screening-card">Loading invitation…</div> : <>
          <div className="screening-card"><span className="section-label">Interview for {interview.candidate_name}</span><h1>{interview.job_title}</h1><p>Scheduled {new Date(interview.scheduled_at).toLocaleString()} · {interview.duration_minutes} minutes</p>
            <p>Questions are tailored to role skills. Local Sentence‑BERT provides semantic relevance feedback only; it does not assess emotion, identity, or make hiring decisions. Your responses are shared with the recruiter.</p></div>
          {interview.questions.map((question) => <article className="interview-question-card" key={question.id}>
            <span className="section-label">Question {question.position} · {question.skill}</span>
            <h2>{question.prompt}</h2>
            <textarea disabled={submitted} value={answers[question.id] || ''} onChange={(event) => setAnswers((current) => ({ ...current, [question.id]: event.target.value }))} />
            <button className="secondary-button" type="button" disabled={submitted || busyQuestion === question.id || !(answers[question.id] || '').trim()} onClick={() => saveAnswer(question)}>
              {busyQuestion === question.id ? 'Assessing…' : saved[question.id] ? 'Update response' : 'Save response'}
            </button>
            {saved[question.id] && <div className="interview-feedback"><strong>AI relevance signal: {Math.round(saved[question.id].semantic_score * 100)}%</strong><p>{saved[question.id].feedback}</p></div>}
          </article>)}
          {submitted ? <div className="success-banner">Interview submitted. Thank you.</div> : <button className="submit-button" type="button" onClick={submitInterview}>Submit interview</button>}
        </>}
      </section>
    </main>
  )
}
