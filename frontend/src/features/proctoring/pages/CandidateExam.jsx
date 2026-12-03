import { useCallback, useEffect, useRef, useState } from 'react'
import { ShieldCheck } from 'lucide-react'
import { FaceLandmarker } from '@mediapipe/tasks-vision'
import wasmBinaryPath from '@mediapipe/tasks-vision/vision_wasm_internal.wasm?url'
import wasmLoaderPath from '@mediapipe/tasks-vision/vision_wasm_internal.js?url'
import { apiRequest } from '../../../services/api.js'

const MEDIAPIPE_WASM = { wasmLoaderPath, wasmBinaryPath }
const FACE_LANDMARKER_MODEL = '/models/face_landmarker.task'

function CameraConsent({
  onConsent,
  onError,
  exams,
  selectedExamId,
  setSelectedExamId,
  candidate,
  setCandidate,
}) {
  const [busy, setBusy] = useState(false)
  const [consent, setConsent] = useState(false)

  const requestCamera = async () => {
    setBusy(true)
    try {
      if (!navigator.mediaDevices?.getUserMedia) {
        throw new Error('This browser does not support camera access. Use a current browser over HTTPS or localhost.')
      }
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { width: 640, height: 480, facingMode: 'user' },
        audio: false,
      })
      await onConsent(stream)
    } catch (error) {
      onError(error instanceof Error ? error.message : 'Camera permission was denied.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="consent-card">
      <span className="consent-icon" aria-hidden="true">◎</span>
      <div>
        <h2>Candidate examination</h2>
        <p>
          Select an active exam and enter your details. The camera will start only after you
          explicitly consent. It checks for multiple faces and prolonged absence; it does not
          identify people, infer emotion, or judge where you look. Video frames are not uploaded
          or recorded. Monitoring events may be reviewed by an authorized recruiter.
        </p>
      </div>
      <div className="exam-launch-fields">
        <label>Examination
          <select value={selectedExamId} onChange={(event) => setSelectedExamId(event.target.value)} required>
            <option value="">Choose an examination</option>
            {exams.map((exam) => <option value={exam.id} key={exam.id}>{exam.title} · {exam.duration_minutes} min</option>)}
          </select>
        </label>
        <label>Candidate name
          <input required value={candidate.candidate_name} onChange={(event) => setCandidate((current) => ({ ...current, candidate_name: event.target.value }))} />
        </label>
        <label>Email
          <input required type="email" value={candidate.email} onChange={(event) => setCandidate((current) => ({ ...current, email: event.target.value }))} />
        </label>
        <label className="monitoring-consent-check">
          <input type="checkbox" checked={consent} onChange={(event) => setConsent(event.target.checked)} />
          <span>I consent to camera-based presence monitoring for this exam. I understand the event and manual-review policy.</span>
        </label>
        <button className="primary-button" type="button" onClick={requestCamera} disabled={busy || !consent || !selectedExamId || !candidate.candidate_name.trim() || !candidate.email.trim()}>
          {busy ? 'Requesting…' : 'I consent — enable camera & start'}
        </button>
      </div>
    </div>
  )
}

