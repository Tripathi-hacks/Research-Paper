# AI भर्ती प्लेटफ़ॉर्म — डेवलपर गाइड

यह repository एक AI-आधारित recruitment platform का development prototype है। इसमें Sentence-BERT resume ranking, saved applications, jobs/interviews, candidate exams, consent-based camera monitoring, manual review और analytics शामिल हैं। Frontend और backend अलग-अलग applications/directories हैं; browser से backend तक communication HTTP API के माध्यम से होती है।

> **Development स्थिति:** यह अभी development prototype है, production-ready भर्ती या निगरानी प्रणाली नहीं। नीचे “अभी बाकी” में लिखी सीमाएँ ध्यान से पढ़ें।

## टेक्नोलॉजी

- **Frontend:** React, Vite, Tailwind CSS dependencies
- **Backend:** Python, FastAPI, Pydantic
- **Database:** SQLAlchemy; local development में SQLite, PostgreSQL के लिए psycopg
- **Migrations:** Alembic
- **Resume ranking:** Sentence-BERT semantic embeddings + BM25 hybrid ranking; TF-IDF is returned as an additional lexical signal
- **Default embedding model:** `sentence-transformers/all-MiniLM-L6-v2`
- **Resume formats:** PDF, DOCX, TXT और Markdown
- **Frontend icons:** lucide-react
- **Tests:** pytest

## Folder संरचना

```text
Research Paper/
├── README.md
├── backend/
│   ├── app/
│   │   ├── ai_engine/matching/resume_shortlisting.py
│   │   ├── api/v1/endpoints/
│   │   │   ├── auth.py
│   │   │   ├── proctoring.py
│   │   │   ├── recruitment.py
│   │   │   └── resume_screening.py
│   │   ├── core/                 # settings और JWT authorization
│   │   ├── database/             # SQLAlchemy और Alembic
│   │   ├── models/
│   │   │   ├── proctoring.py
│   │   │   └── recruitment.py
│   │   ├── proctoring_engine/    # warning event policy
│   │   ├── schemas/proctoring.py
│   │   └── main.py
│   ├── tests/
│   ├── requirements.txt
│   ├── .env.example
│   └── alembic.ini
├── frontend/
│   ├── src/app/                 # application shell and routing
│   ├── src/features/            # auth, interviews, proctoring, recruitment, screening
│   ├── src/components/          # shared UI
│   ├── src/services/            # API client
│   ├── src/main.jsx
│   ├── index.html
│   └── package.json
├── docs/research/               # research paper draft
├── infrastructure/
├── scripts/
└── run-backend.ps1              # one-command local backend startup
```

## आवश्यकताएँ

- Windows 10/11
- Python 3.10 या नया
- Node.js LTS और npm
- Camera के लिए आधुनिक browser; localhost या HTTPS आवश्यक
- PostgreSQL केवल तब चाहिए जब SQLite के बजाय PostgreSQL इस्तेमाल करना हो

## पहली बार चलाएँ — Windows PowerShell

### 1. Backend environment और dependencies

```powershell
cd "D:\Research Paper\backend"
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
```

यदि repository में पहले से `venv` मौजूद है, तो नया environment बनाने की बजाय उसका उपयोग करें:

```powershell
cd "D:\Research Paper\backend"
.\venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
```

### 2. Database migration चलाएँ

Default `.env` SQLite इस्तेमाल करता है:

```powershell
cd "D:\Research Paper\backend"
.\.venv\Scripts\alembic.exe upgrade head
```

पहले से मौजूद `venv` उपयोग करने पर:

```powershell
.\venv\Scripts\alembic.exe upgrade head
```

### 3. Backend शुरू करें

```powershell
cd "D:\Research Paper\backend"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

पहले से मौजूद `venv` के लिए `.venv` के बदले `venv` लिखें।

- API health: <http://localhost:8000/api/v1/health>
- Swagger / interactive API docs: <http://localhost:8000/docs>

### 4. Frontend शुरू करें

दूसरे PowerShell terminal में:

```powershell
cd "D:\Research Paper\frontend"
npm install
npm run dev
```

- Candidate exam: <http://localhost:5173/#/exam>
- Recruiter dashboard: <http://localhost:5173/#/dashboard>
- Resume shortlisting: <http://localhost:5173/#/shortlist> (default page)
- नीचे के navigation से recruiter screening, proctoring dashboard और candidate exam views बदले जा सकते हैं।
- Recruiter pages: `#/shortlist` और `#/dashboard`; Candidate assessment: `#/exam`

