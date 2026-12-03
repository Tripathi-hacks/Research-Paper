from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field, model_validator

from app.schemas.proctoring import CandidateCreate


class ApplicantMetadata(BaseModel):
    resume_name: str = Field(min_length=1, max_length=255)
    candidate_name: str = Field(min_length=1, max_length=255)
    candidate_email: EmailStr


class JobCreate(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    description: str = Field(min_length=20, max_length=20_000)


class JobRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    description: str
    is_active: bool
    created_at: datetime


class ApplicationRead(BaseModel):
    id: int
    job_id: int
    candidate_id: int
    candidate_name: str
    candidate_email: EmailStr
    resume_name: str
    hybrid_score: float
    semantic_score: float
    bm25_score: float
    skill_coverage: float
    matched_skills: list[str]
    missing_skills: list[str]
    application_status: str
    created_at: datetime


class InterviewSchedule(BaseModel):
    application_id: int = Field(gt=0)
    scheduled_at: datetime
    duration_minutes: int = Field(default=30, ge=10, le=180)


class InterviewQuestionRead(BaseModel):
    id: int
    position: int
    skill: str
    prompt: str
    answer_text: Optional[str] = None
    semantic_score: Optional[float] = None
    feedback: Optional[str] = None


class PublicInterviewRead(BaseModel):
    interview_id: int
    candidate_name: str
    job_title: str
    scheduled_at: datetime
    duration_minutes: int
    status: str
    questions: list[InterviewQuestionRead]


class InterviewAnswerCreate(BaseModel):
    answer_text: str = Field(min_length=1, max_length=10_000)


class InterviewAnswerRead(BaseModel):
    question_id: int
    answer_text: str
    semantic_score: Optional[float] = None
    feedback: str


class ExamQuestionCreate(BaseModel):
    prompt: str = Field(min_length=5, max_length=2000)
    options: list[str] = Field(min_length=2, max_length=6)
    correct_option: int = Field(ge=0)
    points: int = Field(default=1, ge=1, le=100)

    @model_validator(mode="after")
    def correct_option_is_valid(self) -> "ExamQuestionCreate":
        if self.correct_option >= len(self.options):
            raise ValueError("correct_option must refer to an option in the question")
        if any(not option.strip() for option in self.options):
            raise ValueError("Question options cannot be blank")
        return self


class ExamCreate(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    description: str = Field(min_length=1, max_length=5000)
    duration_minutes: int = Field(default=30, ge=5, le=240)
    questions: list[ExamQuestionCreate] = Field(min_length=1, max_length=100)


class ExamLaunchRequest(BaseModel):
    candidate: CandidateCreate
    monitoring_consent: bool

    @model_validator(mode="after")
    def require_consent(self) -> "ExamLaunchRequest":
        if not self.monitoring_consent:
            raise ValueError("Explicit monitoring consent is required to start the attempt.")
        return self


class ExamQuestionPublic(BaseModel):
    id: int
    position: int
    prompt: str
    options: list[str]
    points: int


class ExamRead(BaseModel):
    id: int
    title: str
    description: str
    duration_minutes: int
    questions: list[ExamQuestionPublic]


class ExamAnswerItem(BaseModel):
    question_id: int = Field(gt=0)
    selected_option: int = Field(ge=0)


class ExamAnswerSubmission(BaseModel):
    answers: list[ExamAnswerItem] = Field(max_length=100)
