import { BriefcaseBusiness, ClipboardList, FileText, LogOut, Search, ShieldCheck } from 'lucide-react'

function WorkspaceNav({ user, onLogout }) {
  const isCandidate = user?.role === 'candidate'
  return (
    <nav className="workspace-nav" aria-label="Recruiter navigation">
      {!isCandidate && <a href="#/shortlist"><Search size={16} /> Resume screening</a>}
      {!isCandidate && <a href="#/recruitment"><BriefcaseBusiness size={16} /> Jobs & interviews</a>}
      {!isCandidate && <a href="#/exams"><ClipboardList size={16} /> Exams</a>}
      {!isCandidate && <a href="#/dashboard"><ShieldCheck size={16} /> Proctoring</a>}
      {(isCandidate || user?.role === 'admin') && <a href="#/exam"><FileText size={16} /> Assessment</a>}
      <button className="workspace-logout" type="button" onClick={onLogout} aria-label="Sign out"><LogOut size={15} /></button>
    </nav>
  )
}

export default WorkspaceNav
