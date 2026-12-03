from typing import Literal

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.database.session import get_db
from app.models.recruitment import User


bearer_scheme = HTTPBearer(auto_error=False)


class AuthIdentity:
    def __init__(self, subject: str, role: str, reviewer_id: int = 0, email: str = "") -> None:
        self.subject = subject
        self.role = role
        self.reviewer_id = reviewer_id
        self.email = email


def get_identity(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> AuthIdentity:
    settings = get_settings()
    if not settings.auth_enabled:
        return AuthIdentity(
            subject="local-development",
            role="admin",
            reviewer_id=1,
            email="local-development@localhost",
        )
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Bearer authentication required")
    if not settings.auth_jwt_secret:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Authentication secret is not configured")
    try:
        payload = jwt.decode(
            credentials.credentials,
            settings.auth_jwt_secret,
            algorithms=[settings.auth_jwt_algorithm],
        )
    except jwt.PyJWTError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired token") from exc
    role = str(payload.get("role", "candidate"))
    subject = str(payload.get("sub", ""))
    try:
        reviewer_id = int(payload.get("reviewer_id", subject) or 0)
    except (TypeError, ValueError):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token subject")
    identity = AuthIdentity(
        subject=subject,
        role=role,
        reviewer_id=reviewer_id,
        email=str(payload.get("email", "")),
    )
    user = db.get(User, reviewer_id)
    if user is None or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Account is not active")
    if user.role != identity.role or user.email.lower() != identity.email.lower():
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token identity no longer matches the account")
    return identity


def require_role(*roles: Literal["candidate", "reviewer", "recruiter", "admin"]) -> AuthIdentity:
    def dependency(identity: AuthIdentity = Depends(get_identity)) -> AuthIdentity:
        if identity.role not in roles:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient permissions")
        return identity

    return dependency
