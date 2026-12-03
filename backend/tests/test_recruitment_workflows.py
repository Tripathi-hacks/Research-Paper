import json
import secrets
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import main as main_module
from app.core.config import Settings, get_settings
from app.core.passwords import hash_password
from app.database.base import Base
from app.database.session import create_database_engine, get_db
from app.main import app
from app.models.proctoring import Candidate, ExamAttempt, ExamStatus, ProctoringEvent
from app.models.recruitment import Exam, User
from scripts.expire_retained_data import expire_retained_data


@pytest.fixture
def client(monkeypatch):
    test_engine = create_database_engine(
        "sqlite://",
        poolclass=StaticPool,
    )
    Base.metadata.create_all(test_engine)
    test_sessions = sessionmaker(bind=test_engine, autoflush=False, expire_on_commit=False)

    def override_get_db():
        with test_sessions() as db:
            yield db

    with test_sessions.begin() as db:
        db.add(
            User(
                email="test-admin@example.com",
                display_name="Test Admin",
                password_hash=hash_password(secrets.token_urlsafe(24)),
                role="admin",
            )
        )
    monkeypatch.setattr(main_module, "engine", test_engine)
    monkeypatch.setattr(main_module, "SessionLocal", test_sessions)
    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    test_engine.dispose()


def test_exam_submission_and_manual_proctor_review(client: TestClient) -> None:
    created = client.post(
        "/api/v1/exams",
        json={
            "title": "Backend basics",
            "description": "A short technical assessment",
            "duration_minutes": 20,
            "questions": [
                {
                    "prompt": "Which approach separates API concerns?",
                    "options": ["Monolith", "Modular routers", "Global state"],
                    "correct_option": 1,
                    "points": 2,
                }
            ],
        },
    )
    assert created.status_code == 201
    exam = created.json()
    assert "correct_option" not in exam["questions"][0]

    started = client.post(
        f"/api/v1/exams/{exam['id']}/start",
        json={
            "candidate": {"candidate_name": "Asha", "email": "asha@example.com"},
            "monitoring_consent": True,
        },
    )
    assert started.status_code == 201
    attempt_id = started.json()["attempt_id"]
    exam_data = client.get(f"/api/v1/proctoring/attempt/{attempt_id}/exam").json()
    question_id = exam_data["questions"][0]["id"]

    saved = client.put(
        f"/api/v1/proctoring/attempt/{attempt_id}/answers",
        json={"answers": [{"question_id": question_id, "selected_option": 1}]},
    )
    assert saved.status_code == 200
    submitted = client.post(f"/api/v1/proctoring/attempt/{attempt_id}/submit")
    assert submitted.status_code == 200
    assert submitted.json()["final_score"] == 100

    flagged_attempt = client.post(
        "/api/v1/proctoring/start",
        json={
            "candidate": {"candidate_name": "Sam", "email": "sam@example.com"},
            "exam_id": exam["id"],
            "monitoring_consent": True,
        },
    ).json()["attempt"]["id"]
    for event_type in ("multiple_faces", "no_face", "multiple_faces_again"):
        response = client.post(
            "/api/v1/proctoring/events",
            json={
                "attempt_id": flagged_attempt,
                "event_type": event_type,
                "event_description": "Test event",
            },
        )
        assert response.status_code == 201
    duplicate = client.post(
        "/api/v1/proctoring/events",
        json={
            "attempt_id": flagged_attempt,
            "event_type": "multiple_faces",
            "event_description": "Continuous event should be deduplicated",
        },
    )
    assert duplicate.json()["deduplicated"] is True
    detail = client.get(f"/api/v1/proctoring/attempt/{flagged_attempt}").json()
    assert detail["attempt"]["total_warnings"] == 3
    assert detail["attempt"]["review_status"] == "pending"

    review = client.post(
        f"/api/v1/proctoring/review/{flagged_attempt}",
        json={"review_decision": "Cleared", "reviewer_notes": "No violation was established."},
    )
    assert review.status_code == 201
    reviewed = client.get(f"/api/v1/proctoring/attempt/{flagged_attempt}").json()
    assert reviewed["attempt"]["review_status"] == "Cleared"
    assert reviewed["reviews"][0]["reviewer_notes"] == "No violation was established."
    assert client.get("/api/v1/proctoring/analytics").json()["separate_cutoff_enabled"] is False