Frontend, `VITE_API_URL` सेट न होने पर backend को `http://localhost:8000` पर खोजता है। Backend URL बदलने के लिए `frontend/.env.local` में लिखें:

```dotenv
VITE_API_URL=http://localhost:8000
```

### अगली बार चलाने के लिए

Project root से backend एक command में शुरू करें; यह virtual environment और dependencies न होने पर उन्हें बनाएगा/इंस्टॉल करेगा, migrations चलाएगा और API server शुरू करेगा:

```powershell
cd "D:\Research Paper"
.\run-backend.ps1
```

अलग terminal में frontend शुरू करें:

```powershell
cd "D:\Research Paper\frontend"
npm run dev
```

## Resume shortlist — दिए हुए research code का उपयोग

`researchpaper.py` के cleaning, skill extraction, Sentence-BERT embeddings, BM25 weighted hybrid ranking और top-match explanation logic को backend में reusable service में रखा गया है:

- `backend/app/ai_engine/matching/resume_shortlisting.py`
- `POST /api/v1/resumes/shortlist`

यह endpoint PDF, DOCX, TXT और Markdown resumes स्वीकार करता है। Image-only/scanned PDF pages पर local Tesseract OCR इस्तेमाल होता है; OCR page count सीमा और DPI `.env` settings से configure किए जा सकते हैं। OCR से पढ़े गए pages की संख्या results में दिखाई जाती है। एक request में अधिकतम 50 files और हर file अधिकतम 10 MB हो सकती है। Unsupported format या पढ़े न जा सकने वाले document पर request error लौटाती है; ऐसी file को चुपचाप छोड़कर shortlist नहीं बनती।

Ranking formula:

```text
hybrid_score = alpha * sentence_bert_cosine_similarity + (1 - alpha) * normalized_bm25_score
```

Default `alpha=0.6` है, यानी 60% Sentence-BERT semantic similarity और 40% BM25 lexical relevance। Sentence embeddings और job embedding को L2-normalize करके cosine similarity निकाली जाती है। BM25 scores को वर्तमान upload batch के भीतर min-max normalize किया जाता है। TF-IDF अलग explainability signal के रूप में भी लौटता है, लेकिन hybrid formula में शामिल नहीं है। API response में rank, hybrid/dense/TF-IDF/BM25 scores, matched/missing built-in skills और skill coverage मिलते हैं।

Default model पहली shortlist request पर Hugging Face से download होता है और स्थानीय model cache में रखा जाता है। पहली request में network connection और कुछ समय लग सकता है; उसके बाद process model को memory में reuse करता है। Resume text की embeddings backend में local compute होती हैं—model provider को resume content inference के लिए नहीं भेजा जाता। Offline deployment में model को पहले से cache करें या `SENTENCE_TRANSFORMER_MODEL` में local model directory दें। Model load/access विफल होने पर API `503` लौटाती है—TF-IDF-only fallback नहीं करती।

Recruiter frontend में job title, job requirements और resume files भरकर **Analyze & shortlist** चुनें। Files को drag-and-drop या browse किया जा सकता है। Results में hybrid ranking, skill coverage, पाए गए/न पाए गए skills और CSV export शामिल हैं। Minimum-skill-coverage filter results सीमित करता है। Default shortlist page `http://localhost:5173/#/shortlist` है।

Recruiter चाहे तो shortlist submit करते समय **Save this job and applications** चुन सकता है और हर resume के लिए candidate name/email दे सकता है। इस opt-in प्रक्रिया में job, candidate, ranking/skill summary और extracted resume text database में save होते हैं; original resume files केवल memory में process होते हैं। Text `RESUME_TEXT_RETENTION_DAYS` के अनुसार साफ किया जा सकता है। Persistence बंद रखने पर कोई candidate/application record नहीं बनता।

बिना save किए result में candidate label filename से बनता है; resume से name/email स्वतः नहीं निकाले जाते। Saved applications को **Jobs & interviews** screen में खोलकर interview schedule किया जा सकता है।

**Frontend और backend अलग applications हैं:** React app केवल `VITE_API_URL` पर configured FastAPI endpoints को call करती है। Resume parsing/scoring, data validation और proctoring logic backend में ही रहते हैं; React frontend में scoring लागू नहीं है। दोनों applications अलग-अलग deploy की जा सकती हैं—API URL और backend के `CORS_ORIGINS` configure करें।

