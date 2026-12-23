import uuid
from datetime import date

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.deps import (
    get_client_ip,
    get_current_user,
    get_optional_user,
    get_request_id,
)
from app.database.session import get_db
from app.models.enums import WorkMode
from app.models.user import User
from app.schemas.auth import MessageResponse
from app.schemas.marketplace import (
    RequirementCreateRequest,
    RequirementResponse,
    RequirementStatusRequest,
    RequirementUpdateRequest,
    ServiceCreateRequest,
    ServiceResponse,
    ServiceStatusRequest,
    ServiceUpdateRequest,
)
from app.schemas.pagination import PaginatedResponse
from app.services import marketplace_service, search_service

services_router = APIRouter(prefix="/experts/me/services", tags=["Expert Services"])
requirements_router = APIRouter(prefix="/requirements", tags=["Requirements"])


@services_router.post("", response_model=ServiceResponse, status_code=status.HTTP_201_CREATED)
def create_service(
    payload: ServiceCreateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ServiceResponse:
    return marketplace_service.create_service(
        db,
        user=current_user,
        payload=payload,
        settings=settings,
        client_ip=get_client_ip(request),
        request_id=get_request_id(request),
    )


@services_router.get("", response_model=list[ServiceResponse])
def list_my_services(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ServiceResponse]:
    return marketplace_service.list_my_services(db, current_user)


@services_router.put("/{service_id}", response_model=ServiceResponse)
def update_service(
    service_id: uuid.UUID,
    payload: ServiceUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ServiceResponse:
    return marketplace_service.update_service(
        db, service_id=service_id, user=current_user, payload=payload
    )


@services_router.patch("/{service_id}/status", response_model=ServiceResponse)
def update_service_status(
    service_id: uuid.UUID,
    payload: ServiceStatusRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ServiceResponse:
    return marketplace_service.update_service_status(
        db, service_id=service_id, user=current_user, new_status=payload.status
    )


@services_router.delete("/{service_id}", response_model=MessageResponse)
def delete_service(
    service_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    marketplace_service.delete_service(db, service_id=service_id, user=current_user)
    return MessageResponse(message="Service removed.")


@requirements_router.get("", response_model=PaginatedResponse[RequirementResponse])
def discover_requirements(
    q: str | None = Query(default=None, max_length=150),
    subject: str | None = Query(default=None, max_length=100),
    category_id: uuid.UUID | None = None,
    skill_id: uuid.UUID | None = None,
    min_budget: int | None = Query(default=None, ge=0),
    max_budget: int | None = Query(default=None, ge=0),
    city: str | None = Query(default=None, max_length=100),
    state: str | None = Query(default=None, max_length=100),
    start_after: date | None = None,
    end_before: date | None = None,
    max_experience_required: int | None = Query(default=None, ge=0, le=50),
    work_mode: WorkMode | None = None,
    sort: str = Query(default="newest", pattern="^(newest|budget_desc|budget_asc|start_date_asc|relevance)$"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=12, ge=1, le=50),
    db: Session = Depends(get_db),
) -> PaginatedResponse[RequirementResponse]:
    return search_service.search_requirements(
        db,
        q=q,
        subject=subject,
        category_id=category_id,
        skill_id=skill_id,
        min_budget=min_budget,
        max_budget=max_budget,
        city=city,
        state=state,
        start_after=start_after,
        end_before=end_before,
        max_experience_required=max_experience_required,
        work_mode=work_mode.value if work_mode else None,
        sort=sort,
        page=page,
        page_size=page_size,
    )


@requirements_router.post("", response_model=RequirementResponse, status_code=status.HTTP_201_CREATED)
def create_requirement(
    payload: RequirementCreateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> RequirementResponse:
    return marketplace_service.create_requirement(
        db,
        user=current_user,
        payload=payload,
        settings=settings,
        client_ip=get_client_ip(request),
        request_id=get_request_id(request),
    )


@requirements_router.get("/me", response_model=list[RequirementResponse])
def list_my_requirements(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[RequirementResponse]:
    return marketplace_service.list_my_requirements(db, current_user)


@requirements_router.get("/{req_id}", response_model=RequirementResponse)
def get_requirement(
    req_id: uuid.UUID,
    viewer: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
) -> RequirementResponse:
    return marketplace_service.get_requirement_detail(db, req_id=req_id, viewer=viewer)


@requirements_router.put("/{req_id}", response_model=RequirementResponse)
def update_requirement(
    req_id: uuid.UUID,
    payload: RequirementUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RequirementResponse:
    return marketplace_service.update_requirement(
        db, req_id=req_id, user=current_user, payload=payload
    )


@requirements_router.patch("/{req_id}/status", response_model=RequirementResponse)
def update_requirement_status(
    req_id: uuid.UUID,
    payload: RequirementStatusRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> RequirementResponse:
    return marketplace_service.update_requirement_status(
        db,
        req_id=req_id,
        user=current_user,
        new_status=payload.status,
        settings=settings,
        client_ip=get_client_ip(request),
        request_id=get_request_id(request),
    )


@requirements_router.delete("/{req_id}", response_model=MessageResponse)
def delete_requirement(
    req_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> MessageResponse:
    marketplace_service.delete_requirement(
        db,
        req_id=req_id,
        user=current_user,
        settings=settings,
        client_ip=get_client_ip(request),
        request_id=get_request_id(request),
    )
    return MessageResponse(message="Requirement removed.")
