from datetime import datetime, timezone
from statistics import median

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.config import get_settings
from app.core.security import AuthIdentity, require_role
from app.database.session import get_db
from app.models.proctoring import (
    Candidate,
    ExamAttempt,
    ExamStatus,
    ProctoringEvent,
    ProctoringReview,
    ReviewStatus,
)
from app.models.recruitment import Exam
from app.schemas.proctoring import (
    ExamAttemptRead,
    ExamAttemptStart,
    ProctoringEventCreate,
    ProctoringEventRead,
    ProctoringReviewCreate,
)


router = APIRouter(prefix="/api/v1/proctoring", tags=["proctoring"])
settings = get_settings()


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


@router.get("/config")
def proctoring_config() -> dict:
    return {
        "warning_threshold": settings.proctoring_warning_threshold,
        "event_cooldown_seconds": settings.proctoring_event_cooldown_seconds,
        "no_face_duration_seconds": settings.proctoring_no_face_duration_seconds,
        "recording_enabled": False,
    }


@router.post("/start", status_code=status.HTTP_201_CREATED)
def start_attempt(
    payload: ExamAttemptStart,
    db: Session = Depends(get_db),
    identity: AuthIdentity = Depends(require_role("candidate", "admin")),
) -> dict:
    exam = db.get(Exam, payload.exam_id)
    if exam is None or not exam.is_active:
        raise HTTPException(status_code=404, detail="Exam not found or inactive")
    candidate_email = str(payload.candidate.email).strip().lower()
    if identity.role == "candidate" and candidate_email != identity.email.lower():
        raise HTTPException(status_code=403, detail="Use the email address on your candidate account")
    candidate = db.scalar(select(Candidate).where(Candidate.email == candidate_email))
    if candidate is None:
        candidate = Candidate(
            candidate_name=payload.candidate.candidate_name,
            email=candidate_email,
        )
        db.add(candidate)
        db.flush()

    attempt = ExamAttempt(
        candidate_id=candidate.id,
        exam_id=payload.exam_id,
        start_time=utc_now(),
        exam_status=ExamStatus.IN_PROGRESS,
        review_status=ReviewStatus.NOT_REQUIRED,
        monitoring_consent=True,
    )
    db.add(attempt)
    db.commit()
    db.refresh(attempt)
    return {
        "attempt": ExamAttemptRead.model_validate(attempt),
        "candidate": {
            "id": candidate.id,
            "candidate_name": candidate.candidate_name,
            "email": candidate.email,
            "created_at": candidate.created_at,
        },
    }


@router.post("/events", status_code=status.HTTP_201_CREATED)
def record_event(
    payload: ProctoringEventCreate,
    db: Session = Depends(get_db),
    identity: AuthIdentity = Depends(require_role("candidate", "admin")),
) -> dict:
    attempt = db.get(ExamAttempt, payload.attempt_id)
    if attempt is None:
        raise HTTPException(status_code=404, detail="Exam attempt not found")
    candidate = db.get(Candidate, attempt.candidate_id)
    if identity.role == "candidate" and (
        candidate is None or candidate.email.lower() != identity.email.lower()
    ):
        raise HTTPException(status_code=403, detail="This attempt does not belong to the authenticated candidate")
    if attempt.exam_status != ExamStatus.IN_PROGRESS:
        raise HTTPException(status_code=409, detail="Monitoring is closed for this attempt")

    event_timestamp = utc_now()

    if payload.technical_error:
        event = ProctoringEvent(
            attempt_id=attempt.id,
            event_type=payload.event_type,
            confidence_score=payload.confidence_score,
            event_description=payload.event_description,
            technical_error=payload.technical_error,
        )
        event.event_timestamp = event_timestamp
        db.add(event)
        db.commit()
        db.refresh(event)
        return {"counted": False, "event": ProctoringEventRead.model_validate(event), "warning": None}

    last_event = db.scalar(
        select(ProctoringEvent)
        .where(
            ProctoringEvent.attempt_id == attempt.id,
            ProctoringEvent.event_type == payload.event_type,
            ProctoringEvent.technical_error.is_(None),
        )
        .order_by(ProctoringEvent.event_timestamp.desc())
        .limit(1)
    )
    if last_event is not None:
        last_timestamp = last_event.event_timestamp
        if last_timestamp.tzinfo is None:
            last_timestamp = last_timestamp.replace(tzinfo=timezone.utc)
        elapsed = (event_timestamp - last_timestamp).total_seconds()
        if elapsed < settings.proctoring_event_cooldown_seconds:
            return {"counted": False, "event": None, "warning": None, "deduplicated": True}

    attempt.total_warnings += 1
    warning_number = attempt.total_warnings

    if warning_number < settings.proctoring_warning_threshold:
        warning = (
            "Warning 1: Please remain within the camera frame."
            if warning_number == 1
            else f"Warning {warning_number}: Repeated unusual activity detected. Please follow examination guidelines."
        )
    else:
        warning = "Your examination will continue. Your attempt has been flagged for manual review."
        attempt.review_status = ReviewStatus.PENDING

    event = ProctoringEvent(
        attempt_id=attempt.id,
        event_type=payload.event_type,
        confidence_score=payload.confidence_score,
        warning_number=warning_number,
        event_description=payload.event_description,
        review_status=attempt.review_status,
        technical_error=None,
    )
    event.event_timestamp = event_timestamp
    db.add(event)
    db.commit()
    db.refresh(event)
    return {
        "counted": True,
        "event": ProctoringEventRead.model_validate(event),
        "warning": warning,
        "total_warnings": attempt.total_warnings,
        "flagged": attempt.total_warnings >= settings.proctoring_warning_threshold,
    }


