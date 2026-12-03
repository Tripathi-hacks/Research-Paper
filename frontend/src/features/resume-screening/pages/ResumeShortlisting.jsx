import { useRef, useState } from 'react'
import { ArrowDownToLine, ArrowUpRight, BriefcaseBusiness, Check, ChevronDown, FileText, FileUp, LoaderCircle, Search, ShieldCheck, Sparkles, Users, X } from 'lucide-react'
import { apiRequest } from '../../../services/api.js'
import WorkspaceNav from '../../../components/layout/WorkspaceNav.jsx'

const SUPPORTED_RESUME_TYPES = '.pdf,.docx,.txt,.md'
const MAX_FILE_SIZE = 10 * 1024 * 1024
const MAX_RESUMES = 50
const fileKey = (file) => `${file.name}:${file.lastModified}:${file.size}`

export default function ResumeShortlisting({ user, onLogout }) {
  const fileInputRef = useRef(null)
  const [files, setFiles] = useState([])
  const [jobTitle, setJobTitle] = useState('')
  const [jobDescription, setJobDescription] = useState('')
  const [isDragging, setIsDragging] = useState(false)
  const [isAnalyzing, setIsAnalyzing] = useState(false)
  const [error, setError] = useState('')
  const [results, setResults] = useState([])
  const [analysis, setAnalysis] = useState(null)
  const [minimumScore, setMinimumScore] = useState(0)
  const [alpha, setAlpha] = useState(0.6)
  const [saveApplications, setSaveApplications] = useState(false)
  const [candidateDetails, setCandidateDetails] = useState({})

  const addFiles = (incomingFiles) => {
    setError('')
    const accepted = []
    const rejected = []
    const existing = new Set(files.map((file) => `${file.name}:${file.size}:${file.lastModified}`))

    Array.from(incomingFiles).forEach((file) => {
      const key = `${file.name}:${file.size}:${file.lastModified}`
      const extension = file.name.split('.').pop()?.toLowerCase()
      if (!['pdf', 'docx', 'txt', 'md'].includes(extension)) {
        rejected.push(`${file.name}: unsupported format`)
      } else if (file.size > MAX_FILE_SIZE) {
        rejected.push(`${file.name}: exceeds 10 MB`)
      } else if (!existing.has(key)) {
        existing.add(key)
        accepted.push(file)
      }
    })

    if (files.length + accepted.length > MAX_RESUMES) {
      setError(`एक बार में अधिकतम ${MAX_RESUMES} resumes जोड़े जा सकते हैं।`)
      return
    }
    setFiles((current) => [...current, ...accepted])
    setCandidateDetails((current) => {
      const next = { ...current }
      accepted.forEach((file) => {
        next[fileKey(file)] = next[fileKey(file)] || { candidate_name: '', candidate_email: '' }
      })
      return next
    })
    if (rejected.length) setError(rejected.join(' • '))
  }

  const removeFile = (fileToRemove) => {
    setFiles((current) => current.filter((file) => file !== fileToRemove))
    setCandidateDetails((current) => {
      const next = { ...current }
      delete next[fileKey(fileToRemove)]
      return next
    })
  }

  const analyzeResumes = async (event) => {
    event.preventDefault()
    setError('')
    setResults([])
    setAnalysis(null)

    if (!jobDescription.trim()) {
      setError('कृपया job requirements और description भरें।')
      return
    }
    if (!files.length) {
      setError('कृपया कम-से-कम एक resume upload करें।')
      return
    }
    if (saveApplications) {
      if (!jobTitle.trim()) {
        setError('Applications save करने के लिए job title आवश्यक है।')
        return
      }
      const incomplete = files.find((file) => {
        const detail = candidateDetails[fileKey(file)]
        return !detail?.candidate_name.trim() || !detail?.candidate_email.trim()
      })
      if (incomplete) {
        setError(`${incomplete.name}: application save करने के लिए candidate name और email भरें।`)
        return
      }
      if (new Set(files.map((file) => file.name.toLowerCase())).size !== files.length) {
        setError('Saved applications के लिए हर resume filename अलग होना चाहिए।')
        return
      }
    }

    const formData = new FormData()
    formData.append('job_description', `${jobTitle.trim()}\n${jobDescription.trim()}`)
    formData.append('job_title', jobTitle.trim())
    formData.append('top_k', '100')
    formData.append('alpha', String(alpha))
    formData.append('persist', String(saveApplications))
    formData.append('candidate_metadata', JSON.stringify(files.map((file) => ({
      resume_name: file.name,
      ...candidateDetails[fileKey(file)],
    }))))
    files.forEach((file) => formData.append('files', file))

    setIsAnalyzing(true)
    try {
      const response = await apiRequest('/api/v1/resumes/shortlist', {
        method: 'POST',
        body: formData,
      })
      const payload = await response.json()
      if (!response.ok) {
        const detail = typeof payload.detail === 'string'
          ? payload.detail
          : 'Resume analysis पूरी नहीं हो सकी।'
        throw new Error(detail)
      }
      setResults(payload.ranked_candidates)
      setAnalysis({
        count: payload.resume_count,
        title: jobTitle.trim() || 'नई vacancy',
        jobId: payload.job_id || null,
        savedApplications: payload.saved_applications?.length || 0,
      })
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : 'Backend से संपर्क नहीं हो सका।')
    } finally {
      setIsAnalyzing(false)
    }
  }

  const visibleResults = results.filter((candidate) => candidate.skill_coverage * 100 >= minimumScore)
  const matchedCount = results.filter((candidate) => candidate.skill_coverage * 100 >= 45).length
  const averageScore = results.length
    ? Math.round(results.reduce((sum, candidate) => sum + candidate.skill_coverage * 100, 0) / results.length)
    : 0

  const downloadResults = () => {
    const rows = [
      ['Rank', 'Resume', 'Hybrid score', 'Sentence-BERT similarity', 'BM25 relevance', 'Skill coverage', 'Matched skills', 'Missing skills'],
      ...visibleResults.map((candidate) => [
        candidate.rank,
        candidate.resume_name,
        candidate.hybrid_score.toFixed(4),
        candidate.dense_score.toFixed(4),
        candidate.bm25_score.toFixed(4),
        `${(candidate.skill_coverage * 100).toFixed(1)}%`,
        candidate.matched_skills.join('; '),
        candidate.missing_skills.join('; '),
      ]),
    ]
    const csv = rows.map((row) => row.map((cell) => `"${String(cell).replaceAll('"', '""')}"`).join(',')).join('\n')
    const link = document.createElement('a')
    link.href = URL.createObjectURL(new Blob([`\uFEFF${csv}`], { type: 'text/csv;charset=utf-8' }))
    link.download = 'resume-shortlist.csv'
    link.click()
    URL.revokeObjectURL(link.href)
  }

  return (
    <main className="shortlist-page">
      <header className="workspace-header">
        <a className="workspace-brand" href="#/shortlist" aria-label="Recruiter workspace home">
          <span className="brand-mark">RP</span>
          <span>Talent<span className="brand-accent">Desk</span><small>RECRUITER WORKSPACE</small></span>
        </a>
        <WorkspaceNav user={user} onLogout={onLogout} />
        <div className="workspace-profile"><span>{(user?.display_name || 'RP').slice(0, 2).toUpperCase()}</span><div><strong>{user?.display_name || 'Recruiter'}</strong><small>{user?.role || 'Workspace'}</small></div><ChevronDown size={15} /></div>
      </header>

      <div className="shortlist-content">
        <div className="screening-heading">
          <div>
            <div className="eyebrow"><Sparkles size={14} /> AI-ASSISTED HIRING</div>
            <h1>Find your next great hire.</h1>
            <p>Share the role requirements and resumes. Compare candidates with a transparent, skills-focused shortlist.</p>
          </div>
          <div className="privacy-chip"><ShieldCheck size={16} /> Files are not retained; saved applications retain extracted text</div>
        </div>

        <form className="screening-grid" onSubmit={analyzeResumes}>
          <section className="screening-card role-card">
            <div className="card-heading">
              <span className="step-number">01</span>
              <div><h2>Define the role</h2><p>Tell us what this position needs.</p></div>
            </div>
            <label className="field-label" htmlFor="job-title">Job title <span>Optional</span></label>
            <input
              id="job-title"
              className="text-input"
              placeholder="e.g. Senior Backend Engineer"
              value={jobTitle}
              onChange={(event) => setJobTitle(event.target.value)}
            />
            <label className="field-label" htmlFor="job-description">Requirements & job description</label>
            <textarea
              id="job-description"
              className="text-input job-description"
              placeholder={'Describe the role, required skills, experience, and qualifications…\n\nExample: 4+ years of Python experience, FastAPI, PostgreSQL, REST APIs, cloud deployment.'}
              value={jobDescription}
              onChange={(event) => setJobDescription(event.target.value)}
              required
            />
            <div className="field-hint"><BriefcaseBusiness size={14} /> Include must-have skills to make the comparison more useful.</div>
            <details className="ranking-settings">
              <summary>Ranking settings</summary>
              <label htmlFor="alpha-weight">Sentence-BERT semantic weight <strong>{Math.round(alpha * 100)}%</strong></label>
              <input id="alpha-weight" type="range" min="0" max="1" step="0.1" value={alpha} onChange={(event) => setAlpha(Number(event.target.value))} />
              <small>Remaining {Math.round((1 - alpha) * 100)}% is BM25. Default follows your research code.</small>
            </details>
            <label className="save-consent">
              <input
                type="checkbox"
                checked={saveApplications}
                onChange={(event) => setSaveApplications(event.target.checked)}
              />
              <span>
                Save this job and applications, including extracted resume text, for recruiter review.
                Use only when you have informed candidates; text is cleared after the configured retention period.
              </span>
            </label>
          </section>

          <section className="screening-card upload-card">
            <div className="card-heading">
              <span className="step-number">02</span>
              <div><h2>Add resumes</h2><p>Upload a few candidates or a complete batch.</p></div>
            </div>
            <input
              ref={fileInputRef}
              className="sr-only"
              type="file"
              multiple
              accept={SUPPORTED_RESUME_TYPES}
              onChange={(event) => {
                if (event.target.files) addFiles(event.target.files)
                event.target.value = ''
              }}
            />
            <button
              className={`drop-zone ${isDragging ? 'dragging' : ''}`}
              type="button"
              onClick={() => fileInputRef.current?.click()}
              onDragOver={(event) => { event.preventDefault(); setIsDragging(true) }}
              onDragLeave={(event) => { event.preventDefault(); setIsDragging(false) }}
              onDrop={(event) => {
                event.preventDefault()
                setIsDragging(false)
                addFiles(event.dataTransfer.files)
              }}
            >
              <span className="upload-icon"><FileUp size={23} /></span>
              <strong>Drop resumes here, or <em>browse files</em></strong>
              <small>PDF, DOCX, TXT or MD · Up to 10 MB each</small>
            </button>
            <div className="upload-list-heading"><span>Selected resumes</span><strong>{files.length} / {MAX_RESUMES}</strong></div>
            {files.length ? (
              <ul className="file-list">
                {files.map((file) => (
                  <li key={`${file.name}:${file.lastModified}:${file.size}`}>
                    <span className="file-icon"><FileText size={17} /></span>
                    <span className="file-details"><strong>{file.name}</strong><small>{(file.size / 1024).toFixed(0)} KB</small></span>
                    <button type="button" aria-label={`Remove ${file.name}`} onClick={() => removeFile(file)}><X size={16} /></button>
                    {saveApplications && (
                      <div className="candidate-meta-fields">
                        <label>
                          Candidate name
                          <input
                            required
                            value={candidateDetails[fileKey(file)]?.candidate_name || ''}
                            onChange={(event) => setCandidateDetails((current) => ({
                              ...current,
                              [fileKey(file)]: {
                                ...current[fileKey(file)],
                                candidate_name: event.target.value,
                              },
                            }))}
                          />
                        </label>
                        <label>
                          Candidate email
                          <input
                            required
                            type="email"
                            value={candidateDetails[fileKey(file)]?.candidate_email || ''}
                            onChange={(event) => setCandidateDetails((current) => ({
                              ...current,
                              [fileKey(file)]: {
                                ...current[fileKey(file)],
                                candidate_email: event.target.value,
                              },
                            }))}
                          />
                        </label>
                      </div>
                    )}
                  </li>
                ))}
              </ul>
            ) : (
              <div className="file-list-empty"><Users size={20} /><span>No resumes added yet</span></div>
            )}
            <div className="upload-footnote"><ShieldCheck size={14} /> Original files are processed in memory only. Saved applications keep extracted text subject to retention.</div>
          </section>

          <div className="screening-submit">
            {error && <div className="screening-error" role="alert">{error}</div>}
            <div><strong>Ready to compare?</strong><span>Review every match before making a hiring decision.</span></div>
            <button className="analyze-button" type="submit" disabled={isAnalyzing || !files.length || !jobDescription.trim()}>
              {isAnalyzing ? <><LoaderCircle className="spin" size={18} /> Analyzing resumes…</> : <><Sparkles size={17} /> Analyze & shortlist <ArrowUpRight size={16} /></>}
            </button>
          </div>
        </form>

        {analysis && (
          <section className="results-section">
            <div className="results-heading">
              <div><div className="eyebrow"><Check size={14} /> ANALYSIS COMPLETE</div><h2>Shortlist for {analysis.title}</h2><p>Ranked against the job requirements you provided.</p>{analysis.savedApplications > 0 && <p>{analysis.savedApplications} applications saved for recruiter follow-up.</p>}</div>
              <button className="export-button" type="button" onClick={downloadResults}><ArrowDownToLine size={16} /> Export CSV</button>
            </div>
            <div className="summary-cards">
              <div><span>Resumes analyzed</span><strong>{analysis.count}</strong><small>in this batch</small></div>
              <div><span>Potential matches</span><strong>{matchedCount}</strong><small>built-in skill coverage ≥ 45%</small></div>
              <div><span>Average skill coverage</span><strong>{averageScore}%</strong><small>built-in skills found in requirements</small></div>
            </div>
            <div className="results-toolbar">
              <div><strong>{visibleResults.length} {visibleResults.length === 1 ? 'candidate' : 'candidates'}</strong><span> sorted by best match</span></div>
              <label htmlFor="minimum-score">Minimum built-in skill coverage <strong>{minimumScore}%</strong><input id="minimum-score" type="range" min="0" max="100" step="5" value={minimumScore} onChange={(event) => setMinimumScore(Number(event.target.value))} /></label>
            </div>
            {visibleResults.length ? (
              <div className="candidate-results">
                {visibleResults.map((candidate) => {
                  const score = Math.round(candidate.skill_coverage * 100)
                  const label = score >= 70 ? 'Strong skill match' : score >= 45 ? 'Some skills match' : 'Review profile'
                  return (
                    <article className="candidate-card" key={`${candidate.rank}-${candidate.resume_name}`}>
                      <div className="candidate-rank">#{String(candidate.rank).padStart(2, '0')}</div>
                      <div className="candidate-info">
                        <div className="candidate-name-row"><h3>{candidate.resume_name}</h3><span className={`match-badge ${score >= 70 ? 'strong' : ''}`}>{label}</span></div>
                        <div className="match-progress"><span style={{ width: `${score}%` }} /></div>
                        <div className="candidate-metrics">
                          <span><strong>{score}%</strong> built-in skill coverage</span>
                          <span>Hybrid score {candidate.hybrid_score.toFixed(3)}</span>
                          <span>Sentence-BERT {candidate.dense_score.toFixed(3)}</span>
                          <span>BM25 {candidate.bm25_score.toFixed(3)}</span>
                          {candidate.ocr_pages > 0 && <span>OCR used on {candidate.ocr_pages} scanned {candidate.ocr_pages === 1 ? 'page' : 'pages'}</span>}
                        </div>
                        <div className="skill-groups">
                          <div><small>Matched requirements</small><div className="skill-tags">{candidate.matched_skills.length ? candidate.matched_skills.map((skill) => <span className="matched-tag" key={skill}><Check size={12} />{skill}</span>) : <span className="no-skills">No skills from the built-in skill list found</span>}</div></div>
                          {candidate.missing_skills.length > 0 && <div><small>Not found in resume</small><div className="skill-tags">{candidate.missing_skills.map((skill) => <span className="missing-tag" key={skill}>{skill}</span>)}</div></div>}
                        </div>
                      </div>
                      <div className="candidate-score"><strong>{score}<small>%</small></strong><span>skill coverage</span></div>
                    </article>
                  )
                })}
              </div>
            ) : <div className="results-empty"><Search size={22} /><strong>No candidates meet this score filter</strong><span>Lower the minimum match score to see more profiles.</span></div>}
            <p className="score-disclaimer"><ShieldCheck size={15} /> Sentence-BERT + BM25 ranks semantic and keyword relevance. Skill coverage only reflects matches in the built-in skills list. Scores are not hiring probabilities or decisions; review every resume yourself.</p>
          </section>
        )}
      </div>
    </main>
  )
}
