import uuid
from datetime import date, datetime
from zoneinfo import ZoneInfo

from sqlalchemy import exists, func, or_, select, union
from sqlalchemy.orm import Session

from app.models.enums import RequirementStatus, ServiceStatus, VerificationStatus
from app.models.expert import ExpertProfile, ExpertSkill
from app.models.marketplace import ExpertService, Requirement, RequirementSkill
from app.models.organization import Organization
from app.models.user import User
from app.models.verification import VerificationClaim
from app.schemas.expert import ExpertProfilePublicResponse
from app.schemas.marketplace import RequirementResponse
from app.schemas.pagination import PaginatedResponse
from app.services.expert_service import serialize_experts_public_batch
from app.services.marketplace_service import serialize_requirements_batch


def _requirement_tsvector():
    doc = (
        func.coalesce(Requirement.title, "")
        + " "
        + func.coalesce(Requirement.subject, "")
        + " "
        + func.coalesce(Requirement.description, "")
        + " "
        + func.coalesce(Requirement.qualification_required, "")
        + " "
        + func.coalesce(Requirement.city, "")
        + " "
        + func.coalesce(Requirement.state, "")
    )
    return func.to_tsvector("english", doc)


def search_experts(
    db: Session,
    *,
    q: str | None = None,
    skill_id: uuid.UUID | None = None,
    category_id: uuid.UUID | None = None,
    qualification: str | None = None,
    min_experience: int | None = None,
    city: str | None = None,
    state: str | None = None,
    max_fee: int | None = None,
    availability_status: str | None = None,
    work_mode: str | None = None,
    sort: str = "newest",
    page: int = 1,
    page_size: int = 12,
) -> PaginatedResponse[ExpertProfilePublicResponse]:
    stmt = (
        select(ExpertProfile, User)
        .join(User, User.id == ExpertProfile.user_id)
        .where(
            ExpertProfile.deleted_at.is_(None),
            ExpertProfile.is_public.is_(True),
            User.deleted_at.is_(None),
            User.is_active.is_(True),
            User.suspended_at.is_(None),
        )
    )

    ts_query = None
    cleaned_q = q.strip() if q and q.strip() else None
    if cleaned_q:
        ts_query = func.websearch_to_tsquery("english", cleaned_q)
        by_text = select(ExpertProfile.id).where(ExpertProfile.search_vector.op("@@")(ts_query))
        by_name = (
            select(ExpertProfile.id)
            .join(User, User.id == ExpertProfile.user_id)
            .where(User.full_name.ilike(f"%{cleaned_q}%"))
        )
        stmt = stmt.where(ExpertProfile.id.in_(union(by_text, by_name)))

    if skill_id is not None:
        sub = select(ExpertSkill.expert_profile_id).where(ExpertSkill.skill_id == skill_id)
        stmt = stmt.where(ExpertProfile.id.in_(sub))

    if category_id is not None:
        sub = select(ExpertService.expert_profile_id).where(
            ExpertService.category_id == category_id,
            ExpertService.status == ServiceStatus.PUBLISHED.value,
            ExpertService.deleted_at.is_(None),
        )
        stmt = stmt.where(ExpertProfile.id.in_(sub))

    if qualification and qualification.strip():
        stmt = stmt.where(ExpertProfile.qualification.ilike(f"%{qualification.strip()}%"))
    if min_experience is not None:
        stmt = stmt.where(ExpertProfile.years_experience >= min_experience)
    if city and city.strip():
        stmt = stmt.where(ExpertProfile.city.ilike(f"%{city.strip()}%"))
    if state and state.strip():
        stmt = stmt.where(ExpertProfile.state.ilike(f"%{state.strip()}%"))
    if max_fee is not None:
        stmt = stmt.where(
            or_(ExpertProfile.expected_fee.is_(None), ExpertProfile.expected_fee <= max_fee)
        )
    if availability_status:
        stmt = stmt.where(ExpertProfile.availability_status == availability_status)
    if work_mode:
        stmt = stmt.where(ExpertProfile.work_mode == work_mode)

    count_stmt = select(func.count()).select_from(stmt.subquery())
    total = int(db.scalar(count_stmt) or 0)

    if sort == "experience_desc":
        stmt = stmt.order_by(ExpertProfile.years_experience.desc(), ExpertProfile.created_at.desc())
    elif sort == "fee_asc":
        stmt = stmt.order_by(ExpertProfile.expected_fee.asc().nulls_last(), ExpertProfile.created_at.desc())
    elif sort == "fee_desc":
        stmt = stmt.order_by(ExpertProfile.expected_fee.desc().nulls_last(), ExpertProfile.created_at.desc())
    elif sort == "relevance" and ts_query is not None:
        stmt = stmt.order_by(
            func.ts_rank(
                func.coalesce(ExpertProfile.search_vector, func.to_tsvector("english", "")),
                ts_query,
            ).desc(),
            ExpertProfile.created_at.desc(),
        )
    else:
        stmt = stmt.order_by(ExpertProfile.created_at.desc())

    offset = (page - 1) * page_size
    rows = db.execute(stmt.offset(offset).limit(page_size)).all()
    items = serialize_experts_public_batch(db, [(expert, owner) for expert, owner in rows])
    return PaginatedResponse.build(items=items, total=total, page=page, page_size=page_size)


