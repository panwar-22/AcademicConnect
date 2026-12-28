import uuid

from datetime import datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy import delete, select, text, update
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.deps import get_active_roles
from app.core.security import hash_ip
from app.core.slug import build_unique_slug
from app.models.enums import SkillStatus, UserRole, VerificationClaimType, VerificationStatus
from app.models.expert import ExpertProfile, ExpertSkill
from app.models.taxonomy import Skill
from app.models.user import User, UserRoleGrant
from app.models.verification import VerificationClaim
from app.schemas.auth import VerificationClaimSummary
from app.schemas.expert import (
    ExpertProfilePrivateResponse,
    ExpertProfilePublicResponse,
    ExpertProfileUpsertRequest,
)
from app.schemas.taxonomy import SkillResponse
from app.services.audit_service import record_audit_event


_REFRESH_SEARCH_VECTOR_SQL = text(
    """
    UPDATE expert_profiles p
    SET search_vector =
        setweight(
            to_tsvector('english', coalesce(u.full_name, '') || ' ' || coalesce(p.headline, '')),
            'A'
        )
        || setweight(
            to_tsvector(
                'english',
                coalesce(
                    (
                        SELECT string_agg(s.name, ' ')
                        FROM expert_skills es
                        JOIN skills s ON s.id = es.skill_id
                        WHERE es.expert_profile_id = p.id
                          AND s.is_active = true
                          AND s.status = 'APPROVED'
                    ),
                    ''
                ) || ' ' || coalesce(p.areas_of_expertise::text, '')
            ),
            'A'
        )
        || setweight(
            to_tsvector(
                'english',
                coalesce(p.bio, '') || ' ' ||
                coalesce(p.qualification, '') || ' ' ||
                coalesce(p.current_organization, '') || ' ' ||
                coalesce(p.city, '') || ' ' ||
                coalesce(p.state, '')
            ),
            'C'
        )
    FROM users u
    WHERE u.id = p.user_id AND p.id = :expert_id
    """
)


def refresh_expert_search_vector(db: Session, expert_id: uuid.UUID) -> None:
    """Recompute the weighted PostgreSQL tsvector for an expert profile."""
    db.execute(_REFRESH_SEARCH_VECTOR_SQL, {"expert_id": expert_id})


def _load_expert_skills(db: Session, expert_id: uuid.UUID) -> list[SkillResponse]:
    rows = db.scalars(
        select(Skill)
        .join(ExpertSkill, ExpertSkill.skill_id == Skill.id)
        .where(ExpertSkill.expert_profile_id == expert_id)
        .order_by(Skill.name)
    ).all()
    return [SkillResponse.model_validate(s) for s in rows]


def _load_expert_claims(db: Session, expert: ExpertProfile) -> list[VerificationClaimSummary]:
    rows = db.scalars(
        select(VerificationClaim)
        .where(
            (VerificationClaim.expert_profile_id == expert.id)
            | (
                (VerificationClaim.subject_user_id == expert.user_id)
                & (VerificationClaim.claim_type == "EMAIL")
            )
        )
        .order_by(VerificationClaim.claim_type)
    ).all()
    return [VerificationClaimSummary.model_validate(c) for c in rows]


def serialize_expert_private(db: Session, expert: ExpertProfile, owner: User) -> ExpertProfilePrivateResponse:
    return ExpertProfilePrivateResponse(
        id=expert.id,
        user_id=owner.id,
        email=owner.email,
        slug=expert.slug,
        full_name=owner.full_name,
        headline=expert.headline,
        bio=expert.bio,
        qualification=expert.qualification,
        current_organization=expert.current_organization,
        years_experience=expert.years_experience,
        areas_of_expertise=expert.areas_of_expertise or [],
        skills=_load_expert_skills(db, expert.id),
        city=expert.city,
        state=expert.state,
        pin_code=expert.pin_code,
        work_mode=expert.work_mode,
        expected_fee=expert.expected_fee,
        fee_type=expert.fee_type,
        availability_status=expert.availability_status,
        linkedin_url=expert.linkedin_url,
        portfolio_urls=expert.portfolio_urls or [],
        avatar_document_id=expert.avatar_document_id,
        cv_document_id=expert.cv_document_id,
        is_public=expert.is_public,
        verification_claims=_load_expert_claims(db, expert),
        created_at=expert.created_at,
        updated_at=expert.updated_at,
    )