@router.get("/attempt/{attempt_id}")
def get_attempt(
    attempt_id: int,
    db: Session = Depends(get_db),
    identity: AuthIdentity = Depends(require_role("candidate", "reviewer", "admin")),
) -> dict:
    attempt = db.scalar(
        select(ExamAttempt)
        .options(selectinload(ExamAttempt.candidate), selectinload(ExamAttempt.events), selectinload(ExamAttempt.reviews))
        .where(ExamAttempt.id == attempt_id)
    )
    if attempt is None:
        raise HTTPException(status_code=404, detail="Exam attempt not found")
    if identity.role == "candidate" and attempt.candidate.email.lower() != identity.email.lower():
        raise HTTPException(status_code=403, detail="This attempt does not belong to the authenticated candidate")
    return {
        "attempt": ExamAttemptRead.model_validate(attempt),
        "candidate": {
            "id": attempt.candidate.id,
            "candidate_name": attempt.candidate.candidate_name,
            "email": attempt.candidate.email,
        },
        "events": [ProctoringEventRead.model_validate(event) for event in attempt.events],
        "reviews": [
            {
                "id": review.id,
                "reviewer_id": review.reviewer_id,
                "review_decision": review.review_decision,
                "reviewer_notes": review.reviewer_notes,
                "reviewed_at": review.reviewed_at,
            }
            for review in sorted(attempt.reviews, key=lambda item: item.reviewed_at, reverse=True)
        ],
    }


@router.get("/events/{attempt_id}")
def get_events(
    attempt_id: int,
    db: Session = Depends(get_db),
    identity: AuthIdentity = Depends(require_role("candidate", "reviewer", "admin")),
    event_type: str | None = Query(default=None, max_length=64),
) -> list[ProctoringEventRead]:
    attempt = db.get(ExamAttempt, attempt_id)
    if attempt is None:
        raise HTTPException(status_code=404, detail="Exam attempt not found")
    candidate = db.get(Candidate, attempt.candidate_id)
    if identity.role == "candidate" and (
        candidate is None or candidate.email.lower() != identity.email.lower()
    ):
        raise HTTPException(status_code=403, detail="This attempt does not belong to the authenticated candidate")
    statement = select(ProctoringEvent).where(ProctoringEvent.attempt_id == attempt_id)
    if event_type:
        statement = statement.where(ProctoringEvent.event_type == event_type)
    events = db.scalars(statement.order_by(ProctoringEvent.event_timestamp.desc())).all()
    return [ProctoringEventRead.model_validate(event) for event in events]


@router.get("/flagged")
def flagged_attempts(
    db: Session = Depends(get_db),
    _: AuthIdentity = Depends(require_role("reviewer", "admin")),
    exam_id: int | None = Query(default=None),
    review_status: ReviewStatus | None = Query(default=None),
    event_type: str | None = Query(default=None, max_length=64),
    start_after: datetime | None = Query(default=None),
    start_before: datetime | None = Query(default=None),
) -> list[dict]:
    threshold = settings.proctoring_warning_threshold
    statement = (
        select(ExamAttempt)
        .options(selectinload(ExamAttempt.candidate), selectinload(ExamAttempt.events))
        .where(ExamAttempt.total_warnings >= threshold)
        .order_by(ExamAttempt.start_time.desc())
    )
    if exam_id is not None:
        statement = statement.where(ExamAttempt.exam_id == exam_id)
    if review_status is not None:
        statement = statement.where(ExamAttempt.review_status == review_status)
    if start_after is not None:
        statement = statement.where(ExamAttempt.start_time >= start_after)
    if start_before is not None:
        statement = statement.where(ExamAttempt.start_time <= start_before)
    if event_type:
        statement = statement.where(
            ExamAttempt.events.any(ProctoringEvent.event_type == event_type)
        )
    attempts = db.scalars(statement).all()
    return [
        {
            "attempt": ExamAttemptRead.model_validate(attempt),
            "candidate_name": attempt.candidate.candidate_name,
            "candidate_email": attempt.candidate.email,
        }
        for attempt in attempts
    ]


