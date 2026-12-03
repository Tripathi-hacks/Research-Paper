import secrets
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai_engine.matching.interview_assistant import (
    SentenceEncoderUnavailable,
    assess_interview_answer,
    build_interview_questions,
)
from app.core.security import AuthIdentity, get_identity, require_role
from app.database.session import get_db
from app.models.proctoring import Candidate, ExamAttempt, ExamStatus
from app.models.recruitment import (
    Application,
    Exam,
    ExamAnswer,
    ExamQuestion,
    Interview,
    InterviewAnswer,
    InterviewQuestion,
    Job,
)
from app.schemas.recruitment import (
    ApplicationRead,
    ExamAnswerSubmission,
    ExamCreate,
    ExamLaunchRequest,
    ExamRead,
    ExamQuestionPublic,
    ExamQuestionCreate,
    InterviewAnswerCreate,
    InterviewAnswerRead,
    InterviewQuestionRead,
    InterviewSchedule,
    JobCreate,
    JobRead,
    PublicInterviewRead,
)


router = APIRouter(prefix="/api/v1", tags=["recruitment"])


def _attempt_for_identity(
    db: Session, attempt_id: int, identity: AuthIdentity
) -> tuple[ExamAttempt, Candidate]:
    attempt = db.get(ExamAttempt, attempt_id)
    if attempt is None:
        raise HTTPException(status_code=404, detail="Exam attempt not found")
    candidate = db.get(Candidate, attempt.candidate_id)
    if candidate is None:
        raise HTTPException(status_code=404, detail="Candidate not found")
    if identity.role == "candidate" and candidate.email.lower() != identity.email.lower():
        raise HTTPException(status_code=403, detail="This attempt does not belong to the authenticated candidate")
    return attempt, candidate


def _exam_read(exam: Exam, questions: list[ExamQuestion]) -> ExamRead:
    return ExamRead(
        id=exam.id,
        title=exam.title,
        description=exam.description,
        duration_minutes=exam.duration_minutes,
        questions=[
            ExamQuestionPublic(
                id=question.id,
                position=question.position,
                prompt=question.prompt,
                options=question.options,
                points=question.points,
            )
            for question in questions
        ],
    )


