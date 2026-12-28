from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.database.session import get_db

router = APIRouter(tags=["System"])


class HealthResponse(BaseModel):
    status: str
    service: str
    environment: str
    version: str
    registration_enabled: bool = True
    email_enabled: bool = True
    storage_enabled: bool = True


class ReadinessResponse(BaseModel):
    status: str
    database: str


@router.get("/health", response_model=HealthResponse, summary="Liveness health check")
def health_check(settings: Settings = Depends(get_settings)) -> HealthResponse:
    return HealthResponse(
        status="ok",
        service=settings.app_name,
        environment=settings.app_env,
        version=settings.app_version,
        registration_enabled=not settings.is_registration_disabled,
        email_enabled=settings.email_provider != "disabled",
        storage_enabled=settings.storage_provider != "disabled",
    )


@router.get("/health/ready", response_model=ReadinessResponse, summary="Database readiness check")
def readiness_check(db: Session = Depends(get_db)) -> ReadinessResponse:
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database is unavailable.",
        )
    return ReadinessResponse(status="ok", database="connected")