अलग HTTPS origins पर production deployment में frontend की Content-Security-Policy के `connect-src` में केवल अपने API का exact origin जोड़ें; broad `https:` wildcard न जोड़ें। Backend `CORS_ORIGINS` में भी केवल frontend origin allow करें। Local CSP जानबूझकर third-party MediaPipe/network telemetry को block करती है और inference assets को local bundle/model से load करती है।

> **Match score का अर्थ:** Hybrid score केवल uploaded batch में resumes को rank करने के लिए है; यह hiring probability नहीं है। Skill coverage job description और resume के बीच default built-in skills lexicon के exact keyword matches पर आधारित है—पूरी job requirement का semantic मूल्यांकन नहीं। Lexicon में software/technology skills की सीमित सूची है; नए domain के लिए इसे बढ़ाएँ। `45%` potential-match summary label भी केवल UI का indicative counter है, hiring cutoff नहीं। Recruiter हर resume का स्वयं मूल्यांकन करे।

### PowerShell से API का उदाहरण

एक या अधिक resume files और job description भेजें:

```powershell
$form = @{
  job_description = "Python FastAPI PostgreSQL backend engineer"
  top_k = "10"
  alpha = "0.6"
  files = @(
    Get-Item "D:\Resumes\candidate-one.pdf"
    Get-Item "D:\Resumes\candidate-two.docx"
  )
}
Invoke-RestMethod `
  -Uri "http://localhost:8000/api/v1/resumes/shortlist" `
  -Method Post `
  -Form $form
