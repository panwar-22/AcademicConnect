import uuid

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.deps import get_client_ip, get_current_user, get_request_id
from app.database.session import get_db
from app.models.enums import AvailabilityStatus, WorkMode
from app.models.user import User
from app.schemas.expert import (
    ExpertProfilePrivateResponse,
    ExpertProfilePublicResponse,
    ExpertProfileUpsertRequest,
    ExpertSkillsUpdateRequest,
)
from app.schemas.pagination import PaginatedResponse
from app.services import expert_service, search_service

router = APIRouter(prefix="/experts", tags=["Experts"])


@router.get("", response_model=PaginatedResponse[ExpertProfilePublicResponse])
def discover_experts(
    q: str | None = Query(default=None, max_length=150),
    skill_id: uuid.UUID | None = None,
    category_id: uuid.UUID | None = None,
    qualification: str | None = Query(default=None, max_length=100),
    min_experience: int | None = Query(default=None, ge=0, le=70),
    city: str | None = Query(default=None, max_length=100),
    state: str | None = Query(default=None, max_length=100),
    max_fee: int | None = Query(default=None, ge=0),
    availability_status: AvailabilityStatus | None = None,
    work_mode: WorkMode | None = None,
    sort: str = Query(default="newest", pattern="^(newest|experience_desc|fee_asc|fee_desc|relevance)$"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=12, ge=1, le=50),
    db: Session = Depends(get_db),
) -> PaginatedResponse[ExpertProfilePublicResponse]:
    return search_service.search_experts(
        db,
        q=q,
        skill_id=skill_id,
        category_id=category_id,
        qualification=qualification,
        min_experience=min_experience,
        city=city,
        state=state,
        max_fee=max_fee,
        availability_status=availability_status.value if availability_status else None,
        work_mode=work_mode.value if work_mode else None,
        sort=sort,
        page=page,
        page_size=page_size,
    )


@router.post("/profile", response_model=ExpertProfilePrivateResponse, status_code=status.HTTP_201_CREATED)
def create_expert_profile(
    payload: ExpertProfileUpsertRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ExpertProfilePrivateResponse:
    return expert_service.upsert_expert_profile(
        db,
        user=current_user,
        payload=payload,
        settings=settings,
        client_ip=get_client_ip(request),
        request_id=get_request_id(request),
        create_only=True,
    )


@router.get("/me", response_model=ExpertProfilePrivateResponse)
def get_my_profile(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ExpertProfilePrivateResponse:
    return expert_service.get_my_expert_profile(db, current_user)


@router.put("/me", response_model=ExpertProfilePrivateResponse)
def update_my_profile(
    payload: ExpertProfileUpsertRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ExpertProfilePrivateResponse:
    return expert_service.upsert_expert_profile(
        db,
        user=current_user,
        payload=payload,
        settings=settings,
        client_ip=get_client_ip(request),
        request_id=get_request_id(request),
        create_only=False,
    )


@router.put("/me/skills", response_model=ExpertProfilePrivateResponse)
def update_my_skills(
    payload: ExpertSkillsUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ExpertProfilePrivateResponse:
    return expert_service.update_expert_skills(db, user=current_user, skill_ids=payload.skill_ids)


@router.get("/{identifier}", response_model=ExpertProfilePublicResponse)
def get_public_expert_profile(
    identifier: str,
    db: Session = Depends(get_db),
) -> ExpertProfilePublicResponse:
    return expert_service.get_expert_public(db, identifier)