def serialize_experts_public_batch(
    db: Session, pairs: list[tuple[ExpertProfile, User]]
) -> list[ExpertProfilePublicResponse]:
    """Batch-serialize public expert profiles using O(1) queries regardless of page size."""
    if not pairs:
        return []

    expert_ids = [expert.id for expert, _ in pairs]
    user_ids = list({owner.id for _, owner in pairs})

    skills_by_expert: dict[uuid.UUID, list[SkillResponse]] = {eid: [] for eid in expert_ids}
    skill_rows = db.execute(
        select(ExpertSkill.expert_profile_id, Skill)
        .join(Skill, Skill.id == ExpertSkill.skill_id)
        .where(ExpertSkill.expert_profile_id.in_(expert_ids))
        .order_by(Skill.name)
    ).all()
    for expert_id, skill in skill_rows:
        skills_by_expert[expert_id].append(SkillResponse.model_validate(skill))

    claims_by_expert: dict[uuid.UUID, list[VerificationClaim]] = {eid: [] for eid in expert_ids}
    email_claims_by_user: dict[uuid.UUID, list[VerificationClaim]] = {uid: [] for uid in user_ids}
    claim_rows = db.scalars(
        select(VerificationClaim)
        .where(
            VerificationClaim.status == VerificationStatus.VERIFIED.value,
            VerificationClaim.expert_profile_id.in_(expert_ids)
            | (
                VerificationClaim.subject_user_id.in_(user_ids)
                & (VerificationClaim.claim_type == "EMAIL")
            ),
        )
        .order_by(VerificationClaim.claim_type)
    ).all()
    for claim in claim_rows:
        if claim.expert_profile_id in claims_by_expert:
            claims_by_expert[claim.expert_profile_id].append(claim)
        if claim.claim_type == "EMAIL" and claim.subject_user_id in email_claims_by_user:
            email_claims_by_user[claim.subject_user_id].append(claim)

    results: list[ExpertProfilePublicResponse] = []
    for expert, owner in pairs:
        seen_claim_ids: set[uuid.UUID] = set()
        merged_claims: list[VerificationClaim] = []
        for c in claims_by_expert[expert.id] + email_claims_by_user[owner.id]:
            if c.id not in seen_claim_ids:
                seen_claim_ids.add(c.id)
                merged_claims.append(c)
        merged_claims.sort(key=lambda c: c.claim_type)

        results.append(
            ExpertProfilePublicResponse(
                id=expert.id,
                slug=expert.slug,
                full_name=owner.full_name,
                headline=expert.headline,
                bio=expert.bio,
                qualification=expert.qualification,
                current_organization=expert.current_organization,
                years_experience=expert.years_experience,
                areas_of_expertise=expert.areas_of_expertise or [],
                skills=skills_by_expert[expert.id],
                city=expert.city,
                state=expert.state,
                work_mode=expert.work_mode,
                expected_fee=expert.expected_fee,
                fee_type=expert.fee_type,
                availability_status=expert.availability_status,
                linkedin_url=expert.linkedin_url,
                portfolio_urls=expert.portfolio_urls or [],
                is_public=expert.is_public,
                verification_claims=[
                    VerificationClaimSummary.model_validate(c) for c in merged_claims
                ],
                created_at=expert.created_at,
                updated_at=expert.updated_at,
            )
        )
    return results


def serialize_expert_public(db: Session, expert: ExpertProfile, owner: User) -> ExpertProfilePublicResponse:
    return serialize_experts_public_batch(db, [(expert, owner)])[0]


def get_my_expert_profile(db: Session, user: User) -> ExpertProfilePrivateResponse:
    expert = db.scalar(
        select(ExpertProfile).where(
            ExpertProfile.user_id == user.id,
            ExpertProfile.deleted_at.is_(None),
        )
    )
    if expert is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Expert profile not created yet.")
    return serialize_expert_private(db, expert, user)