def search_requirements(
    db: Session,
    *,
    q: str | None = None,
    subject: str | None = None,
    category_id: uuid.UUID | None = None,
    skill_id: uuid.UUID | None = None,
    min_budget: int | None = None,
    max_budget: int | None = None,
    city: str | None = None,
    state: str | None = None,
    start_after: date | None = None,
    end_before: date | None = None,
    max_experience_required: int | None = None,
    work_mode: str | None = None,
    sort: str = "newest",
    page: int = 1,
    page_size: int = 12,
) -> PaginatedResponse[RequirementResponse]:
    today_ist = datetime.now(ZoneInfo("Asia/Kolkata")).date()
    verified_org = exists().where(
        VerificationClaim.organization_id == Requirement.organization_id,
        VerificationClaim.claim_type == Organization.org_kind,
        VerificationClaim.status == VerificationStatus.VERIFIED.value,
    )
    stmt = (
        select(Requirement)
        .join(Organization, Organization.id == Requirement.organization_id)
        .where(
            Requirement.deleted_at.is_(None),
            Requirement.status == RequirementStatus.PUBLISHED.value,
            Organization.deleted_at.is_(None),
            verified_org,
            or_(
                Requirement.application_deadline.is_(None),
                Requirement.application_deadline >= today_ist,
            ),
        )
    )

    ts_query = None
    cleaned_q = q.strip() if q and q.strip() else None
    if cleaned_q:
        ts_query = func.websearch_to_tsquery("english", cleaned_q)
        stmt = stmt.where(
            or_(
                _requirement_tsvector().op("@@")(ts_query),
                Requirement.title.ilike(f"%{cleaned_q}%"),
                Requirement.subject.ilike(f"%{cleaned_q}%"),
            )
        )

    if subject and subject.strip():
        stmt = stmt.where(Requirement.subject.ilike(f"%{subject.strip()}%"))
    if category_id is not None:
        stmt = stmt.where(Requirement.category_id == category_id)
    if skill_id is not None:
        sub = select(RequirementSkill.requirement_id).where(RequirementSkill.skill_id == skill_id)
        stmt = stmt.where(Requirement.id.in_(sub))
    if min_budget is not None:
        stmt = stmt.where(
            or_(Requirement.budget_max.is_(None), Requirement.budget_max >= min_budget)
        )
    if max_budget is not None:
        stmt = stmt.where(
            or_(Requirement.budget_min.is_(None), Requirement.budget_min <= max_budget)
        )
    if city and city.strip():
        stmt = stmt.where(Requirement.city.ilike(f"%{city.strip()}%"))
    if state and state.strip():
        stmt = stmt.where(Requirement.state.ilike(f"%{state.strip()}%"))
    if start_after is not None:
        stmt = stmt.where(Requirement.start_date >= start_after)
    if end_before is not None:
        stmt = stmt.where(Requirement.end_date <= end_before)
    if max_experience_required is not None:
        stmt = stmt.where(Requirement.min_experience_years <= max_experience_required)
    if work_mode:
        stmt = stmt.where(Requirement.work_mode == work_mode)

    count_stmt = select(func.count()).select_from(stmt.subquery())
    total = int(db.scalar(count_stmt) or 0)

    if sort == "budget_desc":
        stmt = stmt.order_by(Requirement.budget_max.desc().nulls_last(), Requirement.published_at.desc().nulls_last())
    elif sort == "budget_asc":
        stmt = stmt.order_by(Requirement.budget_min.asc().nulls_last(), Requirement.published_at.desc().nulls_last())
    elif sort == "start_date_asc":
        stmt = stmt.order_by(Requirement.start_date.asc().nulls_last(), Requirement.published_at.desc().nulls_last())
    elif sort == "relevance" and ts_query is not None:
        stmt = stmt.order_by(
            func.ts_rank(_requirement_tsvector(), ts_query).desc(),
            Requirement.published_at.desc().nulls_last(),
        )
    else:
        stmt = stmt.order_by(Requirement.published_at.desc().nulls_last(), Requirement.created_at.desc())

    offset = (page - 1) * page_size
    rows = db.scalars(stmt.offset(offset).limit(page_size)).all()
    items = serialize_requirements_batch(db, list(rows))
    return PaginatedResponse.build(items=items, total=total, page=page, page_size=page_size)
