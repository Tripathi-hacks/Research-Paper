import pytest
from fastapi.testclient import TestClient
from sqlalchemy import inspect
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import main as main_module
from app.database.base import Base
from app.database.session import create_database_engine, get_db
from app.main import app
from app.models.recruitment import Exam, User


@pytest.fixture
def isolated_client(monkeypatch):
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
                email="proctoring-admin@example.com",
                display_name="Test Admin",
                password_hash="disabled-test-hash",
                role="admin",
            )
        )
    monkeypatch.setattr(main_module, "engine", test_engine)
    monkeypatch.setattr(main_module, "SessionLocal", test_sessions)
    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client, test_sessions
    app.dependency_overrides.clear()
    test_engine.dispose()


def test_all_logical_tables_exist() -> None:
    test_engine = create_database_engine("sqlite://", poolclass=StaticPool)
    Base.metadata.create_all(test_engine)
    inspector = inspect(test_engine)
    assert {"candidates", "exam_attempts", "proctoring_events", "proctoring_reviews"} <= set(
        inspector.get_table_names()
    )
    with test_engine.connect() as connection:
        assert connection.exec_driver_sql("PRAGMA foreign_keys").scalar_one() == 1
    attempt_foreign_keys = inspector.get_foreign_keys("exam_attempts")
    assert any(fk["constrained_columns"] == ["exam_id"] for fk in attempt_foreign_keys)
    review_foreign_keys = inspector.get_foreign_keys("proctoring_reviews")
    assert any(fk["constrained_columns"] == ["reviewer_id"] for fk in review_foreign_keys)
    test_engine.dispose()


def test_monitoring_consent_is_required() -> None:
    from app.schemas.proctoring import ExamAttemptStart

    try:
        ExamAttemptStart(
            candidate={"candidate_name": "Test Candidate", "email": "test@example.com"},
            exam_id=1,
            monitoring_consent=False,
        )
    except ValueError as exc:
        assert "consent" in str(exc).lower()
    else:
        raise AssertionError("Monitoring consent must be required")


def test_start_events_and_three_warning_threshold(isolated_client) -> None:
    client, test_sessions = isolated_client
    missing_exam = client.post(
        "/api/v1/proctoring/start",
        json={
            "candidate": {"candidate_name": "API Test", "email": "api-test@example.com"},
            "exam_id": 404,
            "monitoring_consent": True,
        },
    )
    assert missing_exam.status_code == 404

    with test_sessions.begin() as db:
        admin = db.query(User).filter_by(email="proctoring-admin@example.com").one()
        exam = Exam(title="Test Exam", description="Validation exam", created_by=admin.id)
        db.add(exam)
        db.flush()
        exam_id = exam.id

    started = client.post(
        "/api/v1/proctoring/start",
        json={
            "candidate": {"candidate_name": "API Test", "email": "api-test@example.com"},
            "exam_id": exam_id,
            "monitoring_consent": True,
        },
    )
    assert started.status_code == 201
    attempt_id = started.json()["attempt"]["id"]

    for event_number in range(3):
        response = client.post(
            "/api/v1/proctoring/events",
            json={
                "attempt_id": attempt_id,
                "event_type": f"multiple_faces_{event_number}",
                "confidence_score": 0.95,
                "event_description": "Multiple faces detected",
            },
        )
        assert response.status_code == 201

    detail = client.get(f"/api/v1/proctoring/attempt/{attempt_id}")
    assert detail.status_code == 200
    assert detail.json()["attempt"]["total_warnings"] == 3
    assert detail.json()["attempt"]["review_status"] == "pending"
