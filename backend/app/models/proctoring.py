from datetime import datetime
from enum import Enum
from typing import Optional

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


class ExamStatus(str, Enum):
    SCHEDULED = "scheduled"
    IN_PROGRESS = "in_progress"
    SUBMITTED = "submitted"
    EXPIRED = "expired"
    CANCELLED = "cancelled"


class ReviewStatus(str, Enum):
    NOT_REQUIRED = "not_required"
    PENDING = "pending"
    CLEARED = "Cleared"
    INCONCLUSIVE = "Inconclusive"
    CONFIRMED_VIOLATION = "Confirmed Violation"


class Candidate(Base):
    __tablename__ = "candidates"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, init=False)
    candidate_name: Mapped[str] = mapped_column(String(255), nullable=False)
    email: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, init=False
    )
    exam_attempts: Mapped[list["ExamAttempt"]] = relationship(
        back_populates="candidate", default_factory=list, cascade="all, delete-orphan"
    )


class ExamAttempt(Base):
    __tablename__ = "exam_attempts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, init=False)
    candidate_id: Mapped[int] = mapped_column(ForeignKey("candidates.id", ondelete="CASCADE"), nullable=False)
    exam_id: Mapped[int] = mapped_column(ForeignKey("exams.id", ondelete="RESTRICT"), nullable=False)
    start_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    end_time: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True, default=None)
    exam_status: Mapped[ExamStatus] = mapped_column(String(32), default=ExamStatus.SCHEDULED)
    total_warnings: Mapped[int] = mapped_column(Integer, default=0)
    review_status: Mapped[ReviewStatus] = mapped_column(
        String(32), default=ReviewStatus.NOT_REQUIRED
    )
    monitoring_consent: Mapped[bool] = mapped_column(Boolean, default=False)
    final_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True, default=None)

    candidate: Mapped["Candidate"] = relationship(back_populates="exam_attempts", default=None)
    exam: Mapped["Exam"] = relationship(back_populates="attempts", default=None)
    events: Mapped[list["ProctoringEvent"]] = relationship(
        back_populates="attempt", default_factory=list, cascade="all, delete-orphan"
    )
    reviews: Mapped[list["ProctoringReview"]] = relationship(
        back_populates="attempt", default_factory=list, cascade="all, delete-orphan"
    )


class ProctoringEvent(Base):
    __tablename__ = "proctoring_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, init=False)
    attempt_id: Mapped[int] = mapped_column(ForeignKey("exam_attempts.id", ondelete="CASCADE"), nullable=False)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    event_timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, init=False
    )
    event_description: Mapped[str] = mapped_column(Text, nullable=False)
    confidence_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True, default=None)
    warning_number: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, default=None)
    review_status: Mapped[ReviewStatus] = mapped_column(String(32), default=ReviewStatus.PENDING)
    technical_error: Mapped[Optional[str]] = mapped_column(Text, nullable=True, default=None)

    attempt: Mapped["ExamAttempt"] = relationship(back_populates="events", default=None)


class ProctoringReview(Base):
    __tablename__ = "proctoring_reviews"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, init=False)
    attempt_id: Mapped[int] = mapped_column(ForeignKey("exam_attempts.id", ondelete="CASCADE"), nullable=False)
    reviewer_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    review_decision: Mapped[ReviewStatus] = mapped_column(String(32), nullable=False)
    reviewer_notes: Mapped[str] = mapped_column(Text, nullable=False)
    reviewed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, init=False
    )

    attempt: Mapped["ExamAttempt"] = relationship(back_populates="reviews", default=None)
    reviewer: Mapped["User"] = relationship(back_populates="proctoring_reviews", default=None)
