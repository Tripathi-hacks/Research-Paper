import { useEffect, useState } from 'react'
import { apiRequest } from '../services/api.js'
import AuthScreen from '../features/auth/AuthScreen.jsx'
import CandidateExam from '../features/proctoring/pages/CandidateExam.jsx'
import Dashboard from '../features/proctoring/pages/Dashboard.jsx'
import ResumeShortlisting from '../features/resume-screening/pages/ResumeShortlisting.jsx'
import RecruitmentManager from '../features/recruitment/pages/RecruitmentManager.jsx'
import ExamManager from '../features/recruitment/pages/ExamManager.jsx'
import CandidateInterview from '../features/interviews/pages/CandidateInterview.jsx'
import '../App.css'

export default function App() {
  const getPage = () => {
    const hash = window.location.hash
    if (hash === '#/dashboard') return 'dashboard'
    if (hash === '#/exam') return 'exam'
    if (hash === '#/recruitment') return 'recruitment'
    if (hash === '#/exams') return 'exams'
    if (hash.startsWith('#/interview/')) return 'interview'
    return 'shortlist'
  }
  const [page, setPage] = useState(getPage)
  const [auth, setAuth] = useState({ loading: true, enabled: false, user: null, error: '' })

  useEffect(() => {
    const onHashChange = () => setPage(getPage())
    window.addEventListener('hashchange', onHashChange)
    return () => window.removeEventListener('hashchange', onHashChange)
  }, [])

  useEffect(() => {
    let active = true
    apiRequest('/api/v1/auth/config')
      .then(async (configResponse) => {
        if (!configResponse.ok) throw new Error('Unable to verify authentication configuration.')
        const config = await configResponse.json()
        if (!config.authentication_enabled) {
          const userResponse = await apiRequest('/api/v1/auth/me')
          const user = userResponse.ok ? await userResponse.json() : { display_name: 'Local development', role: 'admin' }
          if (active) setAuth({ loading: false, enabled: false, user, error: '' })
          return
        }
        const token = localStorage.getItem('accessToken')
        if (!token) {
          if (active) setAuth({ loading: false, enabled: true, user: null, error: '' })
          return
        }
        const userResponse = await apiRequest('/api/v1/auth/me')
        const user = await userResponse.json()
        if (!userResponse.ok) throw new Error(user.detail || 'Your session expired. Please sign in again.')
        if (active) setAuth({ loading: false, enabled: true, user, error: '' })
      })
      .catch((requestError) => {
        if (active) setAuth({ loading: false, enabled: false, user: null, error: requestError.message })
      })
    return () => { active = false }
  }, [])

  const logout = () => {
    localStorage.removeItem('accessToken')
    if (auth.enabled) setAuth((current) => ({ ...current, user: null }))
  }

  if (auth.loading) return <main className="auth-page"><div className="auth-card">Connecting securely to TalentDesk…</div></main>
  if (auth.error) return <main className="auth-page"><div className="auth-card"><h1>Application unavailable</h1><p role="alert">{auth.error}</p><button className="secondary-button" onClick={() => window.location.reload()}>Retry</button></div></main>
  const token = window.location.hash.startsWith('#/interview/')
    ? window.location.hash.slice('#/interview/'.length)
    : ''
  if (page === 'interview') return <CandidateInterview token={token} />
  if (auth.enabled && !auth.user) return <AuthScreen onAuthenticated={(user) => setAuth((current) => ({ ...current, user }))} />

  const candidateOnly = auth.user?.role === 'candidate'
  const reviewerOnly = auth.user?.role === 'reviewer'

  if (candidateOnly && page !== 'exam') return <main className="auth-page"><div className="auth-card"><h1>Candidate portal</h1><p>Recruiter tools are not available to candidate accounts.</p><a className="primary-button" href="#/exam">Open assessment</a><button className="auth-mode-button" onClick={logout}>Sign out</button></div></main>
  if (reviewerOnly) return <Dashboard user={auth.user} onLogout={logout} />
  if (page === 'dashboard') return <Dashboard user={auth.user} onLogout={logout} />
  if (page === 'exam') return <CandidateExam user={auth.user} />
  if (page === 'recruitment') return <RecruitmentManager user={auth.user} onLogout={logout} />
  if (page === 'exams') return <ExamManager user={auth.user} onLogout={logout} />
  return <ResumeShortlisting user={auth.user} onLogout={logout} />
}
