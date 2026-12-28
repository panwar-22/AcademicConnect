import uuid

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.deps import get_client_ip, get_current_user, get_request_id
from app.core.rate_limit import rate_limit
from app.database.session import get_db
from app.models.enums import SkillStatus
from app.models.taxonomy import Category, Skill
from app.models.user import User
from app.schemas.taxonomy import (
    CategoryResponse,
    SkillResponse,
    SkillSuggestionCreateRequest,
    SkillSuggestionResponse,
)
from app.services import taxonomy_service

router = APIRouter(tags=["Taxonomy"])


@router.get("/categories", response_model=list[CategoryResponse])
def list_categories(db: Session = Depends(get_db)) -> list[CategoryResponse]:
    rows = db.scalars(
        select(Category).where(Category.is_active.is_(True)).order_by(Category.sort_order, Category.name)
    ).all()
    return [CategoryResponse.model_validate(c) for c in rows]


@router.get("/skills", response_model=list[SkillResponse])
def list_skills(
    q: str | None = Query(default=None, max_length=100),
    category_id: uuid.UUID | None = None,
    db: Session = Depends(get_db),
) -> list[SkillResponse]:
    stmt = select(Skill).where(
        Skill.is_active.is_(True),
        Skill.status == SkillStatus.APPROVED.value,
    )
    if category_id is not None:
        stmt = stmt.where(Skill.category_id == category_id)
    if q and q.strip():
        stmt = stmt.where(Skill.name.ilike(f"%{q.strip()}%"))
    rows = db.scalars(stmt.order_by(Skill.name)).all()
    return [SkillResponse.model_validate(s) for s in rows]


@router.post(
    "/skills/suggestions",
    response_model=SkillSuggestionResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit("skill_suggestions", max_requests=10, window_seconds=60))],
)
def suggest_skill(
    payload: SkillSuggestionCreateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> SkillSuggestionResponse:
    skill = taxonomy_service.suggest_skill(
        db,
        user=current_user,
        payload=payload,
        settings=settings,
        client_ip=get_client_ip(request),
        request_id=get_request_id(request),
    )
    return SkillSuggestionResponse.model_validate(skill)


@router.get("/skills/my-suggestions", response_model=list[SkillSuggestionResponse])
def my_skill_suggestions(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[SkillSuggestionResponse]:
    rows = taxonomy_service.list_my_skill_suggestions(db, current_user)
    return [SkillSuggestionResponse.model_validate(s) for s in rows]
