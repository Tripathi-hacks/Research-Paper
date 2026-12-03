from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field, model_validator

from app.models.proctoring import ExamStatus, ReviewStatus


class CandidateCreate(BaseModel):
    candidate_name: str = Field(min_length=1, max_length=255)
    email: EmailStr


class CandidateRead(CandidateCreate):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: datetime


class ExamAttemptStart(BaseModel):
    candidate: CandidateCreate
    exam_id: int = Field(gt=0)
    monitoring_consent: bool

    @model_validator(mode="after")
    def consent_required(self) -> "ExamAttemptStart":
        if not self.monitoring_consent:
            raise ValueError("Explicit monitoring consent is required to start the attempt.")
        return self


class ExamAttemptRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    candidate_id: int
    exam_id: int
    start_time: datetime
    end_time: Optional[datetime] = None
    exam_status: ExamStatus
    total_warnings: int
    review_status: ReviewStatus
    monitoring_consent: bool
    final_score: Optional[float] = None


class ProctoringEventCreate(BaseModel):
    attempt_id: int = Field(gt=0)
    event_type: str = Field(min_length=1, max_length=64)
    confidence_score: Optional[float] = Field(default=None, ge=0, le=1)
    event_description: str = Field(min_length=1, max_length=2000)
    technical_error: Optional[str] = Field(default=None, max_length=2000)
    event_timestamp: Optional[datetime] = None


class ProctoringEventRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    attempt_id: int
    event_type: str
    event_timestamp: datetime
    confidence_score: Optional[float] = None
    warning_number: Optional[int] = None
    event_description: str
    review_status: ReviewStatus
    technical_error: Optional[str] = None


class ProctoringReviewCreate(BaseModel):
    review_decision: ReviewStatus
    reviewer_notes: str = Field(min_length=1, max_length=5000)

    @model_validator(mode="after")
    def reject_pending_decision(self) -> "ProctoringReviewCreate":
        if self.review_decision not in {
            ReviewStatus.CLEARED,
            ReviewStatus.INCONCLUSIVE,
            ReviewStatus.CONFIRMED_VIOLATION,
        }:
            raise ValueError("A manual review decision must be Cleared, Inconclusive, or Confirmed Violation.")
        return self


class ProctoringReviewRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    attempt_id: int
    reviewer_id: int
    review_decision: ReviewStatus
    reviewer_notes: str
    reviewed_at: datetime
