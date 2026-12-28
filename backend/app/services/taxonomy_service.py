import re
import uuid
from datetime import datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy import case, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.security import hash_ip
from app.models.enums import SkillStatus
from app.models.taxonomy import Category, Skill
from app.models.user import User
from app.schemas.taxonomy import AdminSkillReviewRequest, SkillSuggestionCreateRequest
from app.services.audit_service import record_audit_event


def normalize_skill_name(raw: str) -> str:
    return " ".join(raw.lower().split())


def slugify_skill_name(raw: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", raw.lower()).strip("-")[:110] or "skill"


def _validate_optional_category(db: Session, category_id: uuid.UUID | None) -> None:
    if category_id is None:
        return
    exists = db.scalar(
        select(Category.id).where(Category.id == category_id, Category.is_active.is_(True))
    )
    if exists is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid category.")


def suggest_skill(
    db: Session,
    *,
    user: User,
    payload: SkillSuggestionCreateRequest,
    settings: Settings,
    client_ip: str | None,
    request_id: str | None,
) -> Skill:
    _validate_optional_category(db, payload.category_id)
    cleaned_name = " ".join(payload.name.split())
    normalized = normalize_skill_name(cleaned_name)
    slug = slugify_skill_name(cleaned_name)

    existing = db.scalar(
        select(Skill).where((Skill.normalized_name == normalized) | (Skill.slug == slug))
    )
    if existing is not None:
        if existing.status == SkillStatus.APPROVED.value and existing.is_active:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Skill already exists in the catalog.",
            )
        if existing.status == SkillStatus.PENDING.value:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This skill suggestion is already pending admin review.",
            )
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This skill was previously reviewed and cannot be re-submitted.",
        )

    skill = Skill(
        name=cleaned_name,
        normalized_name=normalized,
        slug=slug,
        category_id=payload.category_id,
        status=SkillStatus.PENDING.value,
        is_active=False,
        suggested_by_user_id=user.id,
    )
    db.add(skill)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This skill already exists or is already pending admin review.",
        )

    record_audit_event(
        db,
        actor_user_id=user.id,
        action="SKILL_SUGGESTED",
        target_type="SKILL",
        target_id=skill.id,
        metadata={"normalized_name": normalized},
        ip_hash=hash_ip(client_ip, settings.jwt_secret_key),
        request_id=request_id,
    )
    db.commit()
    db.refresh(skill)
    return skill


def list_my_skill_suggestions(db: Session, user: User) -> list[Skill]:
    return list(
        db.scalars(
            select(Skill)
            .where(Skill.suggested_by_user_id == user.id)
            .order_by(Skill.created_at.desc())
            .limit(100)
        ).all()
    )


def list_admin_skills(db: Session, *, status_filter: SkillStatus | None = None) -> list[Skill]:
    stmt = select(Skill)
    if status_filter is not None:
        stmt = stmt.where(Skill.status == status_filter.value)
        if status_filter == SkillStatus.PENDING:
            stmt = stmt.order_by(Skill.created_at.asc())
        else:
            stmt = stmt.order_by(Skill.name.asc())
    else:
        priority = case(
            (Skill.status == SkillStatus.PENDING.value, 0),
            (Skill.status == SkillStatus.APPROVED.value, 1),
            else_=2,
        )
        stmt = stmt.order_by(priority.asc(), Skill.created_at.asc(), Skill.name.asc())
    return list(db.scalars(stmt.limit(200)).all())


def review_admin_skill(
    db: Session,
    *,
    admin: User,
    skill_id: uuid.UUID,
    payload: AdminSkillReviewRequest,
    settings: Settings,
    client_ip: str | None,
    request_id: str | None,
) -> Skill:
    skill = db.scalar(select(Skill).where(Skill.id == skill_id).with_for_update())
    if skill is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Skill not found.")

    if "category_id" in payload.model_fields_set:
        _validate_optional_category(db, payload.category_id)
        skill.category_id = payload.category_id

    now = datetime.now(timezone.utc)
    skill.status = payload.status
    skill.is_active = payload.status == SkillStatus.APPROVED.value
    skill.reviewed_by_user_id = admin.id
    skill.reviewed_at = now
    skill.review_note = payload.review_note.strip() if payload.review_note else None

    record_audit_event(
        db,
        actor_user_id=admin.id,
        action="SKILL_APPROVED" if payload.status == SkillStatus.APPROVED.value else "SKILL_REJECTED",
        target_type="SKILL",
        target_id=skill.id,
        metadata={"normalized_name": skill.normalized_name, "status": skill.status},
        ip_hash=hash_ip(client_ip, settings.jwt_secret_key),
        request_id=request_id,
    )
    db.commit()
    db.refresh(skill)
    return skill
