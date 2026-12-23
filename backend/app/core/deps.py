import uuid

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.adapters.email import EmailProvider, build_email_provider
from app.adapters.storage import StorageProvider, build_storage_provider
from app.core.config import Settings, get_settings
from app.core.security import decode_access_token
from app.database.session import get_db
from app.models.user import User, UserRoleGrant

bearer_scheme = HTTPBearer(auto_error=False)


def get_email_provider(settings: Settings = Depends(get_settings)) -> EmailProvider:
    return build_email_provider(settings)


def get_storage_provider(settings: Settings = Depends(get_settings)) -> StorageProvider:
    return build_storage_provider(settings)


def get_client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def get_request_id(request: Request) -> str | None:
    return getattr(request.state, "request_id", None)


def get_active_roles(db: Session, user_id: uuid.UUID) -> list[str]:
    stmt = (
        select(UserRoleGrant.role)
        .where(UserRoleGrant.user_id == user_id, UserRoleGrant.revoked_at.is_(None))
        .order_by(UserRoleGrant.role)
    )
    return list(db.scalars(stmt).all())


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> User:
    if not credentials or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
        )

    try:
        payload = decode_access_token(credentials.credentials, settings)
        user_id = uuid.UUID(str(payload["sub"]))
    except (jwt.PyJWTError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token.",
        )

    user = db.get(User, user_id)
    if user is None or user.deleted_at is not None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Account is unavailable.",
        )
    if user.suspended_at is not None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is suspended.",
        )
    return user


def require_roles(*required_roles: str):
    def dependency(
        current_user: User = Depends(get_current_user),
        db: Session = Depends(get_db),
    ) -> User:
        roles = set(get_active_roles(db, current_user.id))
        if not roles.intersection(required_roles):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions for this action.",
            )
        return current_user

    return dependency
