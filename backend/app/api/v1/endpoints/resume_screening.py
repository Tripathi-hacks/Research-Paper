import json

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai_engine.matching.resume_shortlisting import (
    ResumeOCRPageLimitExceeded,
    ResumeOCRProcessingError,
    ResumeOCRUnavailable,
    SentenceEncoderUnavailable,
    parse_uploaded_resume,
    shortlist_resumes,
)
from app.core.security import AuthIdentity, require_role
from app.database.session import get_db
from app.models.proctoring import Candidate
from app.models.recruitment import Application, Job
from app.schemas.recruitment import ApplicantMetadata


router = APIRouter(prefix="/api/v1/resumes", tags=["resume-screening"])
MAX_RESUME_SIZE_BYTES = 10 * 1024 * 1024


@router.post("/shortlist")
async def shortlist(
    job_description: str = Form(min_length=1),
    job_title: str = Form(default=""),
    top_k: int = Form(default=10, ge=1, le=100),
    alpha: float = Form(default=0.6, ge=0, le=1),
    persist: bool = Form(default=False),
    candidate_metadata: str = Form(default="[]"),
    files: list[UploadFile] = File(...),
    db: Session = Depends(get_db),
    identity: AuthIdentity = Depends(require_role("recruiter", "admin")),
) -> dict:
    if len(files) > 50:
        raise HTTPException(status_code=413, detail="Maximum 50 resumes can be processed per request")

    resumes = []
    for uploaded in files:
        data = await uploaded.read(MAX_RESUME_SIZE_BYTES + 1)
        if len(data) > MAX_RESUME_SIZE_BYTES:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"Resume exceeds 10 MB: {uploaded.filename}",
            )
        try:
            resumes.append(
                parse_uploaded_resume(
                    uploaded.filename or "resume",
                    uploaded.content_type or "application/octet-stream",
                    data,
                )
            )
        except ResumeOCRUnavailable as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except ResumeOCRPageLimitExceeded as exc:
            raise HTTPException(status_code=413, detail=str(exc)) from exc
        except ResumeOCRProcessingError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    try:
        ranked = shortlist_resumes(resumes, job_description, top_k=top_k, alpha=alpha)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except SentenceEncoderUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    response = {
        "job_description": job_description,
        "resume_count": len(resumes),
        "ranked_candidates": ranked,
    }
    if not persist:
        return response
    if not job_title.strip():
        raise HTTPException(status_code=422, detail="A job title is required to save applications")
    if len({resume.name.casefold() for resume in resumes}) != len(resumes):
        raise HTTPException(
            status_code=422,
            detail="Resume filenames must be unique when saving applications",
        )
    try:
        raw_metadata = json.loads(candidate_metadata)
        metadata = [ApplicantMetadata.model_validate(item) for item in raw_metadata]
    except (json.JSONDecodeError, TypeError, ValidationError) as exc:
        raise HTTPException(status_code=422, detail="Candidate metadata is invalid") from exc
    if len(metadata) != len(resumes):
        raise HTTPException(
            status_code=422,
            detail="Provide a candidate name and email for every uploaded resume",
        )
    metadata_by_name = {item.resume_name: item for item in metadata}
    if set(metadata_by_name) != {resume.name for resume in resumes}:
        raise HTTPException(
            status_code=422,
            detail="Candidate metadata filenames must match the uploaded resume filenames",
        )

    job = Job(
        title=job_title.strip(),
        description=job_description.strip(),
        created_by=identity.reviewer_id,
    )
    db.add(job)
    db.flush()
    resume_by_name = {resume.name: resume for resume in resumes}
    result_by_name = {item["resume_name"]: item for item in ranked}
    saved_applications = []
    for resume_name, applicant in metadata_by_name.items():
        candidate_email = str(applicant.candidate_email).strip().lower()
        candidate = db.scalar(
            select(Candidate).where(Candidate.email == candidate_email)
        )
        if candidate is None:
            candidate = Candidate(
                candidate_name=applicant.candidate_name.strip(),
                email=candidate_email,
            )
            db.add(candidate)
            db.flush()
        result = result_by_name[resume_name]
        application = Application(
            job_id=job.id,
            candidate_id=candidate.id,
            resume_name=resume_name,
            resume_text=resume_by_name[resume_name].text,
            hybrid_score=result["hybrid_score"],
            semantic_score=result["dense_score"],
            bm25_score=result["bm25_score"],
            skill_coverage=result["skill_coverage"],
            matched_skills=result["matched_skills"],
            missing_skills=result["missing_skills"],
        )
        db.add(application)
        db.flush()
        saved_applications.append(
            {"application_id": application.id, "candidate_email": candidate_email}
        )
    db.commit()
    response["job_id"] = job.id
    response["saved_applications"] = saved_applications
    return response