@router.get("/normal")
def normal_attempts(
    db: Session = Depends(get_db),
    _: AuthIdentity = Depends(require_role("reviewer", "admin")),
    exam_id: int | None = Query(default=None),
    event_type: str | None = Query(default=None, max_length=64),
    start_after: datetime | None = Query(default=None),
    start_before: datetime | None = Query(default=None),
) -> list[dict]:
    threshold = settings.proctoring_warning_threshold
    statement = (
        select(ExamAttempt)
        .options(selectinload(ExamAttempt.candidate))
        .where(
            ExamAttempt.total_warnings < threshold,
            ExamAttempt.review_status != ReviewStatus.PENDING,
        )
        .order_by(ExamAttempt.start_time.desc())
    )
    if exam_id is not None:
        statement = statement.where(ExamAttempt.exam_id == exam_id)
    if start_after is not None:
        statement = statement.where(ExamAttempt.start_time >= start_after)
    if start_before is not None:
        statement = statement.where(ExamAttempt.start_time <= start_before)
    if event_type:
        statement = statement.where(
            ExamAttempt.events.any(ProctoringEvent.event_type == event_type)
        )
    attempts = db.scalars(statement).all()
    return [
        {
            "attempt": ExamAttemptRead.model_validate(attempt),
            "candidate_name": attempt.candidate.candidate_name,
            "candidate_email": attempt.candidate.email,
        }
        for attempt in attempts
    ]


@router.post("/review/{attempt_id}", status_code=status.HTTP_201_CREATED)
def review_attempt(
    attempt_id: int,
    payload: ProctoringReviewCreate,
    db: Session = Depends(get_db),
    identity: AuthIdentity = Depends(require_role("reviewer", "admin")),
) -> dict:
    attempt = db.get(ExamAttempt, attempt_id)
    if attempt is None:
        raise HTTPException(status_code=404, detail="Exam attempt not found")
    if attempt.total_warnings < settings.proctoring_warning_threshold:
        raise HTTPException(status_code=409, detail="Only flagged attempts can be manually reviewed")

    review = ProctoringReview(
        attempt_id=attempt.id,
        reviewer_id=identity.reviewer_id,
        review_decision=payload.review_decision,
        reviewer_notes=payload.reviewer_notes,
    )
    attempt.review_status = payload.review_decision
    db.add(review)
    db.commit()
    db.refresh(review)
    return {
        "id": review.id,
        "attempt_id": review.attempt_id,
        "review_decision": review.review_decision,
        "reviewer_notes": review.reviewer_notes,
        "reviewed_at": review.reviewed_at,
    }


@router.get("/analytics")
def analytics(
    db: Session = Depends(get_db),
    _: AuthIdentity = Depends(require_role("reviewer", "admin")),
) -> dict:
    attempts = db.scalars(select(ExamAttempt).options(selectinload(ExamAttempt.candidate))).all()
    threshold = settings.proctoring_warning_threshold
    normal = [attempt for attempt in attempts if attempt.total_warnings < threshold]
    flagged = [attempt for attempt in attempts if attempt.total_warnings >= threshold]
    normal_scores = [attempt.final_score for attempt in normal if attempt.final_score is not None]
    flagged_scores = [attempt.final_score for attempt in flagged if attempt.final_score is not None]

    def stats(scores: list[float]) -> dict:
        return {
            "count": len(scores),
            "average": round(sum(scores) / len(scores), 2) if scores else None,
            "median": round(median(scores), 2) if scores else None,
        }

    confirmed = sum(
        1
        for attempt in attempts
        if attempt.review_status == ReviewStatus.CONFIRMED_VIOLATION
    )
    pending = sum(
        1
        for attempt in attempts
        if attempt.total_warnings >= threshold
        and attempt.review_status == ReviewStatus.PENDING
    )
    return {
        "total_attempts": len(attempts),
        "normal_attempts": len(normal),
        "normal_score_distribution": stats(normal_scores),
        "flagged_attempts": len(flagged),
        "flagged_score_distribution": stats(flagged_scores),
        "pending_manual_reviews": pending,
        "confirmed_violations": confirmed,
        "separate_cutoff_enabled": False,
    }
