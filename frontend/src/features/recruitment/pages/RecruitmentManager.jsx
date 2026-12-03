import { useEffect, useState } from 'react'
import { CalendarDays } from 'lucide-react'
import { apiRequest } from '../../../services/api.js'
import WorkspaceNav from '../../../components/layout/WorkspaceNav.jsx'

export default function RecruitmentManager({ user, onLogout }) {
  const [jobs, setJobs] = useState([])
  const [interviews, setInterviews] = useState([])
  const [selectedJobId, setSelectedJobId] = useState('')
  const [applications, setApplications] = useState([])
  const [title, setTitle] = useState('')
  const [description, setDescription] = useState('')
  const [scheduleDates, setScheduleDates] = useState({})
  const [notice, setNotice] = useState('')
  const [error, setError] = useState('')
  const [interviewReview, setInterviewReview] = useState(null)

  const loadOverview = async () => {
    const [jobsResponse, interviewsResponse] = await Promise.all([
      apiRequest('/api/v1/jobs'),
      apiRequest('/api/v1/interviews'),
    ])
    if (!jobsResponse.ok || !interviewsResponse.ok) throw new Error('Unable to load jobs and interviews.')
    const [jobData, interviewData] = await Promise.all([jobsResponse.json(), interviewsResponse.json()])
    setJobs(jobData)
    setInterviews(interviewData)
    setSelectedJobId((current) => current || String(jobData[0]?.id || ''))
  }

  useEffect(() => {
    let active = true
    Promise.all([apiRequest('/api/v1/jobs'), apiRequest('/api/v1/interviews')])
      .then(async ([jobsResponse, interviewsResponse]) => {
        if (!jobsResponse.ok || !interviewsResponse.ok) throw new Error('Unable to load jobs and interviews.')
        const [jobData, interviewData] = await Promise.all([jobsResponse.json(), interviewsResponse.json()])
        if (active) {
          setJobs(jobData)
          setInterviews(interviewData)
          setSelectedJobId((current) => current || String(jobData[0]?.id || ''))
        }
      })
      .catch((requestError) => { if (active) setError(requestError.message) })
    return () => { active = false }
  }, [])

  useEffect(() => {
    if (!selectedJobId) {
      return
    }
    apiRequest(`/api/v1/jobs/${selectedJobId}/applications`)
      .then(async (response) => {
        if (!response.ok) throw new Error('Unable to load applicants for this job.')
        setApplications(await response.json())
      })
      .catch((requestError) => setError(requestError.message))
  }, [selectedJobId])

  const createJob = async (event) => {
    event.preventDefault()
    setError('')
    try {
      const response = await apiRequest('/api/v1/jobs', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ title, description }),
      })
      const data = await response.json()
      if (!response.ok) throw new Error(data.detail || 'Job creation failed.')
      setTitle('')
      setDescription('')
      await loadOverview()
      setSelectedJobId(String(data.id))
    } catch (requestError) {
      setError(requestError.message)
    }
  }

  const scheduleInterview = async (application) => {
    const time = scheduleDates[application.id]
    if (!time) {
      setError('Select a future interview date and time first.')
      return
    }
    setError('')
    try {
      const response = await apiRequest(`/api/v1/applications/${application.id}/interviews`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ application_id: application.id, scheduled_at: new Date(time).toISOString(), duration_minutes: 30 }),
      })
      const data = await response.json()
      if (!response.ok) throw new Error(data.detail || 'Interview scheduling failed.')
      setNotice(`${window.location.origin}${data.invitation_path}`)
      await loadOverview()
      const updated = await apiRequest(`/api/v1/jobs/${selectedJobId}/applications`)
      if (updated.ok) setApplications(await updated.json())
    } catch (requestError) {
      setError(requestError.message)
    }
  }

  const openReview = async (interviewId) => {
    setError('')
    try {
      const response = await apiRequest(`/api/v1/interviews/${interviewId}`)
      const data = await response.json()
      if (!response.ok) throw new Error(data.detail || 'Unable to load interview review.')
      setInterviewReview(data)
    } catch (requestError) {
      setError(requestError.message)
    }
  }

  return (
    <main className="shortlist-page">
      <header className="workspace-header">
        <a className="workspace-brand" href="#/recruitment"><span className="brand-mark">RP</span><span>Talent<span className="brand-accent">Desk</span><small>RECRUITER WORKSPACE</small></span></a>
        <WorkspaceNav user={user} onLogout={onLogout} />
      </header>
      <div className="management-content">
        <div className="screening-heading"><div><div className="eyebrow"><CalendarDays size={14} /> RECRUITMENT PIPELINE</div><h1>Jobs & interviews</h1><p>Review saved applications, schedule candidate interviews and follow up on responses.</p></div></div>
        {error && <div className="screening-error" role="alert">{error}</div>}
        {notice && <div className="success-banner" role="status">Invitation link created: <a href={notice}>{notice}</a> <button type="button" onClick={() => navigator.clipboard?.writeText(notice)}>Copy link</button></div>}
        <div className="management-grid">
          <section className="screening-card">
            <div className="card-heading"><span className="step-number">01</span><div><h2>Create a job</h2><p>New job descriptions can be used for future shortlist uploads.</p></div></div>
            <form className="management-form" onSubmit={createJob}>
              <label>Job title<input required maxLength="255" value={title} onChange={(event) => setTitle(event.target.value)} /></label>
              <label>Requirements<textarea required minLength="20" value={description} onChange={(event) => setDescription(event.target.value)} /></label>
              <button className="primary-button" type="submit">Create job</button>
            </form>
          </section>
          <section className="screening-card">
            <div className="card-heading"><span className="step-number">02</span><div><h2>Saved applications</h2><p>Resume text is available for the configured retention period.</p></div></div>
            <label className="field-label" htmlFor="job-select">Select job</label>
            <select id="job-select" className="text-input" value={selectedJobId} onChange={(event) => setSelectedJobId(event.target.value)}>
              <option value="">Choose a job</option>{jobs.map((job) => <option key={job.id} value={job.id}>{job.title}</option>)}
            </select>
            {applications.length ? <div className="application-list">{applications.map((application) => (
              <article className="application-row" key={application.id}>
                <div><strong>{application.candidate_name}</strong><small>{application.candidate_email} · {application.resume_name}</small></div>
                <div className="application-score"><strong>{(application.skill_coverage * 100).toFixed(0)}%</strong><small>coverage</small></div>
                <div className="skill-tags">{application.matched_skills.map((skill) => <span className="matched-tag" key={skill}>{skill}</span>)}</div>
                <label>Interview date & time<input type="datetime-local" value={scheduleDates[application.id] || ''} onChange={(event) => setScheduleDates((current) => ({ ...current, [application.id]: event.target.value }))} /></label>
                <button className="secondary-button" type="button" onClick={() => scheduleInterview(application)}>Schedule AI interview</button>
              </article>
            ))}</div> : <div className="empty-state">No saved applications for this job. Save candidates from Resume screening first.</div>}
          </section>
        </div>
        <section className="screening-card interview-schedule-list">
          <div className="card-heading"><span className="step-number">03</span><div><h2>Scheduled interviews</h2><p>Candidate responses receive local semantic feedback for human review.</p></div></div>
          {interviews.length ? interviews.map((interview) => (
            <div className="interview-row" key={interview.id}>
              <span><strong>{interview.candidate_name}</strong><small>{interview.job_title} · {new Date(interview.scheduled_at).toLocaleString()}</small></span>
              <span className="status-pill">{interview.status}</span>
              <button className="secondary-button" type="button" onClick={() => openReview(interview.id)}>Review answers</button>
            </div>
          )) : <div className="empty-state">No interviews scheduled yet.</div>}
          {interviewReview && <div className="interview-review-panel">
            <button type="button" className="close-detail" onClick={() => setInterviewReview(null)}>Close</button>
            <h3>{interviewReview.candidate_name} · {interviewReview.job_title}</h3>
            <p>{interviewReview.notice}</p>
            {interviewReview.answers.map((answer, index) => <article key={`${answer.skill}-${index}`}>
              <strong>{answer.skill}: {answer.question}</strong>
              <p>{answer.answer || 'No answer submitted yet.'}</p>
              {answer.semantic_score !== null && <small>Semantic relevance {Math.round(answer.semantic_score * 100)}% · {answer.feedback}</small>}
            </article>)}
          </div>}
        </section>
      </div>
    </main>
  )
}
