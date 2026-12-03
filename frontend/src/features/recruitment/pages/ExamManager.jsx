import { useEffect, useState } from 'react'
import { ClipboardList } from 'lucide-react'
import { apiRequest } from '../../../services/api.js'
import WorkspaceNav from '../../../components/layout/WorkspaceNav.jsx'

const STARTER_EXAM_QUESTIONS = JSON.stringify([
  { prompt: 'Which approach best separates API concerns?', options: ['Monolithic routing', 'Modular routers and services', 'Direct database calls in templates', 'Shared global state'], correct_option: 1, points: 1 },
  { prompt: 'Why does an automated proctoring flag require human review?', options: ['It proves misconduct', 'It replaces the exam score', 'It is not a final decision', 'It terminates an exam'], correct_option: 2, points: 1 },
], null, 2)

export default function ExamManager({ user, onLogout }) {
  const [exams, setExams] = useState([])
  const [title, setTitle] = useState('')
  const [description, setDescription] = useState('')
  const [duration, setDuration] = useState(30)
  const [questionsJson, setQuestionsJson] = useState(STARTER_EXAM_QUESTIONS)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  const loadExams = () => apiRequest('/api/v1/exams').then(async (response) => {
    if (!response.ok) throw new Error('Unable to load exams.')
    setExams(await response.json())
  })

  useEffect(() => { loadExams().catch((requestError) => setError(requestError.message)) }, [])

  const createExam = async (event) => {
    event.preventDefault()
    setError('')
    setNotice('')
    let questions
    try {
      questions = JSON.parse(questionsJson)
      if (!Array.isArray(questions)) throw new Error('Questions must be a JSON array.')
    } catch (parseError) {
      setError(parseError instanceof Error ? parseError.message : 'Questions JSON is invalid.')
      return
    }
    try {
      const response = await apiRequest('/api/v1/exams', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ title, description, duration_minutes: Number(duration), questions }),
      })
      const data = await response.json()
      if (!response.ok) throw new Error(data.detail?.[0]?.msg || data.detail || 'Exam creation failed.')
      setNotice(`Published "${data.title}" with ${data.questions.length} questions.`)
      setTitle('')
      await loadExams()
    } catch (requestError) {
      setError(requestError.message)
    }
  }

  return (
    <main className="shortlist-page">
      <header className="workspace-header"><a className="workspace-brand" href="#/exams"><span className="brand-mark">RP</span><span>Talent<span className="brand-accent">Desk</span><small>RECRUITER WORKSPACE</small></span></a><WorkspaceNav user={user} onLogout={onLogout} /></header>
      <div className="management-content">
        <div className="screening-heading"><div><div className="eyebrow"><ClipboardList size={14} /> ASSESSMENT DESIGN</div><h1>Exams</h1><p>Create timed multiple-choice assessments. Candidate scores are retained independently of proctoring flags.</p></div></div>
        {error && <div className="screening-error" role="alert">{error}</div>}
        {notice && <div className="success-banner" role="status">{notice}</div>}
        <div className="management-grid">
          <section className="screening-card"><div className="card-heading"><span className="step-number">01</span><div><h2>Create an exam</h2><p>Correct option indexes start at zero; answer keys are never sent to candidates.</p></div></div>
            <form className="management-form" onSubmit={createExam}>
              <label>Exam title<input required value={title} onChange={(event) => setTitle(event.target.value)} /></label>
              <label>Description<textarea required value={description} onChange={(event) => setDescription(event.target.value)} /></label>
              <label>Duration (minutes)<input required type="number" min="5" max="240" value={duration} onChange={(event) => setDuration(event.target.value)} /></label>
              <label>Questions (JSON)<textarea required className="questions-json" value={questionsJson} onChange={(event) => setQuestionsJson(event.target.value)} /></label>
              <button className="primary-button" type="submit">Publish exam</button>
            </form>
          </section>
          <section className="screening-card"><div className="card-heading"><span className="step-number">02</span><div><h2>Active exams</h2><p>Share the assessment route with candidates.</p></div></div>
            {exams.length ? exams.map((exam) => <article className="exam-list-row" key={exam.id}>
              <strong>{exam.title}</strong><small>{exam.questions.length} questions · {exam.duration_minutes} minutes</small><span>{exam.description}</span>
            </article>) : <div className="empty-state">No exams published yet.</div>}
          </section>
        </div>
      </div>
    </main>
  )
}
