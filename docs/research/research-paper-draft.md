# TalentDesk: An AI-Assisted Recruitment and Privacy-Conscious Online Assessment Platform

**Author:** Ragini Roy,Anand Tiwari, Pranshu Chauhan 
**Department / Institution:** SCAT (Galgotias University) 
**Course / Supervisor:** Mrs Monika Jain 
**Date:** Dec 2026

> **Draft note:** This paper describes the current software implementation. Replace bracketed fields with your details. The project does not include a labeled recruitment dataset or a completed benchmark study, so do not present invented accuracy, fairness, latency, or usability measurements as experimental results.

## Abstract

Recruitment teams commonly review resumes, coordinate interviews, and administer assessments using separate tools. This project presents TalentDesk, a web-based prototype that brings these activities together while keeping automated outputs advisory. Its resume-screening workflow extracts text from PDF, DOCX, TXT, and Markdown files, then ranks resumes using a hybrid of Sentence-BERT semantic similarity and BM25 keyword relevance. A built-in skills lexicon provides matched and missing skill indicators. Recruiters can optionally save applications and extracted resume text, manage jobs, schedule skill-oriented interviews, and review candidate responses. The platform also supports timed multiple-choice examinations and consent-based browser monitoring. Face-presence events are detected locally in the candidate’s browser; video frames are not uploaded. Monitoring events can flag an attempt for human review but do not change the exam score or establish misconduct. The application uses a React and Vite frontend, a FastAPI backend, and SQLAlchemy persistence with SQLite as the development default. Automated tests cover selected ranking, OCR, API, exam, and review scenarios. However, the current implementation has not been evaluated on a representative labeled dataset. Consequently, its ranking quality, fairness, scalability, and real-world usability remain to be established through future empirical study.

**Keywords:** recruitment technology, resume ranking, Sentence-BERT, BM25, information retrieval, optical character recognition, online assessment, human-in-the-loop, privacy

## 1. Introduction

Recruitment workflows involve several related tasks: understanding a job description, finding relevant candidates, arranging interviews, and evaluating role-related knowledge. When these tasks are conducted using disconnected systems, recruiters may need to transfer information manually and candidates may face inconsistent processes. Automated text analysis can help organize large collections of resumes, but its output must be interpreted carefully: a similarity score is not a measure of a candidate’s overall ability or suitability.

TalentDesk is a prototype recruitment platform that combines resume screening, job and application management, interview scheduling, candidate examinations, and proctoring-event review in one web application. Its resume ranker combines semantic similarity with lexical relevance. The platform also exposes matched and missing skills to make parts of the ranking easier to inspect. Recruiters can choose whether to persist application data; resume files are processed in memory, while extracted text is retained only when the recruiter explicitly opts in.

Online assessment monitoring is designed around a separate principle: automated signals should support, not replace, human judgment. The browser requests camera access only after the candidate is shown the consent information and explicitly starts the assessment. Local face-presence checks generate event metadata; the video itself is not sent to the backend. A threshold of monitoring events may mark an attempt for review, but it does not change the candidate’s examination score.

This paper describes the system’s problem, design, implementation, algorithms, privacy safeguards, test coverage, and limitations. It does not claim that the prototype has demonstrated improved hiring outcomes or validated fairness.

## 2. Problem Statement

Recruiters need to compare candidate documents with role requirements, but manual review can be time-consuming and difficult to apply consistently across a large batch. Keyword-only search can miss relevant experience expressed using different wording, whereas semantic-only similarity may not provide enough direct evidence of specific required skills. In addition, resume data and examination monitoring involve sensitive personal information and require transparent handling.

The project addresses the engineering problem of building an integrated prototype that:

1. Ranks a bounded batch of resumes using both semantic and lexical evidence.
2. Presents supporting skill-match information rather than only a single score.
3. Supports optional application persistence and downstream recruitment workflows.
4. Provides timed assessments with consent-based, local browser monitoring.
5. Keeps final hiring and proctoring decisions with human reviewers.

The project does **not** solve the broader problem of objectively determining candidate quality. Its scores are retrieval and review aids, not hiring decisions.

## 3. Objectives

