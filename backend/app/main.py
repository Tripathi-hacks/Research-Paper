from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select
import secrets

from app.core.config import get_settings
from app.core.passwords import hash_password
from app.database.base import Base
from app.database.session import SessionLocal, engine
from app.models import proctoring, recruitment  # noqa: F401
from app.api.v1.endpoints.auth import router as auth_router
from app.api.v1.endpoints.proctoring import router as proctoring_router
from app.api.v1.endpoints.recruitment import router as recruitment_router
from app.api.v1.endpoints.resume_screening import router as resume_screening_router


settings = get_settings()
app = FastAPI(
    title="AI Recruitment Proctoring API",
    version="0.1.0",
    description="Privacy-conscious examination monitoring and manual review API.",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)
app.include_router(proctoring_router)
app.include_router(resume_screening_router)
app.include_router(auth_router)
app.include_router(recruitment_router)


@app.on_event("startup")
def create_database_tables() -> None:
    Base.metadata.create_all(bind=engine)
    if settings.auth_enabled and len(settings.auth_jwt_secret) < 32:
        raise RuntimeError("AUTH_JWT_SECRET must contain at least 32 characters when authentication is enabled")
    if bool(settings.bootstrap_admin_email) != bool(settings.bootstrap_admin_password):
        raise RuntimeError("Configure both BOOTSTRAP_ADMIN_EMAIL and BOOTSTRAP_ADMIN_PASSWORD")

    with SessionLocal() as db:
        if not settings.auth_enabled and db.scalar(
            select(recruitment.User.id).where(
                recruitment.User.email == "local-development@localhost"
            )
        ) is None:
            db.add(
                recruitment.User(
                    email="local-development@localhost",
                    display_name="Local development",
                    password_hash=hash_password(secrets.token_urlsafe(32)),
                    role="admin",
                )
            )
            db.commit()
        if settings.bootstrap_admin_email:
            admin = db.scalar(
                select(recruitment.User).where(
                    recruitment.User.email == settings.bootstrap_admin_email.strip().lower()
                )
            )
            if admin is None:
                db.add(
                    recruitment.User(
                        email=settings.bootstrap_admin_email.strip().lower(),
                        display_name="Recruitment administrator",
                        password_hash=hash_password(settings.bootstrap_admin_password),
                        role="admin",
                    )
                )
                db.commit()
        if settings.auth_enabled and db.scalar(
            select(recruitment.User.id).where(recruitment.User.role == "admin")
        ) is None:
            raise RuntimeError(
                "Authentication is enabled but no admin account exists. Configure bootstrap admin credentials."
            )


@app.get("/api/v1/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