```

`alpha=1` होने पर ranking पूरी तरह Sentence-BERT semantic similarity पर होगी; `alpha=0` होने पर पूरी तरह BM25 पर। `top_k` 1 से 100 के बीच दें। Recruiter UI सभी अधिकतम 50 uploaded resumes माँगने के लिए `top_k=100` भेजती है।

> **नोट:** Scanned PDF के लिए backend host पर Tesseract OCR और English language data install होना चाहिए। केवल image-only pages OCR होते हैं; अन्य pages से digital text सीधे निकाला जाता है। मूल notebook Colab-केंद्रित है और सीधे web application में import नहीं होती। Notebook के parquet datasets और research/fairness experiments application API में migrate नहीं किए गए हैं।

## Proctoring API

सभी endpoints `/api/v1/proctoring` के अंतर्गत हैं।

| Method | Path | काम |
|---|---|---|
| `POST` | `/start` | Candidate की सहमति के बाद exam attempt शुरू करें |
| `POST` | `/events` | Monitoring event या technical error दर्ज करें |
| `GET` | `/attempt/{attempt_id}` | Attempt, candidate और events देखें |
| `GET` | `/events/{attempt_id}` | Attempt के event records देखें |
| `GET` | `/flagged` | Warning threshold पार करने वाले attempts |
| `GET` | `/normal` | Warning threshold से नीचे वाले attempts |
| `POST` | `/review/{attempt_id}` | Flagged attempt पर reviewer का निर्णय दर्ज करें |
| `GET` | `/analytics` | Group counts, score average/median और review counts |

Attempt शुरू करने के लिए पहले recruiter/admin `/api/v1/exams` से active exam बनाएँ और उसका वास्तविक `exam_id` भेजें। `/start` request का उदाहरण:

```json
{
  "candidate": {
    "candidate_name": "Asha Sharma",
    "email": "asha@example.com"
  },
  "exam_id": 101,
  "monitoring_consent": true
}
```

Event request का उदाहरण:

```json
{
  "attempt_id": 1,
  "event_type": "multiple_faces",
  "confidence_score": 0.85,
  "event_description": "Camera frame में एक से अधिक चेहरे detect हुए।"
}
```

Technical error को suspicious activity से अलग दर्ज करने के लिए `technical_error` भेजें। `confidence_score` वैकल्पिक है और `0` से `1` के बीच होना चाहिए। Detection/model failures अलग technical events हैं।

## Proctoring व्यवहार और privacy

- Camera browser में केवल candidate के स्पष्ट action के बाद मांगा जाता है।
- Candidate interface में consent और camera status दिखता है।
- Camera video/frame backend को upload या database में save नहीं किया जाता; event metadata भेजा जाता है।
- Default warning threshold `3` है; cooldown `15` सेकंड है।
- अलग-अलग event types का लगातार दोहराव cooldown में नया warning नहीं बढ़ाता।
- Threshold पार होने पर attempt review के लिए flag होता है; exam बंद नहीं होता और candidate का score नहीं बदला जाता।
- Flag का अर्थ confirmed violation नहीं है। Reviewer `Cleared`, `Inconclusive`, या `Confirmed Violation` दर्ज कर सकता है।
- Analytics में अलग cutoff लागू नहीं होता; `separate_cutoff_enabled` हमेशा false रहता है।
- Face recognition, emotion detection या demographic inference शामिल नहीं हैं।

Camera केवल candidate की consent और explicit start action के बाद मांगा जाता है। Frontend में local `@mediapipe/tasks-vision` FaceLandmarker और `frontend/public/models/face_landmarker.task` का उपयोग होता है; video frames server पर नहीं भेजे जाते। Multiple faces और configured अवधि तक कोई face न दिखना event के रूप में भेजा जाता है। Continuous event को एक बार गिनने और server-side cooldown/deduplication का प्रयास होता है। Movement या face direction से cheating का निष्कर्ष नहीं निकाला जाता। Browser पर camera के लिए localhost या HTTPS आवश्यक है।

## Environment और authentication

मुख्य settings `backend/.env.example` में हैं:

| Variable | Default | विवरण |
|---|---|---|
| `DATABASE_URL` | `sqlite:///./research_paper.db` | SQLAlchemy database connection |
| `CORS_ORIGINS` | `http://localhost:5173` | Comma-separated allowed frontend origins |
| `PROCTORING_WARNING_THRESHOLD` | `3` | Flag करने के लिए warnings की सीमा |
| `PROCTORING_EVENT_COOLDOWN_SECONDS` | `15` | एक ही event type के बीच cooldown |
| `PROCTORING_NO_FACE_DURATION_SECONDS` | `10` | No-face event से पहले प्रतीक्षा |
| `SENTENCE_TRANSFORMER_MODEL` | `sentence-transformers/all-MiniLM-L6-v2` | Hugging Face model ID या local model directory |
| `RESUME_OCR_ENABLED` | `true` | Scanned PDF pages के लिए local OCR चालू/बंद करें |
| `RESUME_OCR_MAX_PAGES` | `20` | एक PDF में अधिकतम कितने scanned pages OCR होंगे (1–100) |
| `RESUME_OCR_DPI` | `200` | OCR rendering DPI (100–400) |
| `DATA_RETENTION_DAYS` | `365` | पुराने proctoring event विवरण redact करने की अवधि |
| `RESUME_TEXT_RETENTION_DAYS` | `180` | saved application से extracted resume text साफ करने की अवधि |
| `AUTH_ENABLED` | `false` | Development में JWT enforcement बंद |
| `AUTH_JWT_SECRET` | खाली | JWT signing secret; auth चालू होने पर कम-से-कम 32 characters |
| `AUTH_JWT_ALGORITHM` | `HS256` | JWT signing algorithm |
| `AUTH_ACCESS_TOKEN_MINUTES` | `60` | JWT access-token lifetime |
| `BOOTSTRAP_ADMIN_EMAIL` | खाली | वैकल्पिक initial admin account email |
| `BOOTSTRAP_ADMIN_PASSWORD` | खाली | Initial admin password (कम-से-कम 12 characters) |

PostgreSQL उपयोग के लिए `.env` में उदाहरण connection रखें:

```dotenv
DATABASE_URL=postgresql+psycopg://user:password@localhost:5432/recruitment
```

> **सुरक्षा:** Default `AUTH_ENABLED=false` केवल local development के लिए है। इस mode में API development admin identity के रूप में चलती है—इसे public network पर expose न करें। JWT authentication चालू करने के लिए `.env` में `AUTH_ENABLED=true`, कम-से-कम 32-character `AUTH_JWT_SECRET`, और initial admin हेतु `BOOTSTRAP_ADMIN_EMAIL` + `BOOTSTRAP_ADMIN_PASSWORD` दें। App startup पर initial admin बनेगा; admin login के बाद `/api/v1/auth/users` से recruiter/reviewer accounts बना सकता है। Candidate account `/api/v1/auth/register` से बनाया जा सकता है। Production deployment से पहले HTTPS, secret management, rate limits, account recovery/lockout, security review और data access policies लागू करें।

Random signing secret बनाने के लिए backend virtual environment से यह command चलाएँ और output केवल अपने local `.env` में रखें:

```powershell
.\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(48))"
```

## Tests और frontend checks

Backend tests:

```powershell
cd "D:\Research Paper\backend"
.\.venv\Scripts\python.exe -m pytest -q
```

Frontend lint और production build:

```powershell
cd "D:\Research Paper\frontend"
npm run lint
npm run build
```

पुराने saved resume text और proctoring event विवरण redact करने के लिए cleanup script manually चलाएँ या deployment scheduler में रखें:

```powershell
cd "D:\Research Paper\backend"
.\.venv\Scripts\python.exe -m scripts.expire_retained_data
```

`.env` में `RESUME_TEXT_RETENTION_DAYS` और `DATA_RETENTION_DAYS` सेट करें। Script original resume files नहीं हटाती, क्योंकि वे persist नहीं होते; पुराने technical-error संदेश redact होते हैं, event type सुरक्षित रहता है। Candidate profile, application, answers और audit records के लिए अलग retention/deletion policy तय करें।

## Database schema और migrations

वर्तमान migrations में recruitment और exam workflows के लिए ये tables शामिल हैं:

- `candidates`
- `exam_attempts`
- `proctoring_events`
- `proctoring_reviews`
- `users`, `jobs`, `applications`
- `interviews`, `interview_questions`, `interview_answers`
- `exams`, `exam_questions`, `exam_answers`

आगे schema बदलते समय model बदलने के बाद migration बनाएँ और migration file review करें:

```powershell
cd "D:\Research Paper\backend"
.\.venv\Scripts\alembic.exe revision --autogenerate -m "describe change"
.\.venv\Scripts\alembic.exe upgrade head
```

Database tables startup पर SQLAlchemy से भी create होते हैं; deployed databases के schema बदलावों और version control के लिए Alembic migrations को ही source of truth रखें।

## अभी बाकी / महत्त्वपूर्ण सीमाएँ

- Interview invitation link UI से copy/share करें; email और calendar integration शामिल नहीं है। Link bearer secret की तरह सुरक्षित रखें।
- Interview prompts skill-based templates हैं। Candidate answer relevance के लिए local Sentence-BERT similarity/rubric signal दिखता है—यह generative AI interviewer या hiring decision नहीं है।
- Local JWT auth prototype-level है; production-grade account lifecycle, password recovery/MFA, rate limiting, tenant isolation और independent security review अभी आवश्यक हैं।
- UI का skill-coverage filter केवल backend के built-in skill lexicon पर आधारित है; recruiter द्वारा लिखे arbitrary/custom skills अभी extracted/compared नहीं होते।
- Per-resume parse error isolation और larger asynchronous batch processing लागू नहीं हैं; एक खराब resume पूरी batch रोक सकता है।
- Candidate exam MCQ answer keys recruiter बनाता है; assessment integrity, question randomization, accessibility और timing policy को deployment के अनुसार validate करें।
- FaceLandmarker supported model/runtime में ही काम करेगा; camera permission denial, unsupported devices और detector failure पर exam जारी रहता है तथा technical issue UI में दिखता है। वास्तविक browsers/devices पर compatibility परीक्षण करें।
- Retention cleanup script मौजूद है, पर उसे scheduler/cron/Task Scheduler से चलाना admin की deployment responsibility है। Candidate profile, application, answers और audit records के retention/deletion rules अलग से तय करें।
- Event cooldown database query पर आधारित है; high-concurrency multi-worker deployment के लिए atomic transaction/race behavior की load testing और जरूरत पर shared queue/store अभी बाकी है।
- PostgreSQL production setup, backup/restore, migrations, monitoring, accessibility, fairness validation और privacy/legal review deployment से पहले आवश्यक हैं।
- Automated scoring या flagged status को अकेले hiring/rejection निर्णय न बनाएँ। सभी महत्वपूर्ण निर्णयों में human review और fairness validation रखें।

## दूसरे डेवलपर के लिए सुझाया अगला क्रम

1. Local setup चलाकर tests, API docs और frontend verify करें।
2. Resume persistence, job, interview, exam और review workflows को local API/UI से end-to-end जाँचें।
3. PostgreSQL migration, production auth, backup, monitoring और scheduled retention cleanup configure करें।
4. Consent UX, browser camera behavior, event cooldown, audit trail और analytics की integration testing करें।
5. Browser/device compatibility, accessibility, fairness, privacy और security का formal validation करें।