- Implement resume text extraction for PDF, DOCX, TXT, and Markdown files.
- Combine Sentence-BERT and BM25 signals into a configurable ranking.
- Provide additional TF-IDF similarity and skills-coverage explanations.
- Support job, application, interview, and assessment workflows.
- Offer local OCR for scanned PDF pages where configured.
- Keep camera analysis in the browser and transmit event metadata rather than video.
- Apply role-aware API access and retain review records for human oversight.
- Identify implementation limitations and define a reproducible evaluation plan.

## 4. Background and Related Methods

### 4.1 Semantic text similarity

Transformer language models such as BERT produce contextual representations of text [1]. Sentence-BERT adapts BERT with siamese and triplet network training to produce sentence embeddings that can be compared efficiently using similarity measures [2]. The project uses a Sentence-Transformers model (`sentence-transformers/all-MiniLM-L6-v2` by default) to encode each cleaned resume and the job description. The generated embeddings are normalized, and their dot product is used as cosine similarity.

Semantic similarity can recognize related wording that does not share exact terms. It should not be interpreted as a probability of job performance: it measures textual similarity under a particular model and preprocessing pipeline.

### 4.2 Lexical information retrieval

BM25 is a probabilistic ranking function that scores documents using query-term frequency, inverse document frequency, and document-length normalization [3]. It provides a lexical relevance signal that complements embedding similarity. In this implementation, tokenized resume text forms the BM25 corpus and the job description supplies query terms. The raw scores are min-max normalized within the current upload batch before combination.

TF-IDF is also calculated as an additional cosine-similarity signal using scikit-learn [4]. It is returned for inspection, but it is **not** part of the hybrid ranking formula.

### 4.3 Optical character recognition

Some PDF resumes contain scanned images instead of selectable text. The application first extracts embedded PDF text. For pages without readable text, configured local Tesseract OCR is used through PyMuPDF. OCR is subject to configurable page-count and resolution limits. This improves support for scanned documents but may introduce recognition errors.

### 4.4 Browser-based face presence

The candidate examination page uses the MediaPipe Tasks Vision Face Landmarker in the browser [5]. The implementation observes face count and absence duration. It does not perform identity recognition, emotion analysis, demographic inference, or gaze-based judgments. Camera frames remain in the browser; event metadata is sent to the backend for audit and review.

## 5. System Design and Architecture

TalentDesk follows a client-server architecture:

1. **Frontend:** React single-page application built with Vite. Feature screens cover authentication, resume screening, recruitment, interviews, examinations, and proctoring review.
2. **REST API:** FastAPI exposes versioned endpoints for authentication, resumes, recruitment, and proctoring. Pydantic schemas validate request and response data.
3. **Application services:** Python modules implement resume parsing and ranking, interview question templates and semantic response feedback, and proctoring event handling.
4. **Persistence:** SQLAlchemy models represent users, jobs, candidates, applications, interviews, questions, answers, examination attempts, proctoring events, and reviews. SQLite is the local-development default; PostgreSQL can be configured.
5. **Schema evolution:** Alembic migrations version database schema changes.
6. **Local inference assets:** Sentence-Transformers runs in the backend process; PDF OCR uses a local Tesseract installation; Face Landmarker runs in the candidate’s browser.

The frontend communicates with the backend over HTTP. The default development API origin is `http://localhost:8000`, and the default frontend origin is `http://localhost:5173`. Backend CORS origins and database settings are configurable through environment variables.

### 5.1 Main workflows

**Resume screening:** A recruiter enters job requirements and uploads resumes. The backend validates file count and size, extracts and cleans text, ranks candidates, and returns score components and skill indicators. Persistence is optional. When enabled, the recruiter supplies candidate names and email addresses, and the backend saves the job, candidate, application summary, and extracted resume text.

**Recruitment and interviews:** Recruiters create jobs, view saved applications, and schedule interviews. Interview prompts are generated from up to five selected or extracted skills using fixed templates. Candidate responses are compared with an evaluation guide using Sentence-BERT embeddings. The displayed score and feedback are semantic relevance signals, not generated assessments or hiring recommendations.

**Examinations and review:** Recruiters create timed multiple-choice exams. Candidates submit answers, and the backend calculates scores. The monitoring workflow records events separately from exam answers. Recruiters can inspect event history and record decisions such as cleared, inconclusive, or confirmed violation.