export default function CandidateExam({ user }) {
  const videoRef = useRef(null)
  const streamRef = useRef(null)
  const detectionRef = useRef(null)
  const faceLandmarkerRef = useRef(null)
  const attemptRef = useRef(null)
  const noFaceSinceRef = useRef(null)
  const activeEventRef = useRef(null)
  const submitRef = useRef(null)
  const [cameraStream, setCameraStream] = useState(null)
  const [cameraError, setCameraError] = useState('')
  const [cameraNotice, setCameraNotice] = useState('')
  const [detectorReady, setDetectorReady] = useState(false)
  const [exams, setExams] = useState([])
  const [exam, setExam] = useState(null)
  const [selectedExamId, setSelectedExamId] = useState('')
  const [candidate, setCandidate] = useState({
    candidate_name: user?.display_name || '',
    email: user?.email && user.email !== 'local-development@localhost' ? user.email : '',
  })
  const [proctorConfig, setProctorConfig] = useState({ warning_threshold: 3, no_face_duration_seconds: 10 })
  const [attempt, setAttempt] = useState(null)
  const [currentQuestion, setCurrentQuestion] = useState(0)
  const [answers, setAnswers] = useState({})
  const [remainingSeconds, setRemainingSeconds] = useState(0)
  const [warnings, setWarnings] = useState([])
  const [flagged, setFlagged] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [submitted, setSubmitted] = useState(null)

  useEffect(() => {
    Promise.all([
      apiRequest('/api/v1/exams').then(async (response) => {
        if (!response.ok) throw new Error('Unable to load available exams.')
        setExams(await response.json())
      }),
      apiRequest('/api/v1/proctoring/config').then(async (response) => {
        if (!response.ok) throw new Error('Unable to load monitoring policy.')
        setProctorConfig(await response.json())
      }),
    ]).catch((requestError) => setCameraError(requestError.message))
  }, [])

  useEffect(() => () => {
    streamRef.current?.getTracks().forEach((track) => track.stop())
    faceLandmarkerRef.current?.close()
  }, [])

  const reportEvent = useCallback(async (payload) => {
    if (!attemptRef.current) return
    const response = await apiRequest('/api/v1/proctoring/events', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ attempt_id: attemptRef.current, ...payload }),
    })
    if (!response.ok) {
      if (response.status !== 409) setCameraNotice('Monitoring could not send an event; your exam is still available.')
      return
    }
    const data = await response.json()
    if (data.counted && data.warning) {
      setWarnings((current) => [...current, data.warning])
      setFlagged(Boolean(data.flagged))
    }
  }, [])

  const startAttempt = async (stream) => {
    const response = await apiRequest(`/api/v1/exams/${selectedExamId}/start`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ candidate, monitoring_consent: true }),
    })
    const data = await response.json()
    if (!response.ok) {
      const detail = Array.isArray(data.detail)
        ? data.detail.map((issue) => issue.msg).filter(Boolean).join('; ')
        : data.detail
      throw new Error(typeof detail === 'string' ? detail : 'Could not start the examination attempt.')
    }
    setExam(exams.find((item) => item.id === Number(selectedExamId)))
    attemptRef.current = data.attempt_id
    setAttempt(data)
    setRemainingSeconds(data.duration_minutes * 60)
    setCameraStream(stream)
    streamRef.current = stream
    try {
      setCameraNotice('')
      faceLandmarkerRef.current = await FaceLandmarker.createFromOptions(MEDIAPIPE_WASM, {
        baseOptions: { modelAssetPath: FACE_LANDMARKER_MODEL, delegate: 'CPU' },
        runningMode: 'VIDEO',
        numFaces: 5,
        minFaceDetectionConfidence: 0.5,
        minFacePresenceConfidence: 0.5,
        minTrackingConfidence: 0.5,
      })
      setDetectorReady(true)
    } catch (error) {
      faceLandmarkerRef.current = null
      setDetectorReady(false)
      setCameraNotice('The local face detector could not load. The exam will continue, and this is recorded as a technical issue.')
      await reportEvent({
        event_type: 'camera_detection_error',
        event_description: 'Local face detector could not be initialized.',
        technical_error: error instanceof Error ? error.message : 'Face detector initialization failed',
      })
    }
  }

  useEffect(() => {
    if (videoRef.current && cameraStream) {
      videoRef.current.srcObject = cameraStream
    }
  }, [cameraStream])

  useEffect(() => {
    if (!cameraStream || !attemptRef.current || !detectorReady) return undefined
    const video = videoRef.current
    let detector = null
    detector = faceLandmarkerRef.current
    let checking = false
    let detectionErrorReported = false
    detectionRef.current = window.setInterval(async () => {
      if (!detector || !video || video.readyState < 2 || checking) return
      checking = true
      try {
        const detection = detector.detectForVideo(video, performance.now())
        const faceCount = detection.faceLandmarks.length
        if (faceCount > 1) {
          noFaceSinceRef.current = null
          if (activeEventRef.current !== 'multiple_faces') {
            activeEventRef.current = 'multiple_faces'
            await reportEvent({ event_type: 'multiple_faces', event_description: 'Multiple faces were detected in the camera frame.' })
          }
        } else if (faceCount === 0) {
          noFaceSinceRef.current ??= Date.now()
          const absentSeconds = (Date.now() - noFaceSinceRef.current) / 1000
          if (absentSeconds >= proctorConfig.no_face_duration_seconds && activeEventRef.current !== 'no_face') {
            activeEventRef.current = 'no_face'
            await reportEvent({ event_type: 'no_face', event_description: `No face was detected for ${Math.round(absentSeconds)} seconds.` })
          }
        } else {
          noFaceSinceRef.current = null
          activeEventRef.current = null
        }
      } catch (error) {
        if (!detectionErrorReported) {
          detectionErrorReported = true
          await reportEvent({
            event_type: 'camera_detection_error',
            event_description: 'Camera frame analysis could not complete.',
            technical_error: error instanceof Error ? error.message : 'Unknown browser detection error',
          })
        }
      } finally {
        checking = false
      }
    }, 1000)

    return () => window.clearInterval(detectionRef.current)
  }, [cameraStream, detectorReady, proctorConfig.no_face_duration_seconds, reportEvent])

  const submitExam = useCallback(async () => {
    if (!attemptRef.current || submitting || submitted) return
    setSubmitting(true)
    try {
      const answerResponse = await apiRequest(`/api/v1/proctoring/attempt/${attemptRef.current}/answers`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          answers: Object.entries(answers).map(([questionId, selectedOption]) => ({
            question_id: Number(questionId),
            selected_option: selectedOption,
          })),
        }),
      })
      const answerData = await answerResponse.json()
      if (!answerResponse.ok) throw new Error(answerData.detail || 'Unable to save exam answers.')
      const response = await apiRequest(`/api/v1/proctoring/attempt/${attemptRef.current}/submit`, { method: 'POST' })
      const data = await response.json()
      if (!response.ok) throw new Error(data.detail || 'Unable to submit the examination.')
      setSubmitted(data)
      streamRef.current?.getTracks().forEach((track) => track.stop())
      setCameraStream(null)
      faceLandmarkerRef.current?.close()
      faceLandmarkerRef.current = null
      setDetectorReady(false)
    } catch (requestError) {
      setCameraError(requestError instanceof Error ? requestError.message : 'Exam submission failed.')
    } finally {
      setSubmitting(false)
    }
  }, [answers, submitting, submitted])
  useEffect(() => {
    submitRef.current = submitExam
  }, [submitExam])

  useEffect(() => {
    if (!attempt || submitted) return undefined
    const timer = window.setInterval(() => {
      setRemainingSeconds((seconds) => {
        if (seconds <= 1) {
          window.clearInterval(timer)
          window.setTimeout(() => submitRef.current?.(), 0)
          return 0
        }
        return seconds - 1
      })
    }, 1000)
    return () => window.clearInterval(timer)
  }, [attempt, submitted])

  const handleConsent = async (stream) => {
    setCameraError('')
    try {
      await startAttempt(stream)
    } catch (error) {
      stream.getTracks().forEach((track) => track.stop())
      setCameraError(error instanceof Error ? error.message : 'Unable to start monitoring.')
    }
  }

  const formatTime = (seconds) => {
    const minutes = Math.floor(seconds / 60)
    const remainder = seconds % 60
    return `${minutes}:${String(remainder).padStart(2, '0')}`
  }

  return (
    <main className="candidate-layout">
      <header className="exam-header">
        <div>
          <span className="brand-mark">RP</span>
          <strong>Recruitment Assessment</strong>
        </div>
        <div className={`timer ${remainingSeconds < 300 ? 'timer-alert' : ''}`}>
          <span>Time remaining</span>
          <strong>{formatTime(remainingSeconds)}</strong>
        </div>
      </header>

      {submitted ? (
        <section className="submission-card">
          <ShieldCheck size={30} />
          <h1>Examination submitted</h1>
          <p>Your recorded score is <strong>{submitted.final_score}%</strong>. Proctoring flags do not change this score and require human review.</p>
        </section>
      ) : !cameraStream ? (
        <CameraConsent
          onConsent={handleConsent}
          onError={setCameraError}
          exams={exams}
          selectedExamId={selectedExamId}
          setSelectedExamId={setSelectedExamId}
          candidate={candidate}
          setCandidate={setCandidate}
        />
      ) : (
        <div className="exam-grid">
          <aside className="exam-sidebar">
            <section>
              <span className="section-label">Candidate</span>
              <h3>{candidate.candidate_name}</h3>
              <p>{exam?.title}</p>
            </section>
            <section>
              <span className="section-label">Camera status</span>
              <div className="camera-status"><span /> Camera active — frames stay in this browser</div>
            </section>
            <div className="camera-preview">
              <video ref={videoRef} autoPlay muted playsInline aria-label="Live candidate camera preview" />
              <span className="live-label">Live</span>
            </div>
            <section className="warning-section">
              <span className="section-label">Warning counter</span>
              <strong>{warnings.length} / {proctorConfig.warning_threshold}</strong>
              {flagged && <p className="flagged-label">Attempt flagged for review</p>}
              {warnings.length > 0 && (
                <div className="warnings">
                  {[...warnings].reverse().slice(0, 2).map((warning, index) => (
                    <p key={`${warning}-${index}`}>{warning}</p>
                  ))}
                </div>
              )}
            </section>
          </aside>

          <section className="question-panel">
            <div className="question-progress">
              <span>Question {currentQuestion + 1} of {exam.questions.length}</span>
              <div className="progress-track">
                  <span style={{ width: `${((currentQuestion + 1) / exam.questions.length) * 100}%` }} />
              </div>
            </div>
              <h1>{exam.questions[currentQuestion].prompt}</h1>
            <div className="options">
                {exam.questions[currentQuestion].options.map((option, optionIndex) => (
                <label key={option} className={answers[exam.questions[currentQuestion].id] === optionIndex ? 'selected' : ''}>
                  <input
                    type="radio"
                      name={`question-${exam.questions[currentQuestion].id}`}
                      checked={answers[exam.questions[currentQuestion].id] === optionIndex}
                      onChange={() => setAnswers((current) => ({ ...current, [exam.questions[currentQuestion].id]: optionIndex }))}
                  />
                  <span>{option}</span>
                </label>
              ))}
            </div>
            <div className="question-navigation">
              <button
                type="button"
                className="secondary-button"
                disabled={currentQuestion === 0}
                onClick={() => setCurrentQuestion((index) => index - 1)}
              >
                Previous
              </button>
              {currentQuestion < exam.questions.length - 1 ? (
                <button type="button" className="primary-button" onClick={() => setCurrentQuestion((index) => index + 1)}>
                  Next question
                </button>
              ) : (
                <button type="button" className="submit-button" onClick={submitExam} disabled={submitting}>
                  {submitting ? 'Submitting…' : 'Submit examination'}
                </button>
              )}
            </div>
          </section>
        </div>
      )}
      {cameraError && <div className="error-banner" role="alert">{cameraError}</div>}
      {cameraNotice && <div className="monitoring-notice" role="status">{cameraNotice}</div>}
      {attempt && <span className="sr-only">Attempt {attempt.attempt_id}</span>}
      {!cameraStream && !submitted && exams.length === 0 && !cameraError && <div className="empty-state">No active examinations are available yet. Ask the recruiter to publish one.</div>}
    </main>
  )
}