def test_saved_resume_application_and_local_ai_interview(client: TestClient) -> None:
    metadata = [
        {
            "resume_name": "backend-candidate.txt",
            "candidate_name": "Taylor Candidate",
            "candidate_email": "taylor@example.com",
        }
    ]
    response = client.post(
        "/api/v1/resumes/shortlist",
        data={
            "job_title": "Backend Engineer",
            "job_description": "Python FastAPI backend engineer developing HTTP APIs",
            "top_k": "10",
            "alpha": "0.6",
            "persist": "true",
            "candidate_metadata": json.dumps(metadata),
        },
        files=[
            (
                "files",
                ("backend-candidate.txt", b"Python FastAPI backend APIs and PostgreSQL experience", "text/plain"),
            )
        ],
    )
    assert response.status_code == 200
    result = response.json()
    assert result["saved_applications"][0]["candidate_email"] == "taylor@example.com"
    applications = client.get(f"/api/v1/jobs/{result['job_id']}/applications")
    assert applications.status_code == 200
    application_id = applications.json()[0]["id"]

    scheduled = client.post(
        f"/api/v1/applications/{application_id}/interviews",
        json={
            "application_id": application_id,
            "scheduled_at": (datetime.now(timezone.utc) + timedelta(days=1)).isoformat(),
            "duration_minutes": 30,
        },
    )
    assert scheduled.status_code == 201
    token = scheduled.json()["invitation_path"].rsplit("/", 1)[-1]
    invitation = client.get(f"/api/v1/interviews/invitation/{token}").json()
    assert invitation["candidate_name"] == "Taylor Candidate"
    question = invitation["questions"][0]
    answer = client.put(
        f"/api/v1/interviews/invitation/{token}/answers/{question['id']}",
        json={"answer_text": "I built FastAPI services in Python, designed endpoints, reviewed tradeoffs and measured response time improvements."},
    )
    assert answer.status_code == 200
    assert answer.json()["semantic_score"] is not None
    submitted = client.post(f"/api/v1/interviews/invitation/{token}/submit")
    assert submitted.status_code == 200
    assert submitted.json()["status"] == "completed"
    recruiter_review = client.get(f"/api/v1/interviews/{scheduled.json()['id']}")
    assert recruiter_review.status_code == 200
    assert recruiter_review.json()["answers"][0]["answer"]


def test_candidate_jwt_cannot_access_recruiter_routes(client: TestClient, monkeypatch) -> None:
    registered = client.post(
        "/api/v1/auth/register",
        json={
            "email": "candidate-account@example.com",
            "display_name": "Candidate Account",
            "password": "a-very-long-password-123",
        },
    )
    assert registered.status_code == 201
    monkeypatch.setenv("AUTH_ENABLED", "true")
    monkeypatch.setenv("AUTH_JWT_SECRET", "test-only-signing-key-with-at-least-32-chars")
    get_settings.cache_clear()
    try:
        login = client.post(
            "/api/v1/auth/login",
            json={"email": "candidate-account@example.com", "password": "a-very-long-password-123"},
        )
        assert login.status_code == 200
        token = login.json()["access_token"]
        response = client.post(
            "/api/v1/jobs",
            headers={"Authorization": f"Bearer {token}"},
            json={"title": "Restricted job", "description": "This request must be denied to candidates."},
        )
        assert response.status_code == 403
        identity = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert identity.status_code == 200
        assert identity.json()["role"] == "candidate"
    finally:
        monkeypatch.delenv("AUTH_ENABLED")
        monkeypatch.delenv("AUTH_JWT_SECRET")
        get_settings.cache_clear()


def test_retention_redacts_technical_details_without_reclassifying_events() -> None:
    test_engine = create_database_engine(
        "sqlite://",
        poolclass=StaticPool,
    )
    Base.metadata.create_all(test_engine)
    test_sessions = sessionmaker(bind=test_engine, autoflush=False, expire_on_commit=False)
    now = datetime.now(timezone.utc)
    expired_at = now - timedelta(days=400)

    with test_sessions.begin() as db:
        candidate = Candidate(candidate_name="Test Candidate", email="retention@example.com")
        admin = User(
            email="retention-admin@example.com",
            display_name="Test Admin",
            password_hash="disabled-test-hash",
            role="admin",
        )
        db.add(admin)
        db.add(candidate)
        db.flush()
        exam = Exam(title="Retention test", description="Test exam", created_by=admin.id)
        db.add(exam)
        db.flush()
        attempt = ExamAttempt(
            candidate_id=candidate.id,
            exam_id=exam.id,
            start_time=expired_at,
            exam_status=ExamStatus.SUBMITTED,
            monitoring_consent=True,
        )
        db.add(attempt)
        db.flush()
        events = [
            ProctoringEvent(
                attempt_id=attempt.id,
                event_type="camera_detection_error",
                event_description="Sensitive technical details",
                technical_error="private runtime details",
            ),
            ProctoringEvent(
                attempt_id=attempt.id,
                event_type="multiple_faces",
                event_description="Multiple faces detected",
                technical_error=None,
            ),
        ]
        for event in events:
            event.event_timestamp = expired_at
        db.add_all(events)

    with test_sessions.begin() as db:
        counts = expire_retained_data(
            db,
            Settings(data_retention_days=365, resume_text_retention_days=180),
            now=now,
        )
    assert counts == (0, 2)

    with test_sessions() as db:
        technical_event = db.get(ProctoringEvent, events[0].id)
        activity_event = db.get(ProctoringEvent, events[1].id)
        assert technical_event.technical_error == "Technical error details redacted by retention policy"
        assert technical_event.event_type == "camera_detection_error"
        assert activity_event.technical_error is None
        assert activity_event.event_type == "multiple_faces"
        assert technical_event.event_description == "Expired by configured retention policy"

    test_engine.dispose()