## 6. Resume Screening Method

### 6.1 Input constraints and parsing

The resume-screening endpoint accepts up to 50 files per request, with a maximum size of 10 MB per file. Supported formats are PDF, DOCX, TXT, and Markdown. Digital PDF text is extracted directly; scanned pages may use OCR if enabled and within the configured page limit. Unsupported files or documents with no readable text produce an error rather than being silently omitted.

The text-cleaning procedure lowercases text, removes characters outside a restricted ASCII-oriented character set (while preserving characters such as `+`, `#`, and periods), collapses repeated whitespace, and trims the result. The impact of this normalization on non-English resumes and specialized symbols has not been empirically evaluated.

### 6.2 Hybrid relevance score

Let \(d_i\) be the cleaned text of resume \(i\), \(q\) the cleaned job description, \(s_i\) the normalized Sentence-BERT cosine similarity, and \(b_i\) the min-max-normalized BM25 score. The application calculates:

\[
H_i = \alpha s_i + (1-\alpha)b_i,\quad 0 \leq \alpha \leq 1.
\]

The default value is \(\alpha=0.6\), giving semantic similarity a weight of 60% and BM25 a weight of 40%. The request may supply another value between zero and one. Results are ordered by descending \(H_i\), with a configurable `top_k` value.

For a batch where every raw BM25 score is equal, the implementation assigns zero to all normalized BM25 values to avoid division by zero. Because BM25 normalization is performed within the uploaded batch, normalized values can change when the batch composition changes. Scores should therefore not be compared as absolute measures across unrelated batches.

### 6.3 Skill indicators

The system has a built-in lexicon of common software and technology skills. It searches the cleaned job description and each resume for lexicon entries using word-boundary-aware matching. Let \(S_q\) be the set of lexicon skills detected in the job description and \(S_i\) the set detected in resume \(i\). Then:

\[
\text{coverage}_i =
\begin{cases}
\frac{|S_i \cap S_q|}{|S_q|}, & |S_q| > 0,\\
0, & |S_q| = 0.
\end{cases}
\]

The response includes matched skills \(S_i \cap S_q\), missing skills \(S_q - S_i\), and skill coverage. These are exact lexicon matches, not a complete semantic evaluation of all job requirements. Custom recruiter-defined skill extraction is not implemented.

### 6.4 Result fields

The shortlist response includes candidate rank, resume filename, hybrid score, semantic score, TF-IDF score, normalized BM25 score, skill coverage, matched and missing skills, and the number of OCR-processed PDF pages. The frontend displays these fields and can export filtered results as CSV.

## 7. Interview and Proctoring Methods

### 7.1 Interview question and answer support

Interview questions are constructed using fixed templates associated with selected role skills; they are not generated by a large language model. At most five skills are selected for a question set. Candidate answers and evaluation guides are encoded with the configured Sentence-Transformers model. Their normalized embedding dot product produces a score in the range [0, 1], with explanatory text assigned using fixed score bands. The interface tells reviewers that answer evidence and depth require human verification.

### 7.2 Consent-based assessment monitoring

Camera access is requested only after the candidate checks a consent box and selects the explicit start action. The local browser model checks for multiple faces and for sustained face absence; the configured default absence interval is 10 seconds. Monitoring events are sent to the API, but video frames are not uploaded or stored by the application.

The backend applies a default warning threshold of three counted events and a default 15-second cooldown for repeated event types. Technical errors are stored separately and do not increment the warning count. Reaching the threshold marks an attempt as pending manual review. It does not terminate the examination, modify its score, or itself prove misconduct. A reviewer records a decision and notes.

## 8. Security, Privacy, and Responsible Use

- Resume files are processed in memory and are not retained as uploaded files. Extracted resume text is saved only when the recruiter opts in to saving applications.
- The default configured retention periods are 180 days for saved resume text and 365 days for proctoring event details; a cleanup script is provided. Production operators must schedule and validate that script.
- Candidate video frames are processed locally in the browser. The backend receives event metadata, not frames.
- API access supports role-based identities for candidate, recruiter, reviewer, and admin workflows. Optional JWT authentication uses bearer tokens, password hashes, token expiry, and role checks. Authentication is disabled by default for local development and must not be exposed as-is on a public network.
- The system provides human review of flagged attempts and makes clear that automated scores and flags are advisory.