def upsert_expert_profile(
    db: Session,
    *,
    user: User,
    payload: ExpertProfileUpsertRequest,
    settings: Settings,
    client_ip: str | None,
    request_id: str | None,
    create_only: bool = False,
) -> ExpertProfilePrivateResponse:
    expert = db.scalar(
        select(ExpertProfile).where(
            ExpertProfile.user_id == user.id,
            ExpertProfile.deleted_at.is_(None),
        )
    )

    if expert is not None and create_only:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Expert profile already exists for this account.",
        )

    is_new = expert is None
    if is_new:
        expert = ExpertProfile(
            user_id=user.id,
            slug=build_unique_slug(user.full_name),
            **payload.model_dump(mode="json"),
        )
        db.add(expert)
        # Ensure user holds the EXPERT capability grant on the same account.
        roles = get_active_roles(db, user.id)
        if UserRole.EXPERT.value not in roles:
            db.add(UserRoleGrant(user_id=user.id, role=UserRole.EXPERT.value, granted_by=user.id))
        db.flush()
    else:
        data = payload.model_dump(mode="json")
        reopen_types: list[str] = []
        if data.get("qualification") != expert.qualification:
            reopen_types.append(VerificationClaimType.QUALIFICATION.value)
        if data.get("current_organization") != expert.current_organization:
            reopen_types.append(VerificationClaimType.AFFILIATION.value)
        for field, value in data.items():
            setattr(expert, field, value)
        if reopen_types:
            db.execute(
                update(VerificationClaim)
                .where(
                    VerificationClaim.expert_profile_id == expert.id,
                    VerificationClaim.claim_type.in_(reopen_types),
                    VerificationClaim.status == VerificationStatus.VERIFIED.value,
                )
                .values(
                    status=VerificationStatus.PENDING.value,
                    submitted_at=datetime.now(timezone.utc),
                    reviewed_at=None,
                    reviewed_by=None,
                    review_note="Identity details changed",
                )
            )

    db.flush()
    refresh_expert_search_vector(db, expert.id)

    record_audit_event(
        db,
        actor_user_id=user.id,
        action="EXPERT_PROFILE_CREATED" if is_new else "EXPERT_PROFILE_UPDATED",
        target_type="EXPERT_PROFILE",
        target_id=expert.id,
        ip_hash=hash_ip(client_ip, settings.jwt_secret_key),
        request_id=request_id,
    )
    db.commit()
    db.refresh(expert)
    return serialize_expert_private(db, expert, user)


def update_expert_skills(
    db: Session,
    *,
    user: User,
    skill_ids: list[uuid.UUID],
) -> ExpertProfilePrivateResponse:
    expert = db.scalar(
        select(ExpertProfile).where(
            ExpertProfile.user_id == user.id,
            ExpertProfile.deleted_at.is_(None),
        )
    )
    if expert is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Create your expert profile first.")

    unique_ids = list(dict.fromkeys(skill_ids))
    if unique_ids:
        found = set(
            db.scalars(
                select(Skill.id).where(
                    Skill.id.in_(unique_ids),
                    Skill.is_active.is_(True),
                    Skill.status == SkillStatus.APPROVED.value,
                )
            ).all()
        )
        if found != set(unique_ids):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="One or more skills are invalid.")

    db.execute(delete(ExpertSkill).where(ExpertSkill.expert_profile_id == expert.id))
    for skill_id in unique_ids:
        db.add(ExpertSkill(expert_profile_id=expert.id, skill_id=skill_id))
    db.flush()
    refresh_expert_search_vector(db, expert.id)
    db.commit()
    return serialize_expert_private(db, expert, user)


def get_expert_public(db: Session, identifier: str) -> ExpertProfilePublicResponse:
    query = select(ExpertProfile).where(
        ExpertProfile.deleted_at.is_(None),
        ExpertProfile.is_public.is_(True),
    )
    try:
        parsed_id = uuid.UUID(identifier)
        query = query.where(ExpertProfile.id == parsed_id)
    except ValueError:
        query = query.where(ExpertProfile.slug == identifier)

    expert = db.scalar(query)
    if expert is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Expert profile not found.")
    owner = db.get(User, expert.user_id)
    if owner is None or owner.deleted_at is not None or not owner.is_active or owner.suspended_at is not None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Expert profile not found.")
    return serialize_expert_public(db, expert, owner)
