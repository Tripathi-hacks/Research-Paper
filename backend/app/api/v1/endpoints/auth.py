from datetime import datetime, timedelta, timezone

import jwt
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.passwords import hash_password, verify_password
from app.core.security import AuthIdentity, get_identity, require_role
from app.database.session import get_db
from app.models.recruitment import User
from app.schemas.auth import (
    AdminCreateUserRequest,
    LoginRequest,
    RegisterRequest,
    TokenResponse,
    UserRead,
)


router = APIRouter(prefix="/api/v1/auth", tags=["authentication"])


@router.get("/config")
def auth_config() -> dict[str, bool]:
    return {"authentication_enabled": get_settings().auth_enabled}


@router.post("/register", response_model=UserRead, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, db: Session = Depends(get_db)) -> User:
    email = str(payload.email).strip().lower()
    if db.scalar(select(User.id).where(User.email == email)) is not None:
        raise HTTPException(status_code=409, detail="An account with this email already exists")
    user = User(
        email=email,
        display_name=payload.display_name.strip(),
        password_hash=hash_password(payload.password),
        role="candidate",
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@router.post("/users", response_model=UserRead, status_code=status.HTTP_201_CREATED)
def create_staff_user(
    payload: AdminCreateUserRequest,
    db: Session = Depends(get_db),
    _: AuthIdentity = Depends(require_role("admin")),
) -> User:
    email = str(payload.email).strip().lower()
    if db.scalar(select(User.id).where(User.email == email)) is not None:
        raise HTTPException(status_code=409, detail="An account with this email already exists")
    user = User(
        email=email,
        display_name=payload.display_name.strip(),
        password_hash=hash_password(payload.password),
        role=payload.role,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> TokenResponse:
    email = str(payload.email).strip().lower()
    user = db.scalar(select(User).where(User.email == email))
    if user is None or not user.is_active or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password")

    settings = get_settings()
    if not settings.auth_jwt_secret:
        raise HTTPException(status_code=503, detail="AUTH_JWT_SECRET must be configured before login")
    expires_in = settings.auth_access_token_minutes * 60
    now = datetime.now(timezone.utc)
    token = jwt.encode(
        {
            "sub": str(user.id),
            "email": user.email,
            "role": user.role,
            "reviewer_id": user.id,
            "iat": now,
            "exp": now + timedelta(seconds=expires_in),
        },
        settings.auth_jwt_secret,
        algorithm=settings.auth_jwt_algorithm,
    )
    return TokenResponse(
        access_token=token,
        expires_in=expires_in,
        user=UserRead.model_validate(user),
    )


@router.get("/me", response_model=UserRead | dict)
def current_user(
    identity: AuthIdentity = Depends(get_identity),
    db: Session = Depends(get_db),
) -> UserRead | dict:
    if identity.subject == "local-development":
        return {
            "id": 1,
            "email": "local-development@localhost",
            "display_name": "Local development",
            "role": "admin",
            "is_active": True,
            "created_at": datetime.now(timezone.utc),
        }
    user = db.get(User, identity.reviewer_id)
    if user is None or not user.is_active:
        raise HTTPException(status_code=401, detail="Account is not active")
    return UserRead.model_validate(user)