These are prototype safeguards, not proof of legal compliance or production security. A deployment needs a privacy impact assessment, explicit organizational policies, secure secret management, HTTPS, access controls, retention enforcement, security testing, and applicable employment/privacy-law review.

## 9. Implementation Technologies

| Layer | Technologies used |
|---|---|
| Frontend | React, React DOM, Vite, JavaScript/JSX, CSS, lucide-react |
| Browser monitoring | `@mediapipe/tasks-vision`, local Face Landmarker model |
| Backend API | Python, FastAPI, Pydantic |
| Persistence | SQLAlchemy, SQLite by default, PostgreSQL supported by configuration |
| Migrations | Alembic |
| Resume and ranking | PyMuPDF, python-docx, Tesseract OCR, Sentence-Transformers, NumPy, scikit-learn TF-IDF/cosine similarity, rank-bm25 |
| Authentication | PyJWT and the project password-hashing utility |
| Testing | pytest, FastAPI TestClient |

The frontend dependency manifest also includes Tailwind CSS and Axios; the current API client uses the browser Fetch API, and styling is primarily defined in the project’s CSS files.

## 10. Testing and Evaluation

### 10.1 Automated test coverage in the repository

The existing tests include scenarios for:

- Ranking a role-relevant resume above an unrelated resume.
- Returning a semantic match for related wording that differs lexically.
- Extracting text from a generated scanned PDF using local OCR.
- Avoiding OCR when a PDF already contains readable text.
- Submitting multiple resumes through the shortlist API.
- Creating and submitting an exam while keeping correct-answer keys out of the candidate-facing question response.
- Recording monitoring events, applying event deduplication/cooldown behavior, flagging an attempt, and saving a human review.
- Saving a resume application and exercising the interview workflow.

These tests verify selected software behaviors. They do not establish hiring accuracy, fairness, accessibility, camera-model reliability, or production performance. Run the test suite in the intended environment and report the actual result and test command in the final submission.

### 10.2 Empirical evaluation still required

No labeled dataset or benchmark results are included with the implementation. A defensible ranking evaluation should use a consented, representative, privacy-reviewed dataset with relevance labels assigned under a documented rubric. Report dataset size, role categories, language distribution, labeling process, disagreement resolution, and train/test separation where applicable.

Recommended information-retrieval metrics include Precision@k, Recall@k, and nDCG@k. Compare at least BM25-only (\(\alpha=0\)), the default hybrid (\(\alpha=0.6\)), and semantic-only (\(\alpha=1\)) configurations using the same queries and candidate sets. Include confidence intervals or repeated-query variation where appropriate.

Also measure end-to-end processing latency, per-file parsing/OCR failures, OCR text quality on a manually checked sample, and memory use for representative batch sizes. For responsible-use analysis, evaluate ranking and error patterns across relevant groups only where lawful, ethically approved, and supported by sufficiently representative data. Do not claim fairness from the absence of demographic inference alone.

**Results to fill in after running a study:**

| Method | Precision@5 | Recall@5 | nDCG@5 | Median latency (s) |
|---|---:|---:|---:|---:|
| BM25 only (\(\alpha=0\)) | [measure] | [measure] | [measure] | [measure] |
| Hybrid (\(\alpha=0.6\)) | [measure] | [measure] | [measure] | [measure] |
| Sentence-BERT only (\(\alpha=1\)) | [measure] | [measure] | [measure] | [measure] |

Do not include this table as results until the measurements have been conducted and the evaluation protocol is documented.

## 11. Limitations

1. The default skill lexicon is limited and focused on software/technology terms. Its coverage score cannot represent every qualification or skill.
2. BM25 scores are normalized within each upload batch, so they are not stable absolute scores across batches.
3. The embedding model and lexical normalization have not been validated on representative resumes, languages, or job families.
4. The project contains no labeled benchmark dataset, validated threshold, or measured evidence of improved recruiter outcomes.
5. Parsing and OCR can fail or introduce errors. A malformed or unreadable resume can prevent the current batch from completing.
6. Interview question templates are deterministic; semantic similarity does not assess factual accuracy, communication quality, or job performance.
7. Browser face detection can produce false positives or fail on some devices and conditions. It cannot determine misconduct.
8. The project is a development prototype. Production authentication lifecycle, rate limiting, tenant isolation, operational monitoring, backup/restore, and high-concurrency event handling need further work.
9. Accessibility, internationalization, device compatibility, legal compliance, and algorithmic fairness require formal evaluation.
10. Retention cleanup is available but must be operated on a schedule; additional data categories need their own retention and deletion policies.

