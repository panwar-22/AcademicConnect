import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models.taxonomy import Category, Skill
from app.schemas.taxonomy import CategoryResponse, SkillResponse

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
    stmt = select(Skill).where(Skill.is_active.is_(True))
    if category_id is not None:
        stmt = stmt.where(Skill.category_id == category_id)
    if q and q.strip():
        stmt = stmt.where(Skill.name.ilike(f"%{q.strip()}%"))
    rows = db.scalars(stmt.order_by(Skill.name)).all()
    return [SkillResponse.model_validate(s) for s in rows]