@router.post("/jobs", response_model=JobRead, status_code=status.HTTP_201_CREATED)
def create_job(
    payload: JobCreate,
    db: Session = Depends(get_db),
    identity: AuthIdentity = Depends(require_role("recruiter", "admin")),
) -> Job:
    job = Job(
        title=payload.title.strip(),
        description=payload.description.strip(),
        created_by=identity.reviewer_id,
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    return job


@router.get("/jobs", response_model=list[JobRead])
def list_jobs(
    db: Session = Depends(get_db),
    _: AuthIdentity = Depends(require_role("recruiter", "admin")),
) -> list[Job]:
    return list(db.scalars(select(Job).order_by(Job.created_at.desc())).all())


@router.get("/interviews")
def list_interviews(
    db: Session = Depends(get_db),
    _: AuthIdentity = Depends(require_role("recruiter", "admin", "reviewer")),
) -> list[dict]:
    rows = db.execute(
        select(Interview, Application, Candidate, Job)
        .join(Application, Interview.application_id == Application.id)
        .join(Candidate, Application.candidate_id == Candidate.id)
        .join(Job, Application.job_id == Job.id)
        .order_by(Interview.scheduled_at.desc())
    ).all()
    return [
        {
            "id": interview.id,
            "candidate_name": candidate.candidate_name,
            "candidate_email": candidate.email,
            "job_title": job.title,
            "scheduled_at": interview.scheduled_at,
            "duration_minutes": interview.duration_minutes,
            "status": interview.status,
            "invitation_path": f"/#/interview/{interview.invitation_token}",
        }
        for interview, application, candidate, job in rows
    ]


@router.get("/jobs/{job_id}/applications", response_model=list[ApplicationRead])
def list_applications(
    job_id: int,
    db: Session = Depends(get_db),
    _: AuthIdentity = Depends(require_role("recruiter", "admin", "reviewer")),
) -> list[ApplicationRead]:
    if db.get(Job, job_id) is None:
        raise HTTPException(status_code=404, detail="Job not found")
    rows = db.execute(
        select(Application, Candidate)
        .join(Candidate, Candidate.id == Application.candidate_id)
        .where(Application.job_id == job_id)
        .order_by(Application.hybrid_score.desc())
    ).all()
    return [
        ApplicationRead(
            id=application.id,
            job_id=application.job_id,
            candidate_id=candidate.id,
            candidate_name=candidate.candidate_name,
            candidate_email=candidate.email,
            resume_name=application.resume_name,
            hybrid_score=application.hybrid_score,
            semantic_score=application.semantic_score,
            bm25_score=application.bm25_score,
            skill_coverage=application.skill_coverage,
            matched_skills=application.matched_skills,
            missing_skills=application.missing_skills,
            application_status=application.application_status,
            created_at=application.created_at,
        )
        for application, candidate in rows
    ]


@router.post("/applications/{application_id}/interviews", status_code=status.HTTP_201_CREATED)
def schedule_interview(
    application_id: int,
    payload: InterviewSchedule,
    db: Session = Depends(get_db),
    identity: AuthIdentity = Depends(require_role("recruiter", "admin")),
) -> dict:
    application = db.get(Application, application_id)
    if application is None:
        raise HTTPException(status_code=404, detail="Application not found")
    scheduled_at = payload.scheduled_at
    if scheduled_at.tzinfo is None:
        raise HTTPException(status_code=422, detail="scheduled_at must include a timezone")
    if scheduled_at <= datetime.now(timezone.utc):
        raise HTTPException(status_code=422, detail="Interview time must be in the future")
    job = db.get(Job, application.job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Application job not found")

    interview = Interview(
        application_id=application.id,
        scheduled_at=scheduled_at,
        duration_minutes=payload.duration_minutes,
        invitation_token=secrets.token_urlsafe(32),
        created_by=identity.reviewer_id,
    )
    db.add(interview)
    db.flush()
    for position, question in enumerate(
        build_interview_questions(
            job.description,
            list(dict.fromkeys(application.matched_skills + application.missing_skills)),
        ),
        start=1,
    ):
        db.add(
            InterviewQuestion(
                interview_id=interview.id,
                position=position,
                skill=question["skill"],
                prompt=question["prompt"],
                evaluation_guide=question["evaluation_guide"],
            )
        )
    application.application_status = "interview_scheduled"
    db.commit()
    db.refresh(interview)
    return {
        "id": interview.id,
        "scheduled_at": interview.scheduled_at,
        "duration_minutes": interview.duration_minutes,
        "status": interview.status,
        "invitation_path": f"/#/interview/{interview.invitation_token}",
        "question_count": len(
            db.scalars(
                select(InterviewQuestion).where(InterviewQuestion.interview_id == interview.id)
            ).all()
        ),
    }


def _get_interview_by_token(db: Session, token: str) -> tuple[Interview, Application, Candidate, Job]:
    row = db.execute(
        select(Interview, Application, Candidate, Job)
        .join(Application, Interview.application_id == Application.id)
        .join(Candidate, Application.candidate_id == Candidate.id)
        .join(Job, Application.job_id == Job.id)
        .where(Interview.invitation_token == token)
    ).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Interview invitation not found")
    return row


@router.get("/interviews/invitation/{token}", response_model=PublicInterviewRead)
def get_interview_invitation(token: str, db: Session = Depends(get_db)) -> PublicInterviewRead:
    interview, _, candidate, job = _get_interview_by_token(db, token)
    questions = db.scalars(
        select(InterviewQuestion)
        .where(InterviewQuestion.interview_id == interview.id)
        .order_by(InterviewQuestion.position)
    ).all()
    answers = {
        answer.question_id: answer
        for answer in db.scalars(
            select(InterviewAnswer)
            .join(InterviewQuestion, InterviewAnswer.question_id == InterviewQuestion.id)
            .where(InterviewQuestion.interview_id == interview.id)
        ).all()
    }
    return PublicInterviewRead(
        interview_id=interview.id,
        candidate_name=candidate.candidate_name,
        job_title=job.title,
        scheduled_at=interview.scheduled_at,
        duration_minutes=interview.duration_minutes,
        status=interview.status,
        questions=[
            InterviewQuestionRead(
                id=question.id,
                position=question.position,
                skill=question.skill,
                prompt=question.prompt,
                answer_text=answers[question.id].answer_text if question.id in answers else None,
                semantic_score=answers[question.id].semantic_score if question.id in answers else None,
                feedback=answers[question.id].feedback if question.id in answers else None,
            )
            for question in questions
        ],
    )


@router.put(
    "/interviews/invitation/{token}/answers/{question_id}",
    response_model=InterviewAnswerRead,
)
def save_interview_answer(
    token: str,
    question_id: int,
    payload: InterviewAnswerCreate,
    db: Session = Depends(get_db),
) -> InterviewAnswerRead:
    interview, _, _, _ = _get_interview_by_token(db, token)
    if interview.status not in {"scheduled", "in_progress"}:
        raise HTTPException(status_code=409, detail="This interview is no longer accepting answers")
    question = db.get(InterviewQuestion, question_id)
    if question is None or question.interview_id != interview.id:
        raise HTTPException(status_code=404, detail="Interview question not found")
    try:
        score, feedback = assess_interview_answer(payload.answer_text, question.evaluation_guide)
    except SentenceEncoderUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    answer = db.scalar(
        select(InterviewAnswer).where(InterviewAnswer.question_id == question.id)
    )
    if answer is None:
        answer = InterviewAnswer(
            question_id=question.id,
            answer_text=payload.answer_text.strip(),
            semantic_score=score,
            feedback=feedback,
        )
        db.add(answer)
    else:
        answer.answer_text = payload.answer_text.strip()
        answer.semantic_score = score
        answer.feedback = feedback
    interview.status = "in_progress"
    db.commit()
    return InterviewAnswerRead(
        question_id=question.id,
        answer_text=answer.answer_text,
        semantic_score=answer.semantic_score,
        feedback=answer.feedback,
    )


@router.post("/interviews/invitation/{token}/submit")
def submit_interview(token: str, db: Session = Depends(get_db)) -> dict:
    interview, _, _, _ = _get_interview_by_token(db, token)
    if interview.status not in {"scheduled", "in_progress"}:
        raise HTTPException(status_code=409, detail="This interview has already been submitted")
    questions = db.scalars(
        select(InterviewQuestion).where(InterviewQuestion.interview_id == interview.id)
    ).all()
    answers = db.scalars(
        select(InterviewAnswer)
        .join(InterviewQuestion, InterviewAnswer.question_id == InterviewQuestion.id)
        .where(InterviewQuestion.interview_id == interview.id)
    ).all()
    if len(answers) != len(questions):
        raise HTTPException(status_code=409, detail="Answer every interview question before submitting")
    interview.status = "completed"
    db.commit()
    return {
        "status": interview.status,
        "answered_questions": len(answers),
        "notice": "Semantic feedback is advisory and does not determine hiring outcomes.",
    }


@router.get("/interviews/{interview_id}")
def get_interview_review(
    interview_id: int,
    db: Session = Depends(get_db),
    _: AuthIdentity = Depends(require_role("recruiter", "admin", "reviewer")),
) -> dict:
    interview = db.get(Interview, interview_id)
    if interview is None:
        raise HTTPException(status_code=404, detail="Interview not found")
    row = db.execute(
        select(Application, Candidate, Job)
        .join(Candidate, Candidate.id == Application.candidate_id)
        .join(Job, Job.id == Application.job_id)
        .where(Application.id == interview.application_id)
    ).one()
    application, candidate, job = row
    questions = db.scalars(
        select(InterviewQuestion)
        .where(InterviewQuestion.interview_id == interview.id)
        .order_by(InterviewQuestion.position)
    ).all()
    answers = {
        answer.question_id: answer
        for answer in db.scalars(
            select(InterviewAnswer)
            .join(InterviewQuestion, InterviewAnswer.question_id == InterviewQuestion.id)
            .where(InterviewQuestion.interview_id == interview.id)
        ).all()
    }
    return {
        "id": interview.id,
        "candidate_name": candidate.candidate_name,
        "candidate_email": candidate.email,
        "job_title": job.title,
        "scheduled_at": interview.scheduled_at,
        "status": interview.status,
        "answers": [
            {
                "question": question.prompt,
                "skill": question.skill,
                "answer": answers[question.id].answer_text if question.id in answers else None,
                "semantic_score": answers[question.id].semantic_score if question.id in answers else None,
                "feedback": answers[question.id].feedback if question.id in answers else None,
            }
            for question in questions
        ],
        "application_score": application.hybrid_score,
        "notice": "Human review is required; semantic scores are not hiring decisions.",
    }


@router.post("/exams", response_model=ExamRead, status_code=status.HTTP_201_CREATED)
def create_exam(
    payload: ExamCreate,
    db: Session = Depends(get_db),
    identity: AuthIdentity = Depends(require_role("recruiter", "admin")),
) -> ExamRead:
    exam = Exam(
        title=payload.title.strip(),
        description=payload.description.strip(),
        duration_minutes=payload.duration_minutes,
        created_by=identity.reviewer_id,
    )
    db.add(exam)
    db.flush()
    for position, question in enumerate(payload.questions, start=1):
        db.add(
            ExamQuestion(
                exam_id=exam.id,
                position=position,
                prompt=question.prompt.strip(),
                options=[option.strip() for option in question.options],
                correct_option=question.correct_option,
                points=question.points,
            )
        )
    db.commit()
    db.refresh(exam)
    questions = db.scalars(
        select(ExamQuestion).where(ExamQuestion.exam_id == exam.id).order_by(ExamQuestion.position)
    ).all()
    return _exam_read(exam, questions)


@router.post("/exams/{exam_id}/start", status_code=status.HTTP_201_CREATED)
def start_exam_attempt(
    exam_id: int,
    payload: ExamLaunchRequest,
    db: Session = Depends(get_db),
    identity: AuthIdentity = Depends(require_role("candidate", "admin")),
) -> dict:
    exam = db.get(Exam, exam_id)
    if exam is None or not exam.is_active:
        raise HTTPException(status_code=404, detail="Exam not found or inactive")
    candidate_email = str(payload.candidate.email).strip().lower()
    if identity.role == "candidate" and candidate_email != identity.email.lower():
        raise HTTPException(status_code=403, detail="Use the email address on your candidate account")
    candidate = db.scalar(select(Candidate).where(Candidate.email == candidate_email))
    if candidate is None:
        candidate = Candidate(
            candidate_name=payload.candidate.candidate_name.strip(),
            email=candidate_email,
        )
        db.add(candidate)
        db.flush()
    attempt = ExamAttempt(
        candidate_id=candidate.id,
        exam_id=exam.id,
        start_time=datetime.now(timezone.utc),
        exam_status=ExamStatus.IN_PROGRESS,
        monitoring_consent=True,
    )
    db.add(attempt)
    db.commit()
    db.refresh(attempt)
    return {
        "attempt_id": attempt.id,
        "candidate_name": candidate.candidate_name,
        "candidate_email": candidate.email,
        "exam_id": exam.id,
        "exam_title": exam.title,
        "duration_minutes": exam.duration_minutes,
        "start_time": attempt.start_time,
    }


@router.get("/exams", response_model=list[ExamRead])
def list_exams(
    db: Session = Depends(get_db),
    _: AuthIdentity = Depends(require_role("candidate", "recruiter", "admin")),
) -> list[ExamRead]:
    exams = db.scalars(select(Exam).where(Exam.is_active.is_(True)).order_by(Exam.id)).all()
    return [
        _exam_read(
            exam,
            db.scalars(
                select(ExamQuestion)
                .where(ExamQuestion.exam_id == exam.id)
                .order_by(ExamQuestion.position)
            ).all(),
        )
        for exam in exams
    ]


@router.get("/proctoring/attempt/{attempt_id}/exam")
def get_attempt_exam(
    attempt_id: int,
    db: Session = Depends(get_db),
    identity: AuthIdentity = Depends(get_identity),
) -> ExamRead:
    attempt, _ = _attempt_for_identity(db, attempt_id, identity)
    exam = db.get(Exam, attempt.exam_id)
    if exam is None or not exam.is_active:
        raise HTTPException(status_code=404, detail="Exam is not available")
    questions = db.scalars(
        select(ExamQuestion)
        .where(ExamQuestion.exam_id == exam.id)
        .order_by(ExamQuestion.position)
    ).all()
    return _exam_read(exam, questions)


@router.put("/proctoring/attempt/{attempt_id}/answers")
def save_exam_answers(
    attempt_id: int,
    payload: ExamAnswerSubmission,
    db: Session = Depends(get_db),
    identity: AuthIdentity = Depends(get_identity),
) -> dict:
    attempt, _ = _attempt_for_identity(db, attempt_id, identity)
    if attempt.exam_status != ExamStatus.IN_PROGRESS:
        raise HTTPException(status_code=409, detail="This exam attempt is not accepting answers")
    exam = db.get(Exam, attempt.exam_id)
    if exam is None:
        raise HTTPException(status_code=404, detail="Exam not found")
    question_ids = {item.question_id for item in payload.answers}
    if len(question_ids) != len(payload.answers):
        raise HTTPException(status_code=422, detail="Each question may appear only once")
    questions = db.scalars(
        select(ExamQuestion).where(
            ExamQuestion.exam_id == exam.id,
            ExamQuestion.id.in_(question_ids),
        )
    ).all()
    if len(questions) != len(question_ids):
        raise HTTPException(status_code=422, detail="An answer references a question outside this exam")
    question_by_id = {question.id: question for question in questions}
    for item in payload.answers:
        question = question_by_id[item.question_id]
        if item.selected_option >= len(question.options):
            raise HTTPException(status_code=422, detail="Selected option does not exist")
        answer = db.scalar(
            select(ExamAnswer).where(
                ExamAnswer.attempt_id == attempt.id,
                ExamAnswer.question_id == question.id,
            )
        )
        is_correct = item.selected_option == question.correct_option
        points = question.points if is_correct else 0
        if answer is None:
            answer = ExamAnswer(
                attempt_id=attempt.id,
                question_id=question.id,
                selected_option=item.selected_option,
                is_correct=is_correct,
                points_awarded=points,
            )
            db.add(answer)
        else:
            answer.selected_option = item.selected_option
            answer.is_correct = is_correct
            answer.points_awarded = points
    db.commit()
    return {"saved_answers": len(payload.answers)}


@router.post("/proctoring/attempt/{attempt_id}/submit")
def submit_exam_attempt(
    attempt_id: int,
    db: Session = Depends(get_db),
    identity: AuthIdentity = Depends(get_identity),
) -> dict:
    attempt, _ = _attempt_for_identity(db, attempt_id, identity)
    if attempt.exam_status != ExamStatus.IN_PROGRESS:
        raise HTTPException(status_code=409, detail="This exam attempt has already ended")
    exam = db.get(Exam, attempt.exam_id)
    if exam is None:
        raise HTTPException(status_code=404, detail="Exam not found")
    questions = db.scalars(select(ExamQuestion).where(ExamQuestion.exam_id == exam.id)).all()
    if not questions:
        raise HTTPException(status_code=409, detail="This exam has no questions")
    answers = db.scalars(
        select(ExamAnswer).where(ExamAnswer.attempt_id == attempt.id)
    ).all()
    earned = sum(answer.points_awarded for answer in answers)
    possible = sum(question.points for question in questions)
    score = round(100 * earned / possible, 2) if possible else 0.0
    attempt.final_score = score
    attempt.exam_status = ExamStatus.SUBMITTED
    attempt.end_time = datetime.now(timezone.utc)
    db.commit()
    return {
        "exam_status": attempt.exam_status,
        "final_score": score,
        "answered_questions": len(answers),
        "total_questions": len(questions),
        "notice": "The score is retained as-is; a proctoring flag does not change it.",
    }