## 12. Future Work

- Build a consented, representative evaluation dataset and publish a reproducible ranking benchmark.
- Extend skill extraction to configurable domain-specific vocabularies and recruiter-defined criteria.
- Evaluate ranking quality and error distributions across roles, languages, and relevant demographic groups with appropriate governance.
- Add robust batch isolation, background processing, and operational metrics for larger workloads.
- Evaluate OCR accuracy and improve handling of non-English and complex-layout resumes.
- Conduct accessibility and browser/device testing for the candidate assessment flow.
- Test camera-model performance under varied lighting, hardware, and network conditions while preserving the no-video-upload design.
- Strengthen production security, tenant isolation, retention automation, database deployment, backups, and incident response.
- Study recruiter usability and candidate experience using approved, transparent research protocols.

## 13. Conclusion

TalentDesk demonstrates an integrated prototype for resume retrieval, recruitment workflows, skill-oriented interview support, timed examinations, and human-reviewed monitoring. Its resume ranker combines contextual Sentence-BERT similarity with BM25 keyword relevance and presents additional TF-IDF and skill-coverage information. It also distinguishes local browser monitoring signals from examination scoring and avoids treating a flag as a final judgment.

The implementation provides a foundation for further study, not evidence that automated hiring decisions are accurate or fair. The next research step is a transparent evaluation using representative data, human relevance judgments, retrieval metrics, operational measurements, and responsible-use analysis. Until such evaluation is completed, the system should be used only as a decision-support prototype with human oversight.

## References

[1] J. Devlin, M.-W. Chang, K. Lee, and K. Toutanova, “BERT: Pre-training of Deep Bidirectional Transformers for Language Understanding,” in *Proceedings of NAACL-HLT*, 2019, pp. 4171–4186. doi: [10.18653/v1/N19-1423](https://doi.org/10.18653/v1/N19-1423).

[2] N. Reimers and I. Gurevych, “Sentence-BERT: Sentence Embeddings using Siamese BERT-Networks,” in *Proceedings of EMNLP-IJCNLP*, 2019, pp. 3982–3992. doi: [10.18653/v1/D19-1410](https://doi.org/10.18653/v1/D19-1410).

[3] S. Robertson and H. Zaragoza, “The Probabilistic Relevance Framework: BM25 and Beyond,” *Foundations and Trends in Information Retrieval*, vol. 3, no. 4, pp. 333–389, 2009. doi: [10.1561/1500000019](https://doi.org/10.1561/1500000019).

[4] C. D. Manning, P. Raghavan, and H. Schütze, *Introduction to Information Retrieval*. Cambridge University Press, 2008.

[5] Google AI Edge, “Face Landmarker guide for web,” MediaPipe documentation. Available: [https://ai.google.dev/edge/mediapipe/solutions/vision/face_landmarker/web_js](https://ai.google.dev/edge/mediapipe/solutions/vision/face_landmarker/web_js). Accessed: [insert date].

[6] FastAPI, “FastAPI documentation.” Available: [https://fastapi.tiangolo.com/](https://fastapi.tiangolo.com/). Accessed: [insert date].

[7] SQLAlchemy, “SQLAlchemy documentation.” Available: [https://docs.sqlalchemy.org/](https://docs.sqlalchemy.org/). Accessed: [insert date].

## Before Submission

- Replace all author/institution/date placeholders.
- Confirm each feature description against the version of the project you submit.
- Run backend tests and insert only actual test results.
- Conduct and document the proposed empirical evaluation before making performance claims.
- Verify citation formatting against your department’s required style (IEEE, APA, or another style).
- Add figures such as an architecture diagram, resume-ranking workflow, and database entity-relationship diagram if required.
