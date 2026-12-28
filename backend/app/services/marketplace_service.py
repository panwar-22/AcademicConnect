import uuid
from datetime import datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.deps import get_active_roles
from app.core.security import hash_ip
from app.models.enums import (
    OrgKind,
    OrgMemberRole,
    OrgMemberStatus,
    RequirementStatus,
    ServiceStatus,
    SkillStatus,
    UserRole,
    VerificationClaimType,
    VerificationStatus,
)
from app.models.expert import ExpertProfile
from app.models.marketplace import (
    ExpertService,
    Requirement,
    RequirementSkill,
    ServiceSkill,
)
from app.models.organization import Organization, OrganizationMember
from app.models.taxonomy import Category, Skill
from app.models.user import User
from app.models.verification import VerificationClaim
from app.schemas.auth import VerificationClaimSummary
from app.schemas.marketplace import (
    RequirementCreateRequest,
    RequirementResponse,
    RequirementUpdateRequest,
    ServiceCreateRequest,
    ServiceResponse,
    ServiceUpdateRequest,
)
from app.schemas.taxonomy import SkillResponse
from app.services.audit_service import record_audit_event
from app.services.organization_service import get_active_membership, require_org_role

ALLOWED_SERVICE_TRANSITIONS: dict[str, set[str]] = {
    ServiceStatus.DRAFT.value: {ServiceStatus.PUBLISHED.value, ServiceStatus.UNPUBLISHED.value},
    ServiceStatus.PUBLISHED.value: {ServiceStatus.UNPUBLISHED.value, ServiceStatus.DRAFT.value},
    ServiceStatus.UNPUBLISHED.value: {ServiceStatus.PUBLISHED.value, ServiceStatus.DRAFT.value},
}

ALLOWED_REQUIREMENT_TRANSITIONS: dict[str, set[str]] = {
    RequirementStatus.DRAFT.value: {RequirementStatus.PUBLISHED.value, RequirementStatus.CLOSED.value},
    RequirementStatus.PUBLISHED.value: {
        RequirementStatus.PAUSED.value,
        RequirementStatus.CLOSED.value,
        RequirementStatus.EXPIRED.value,
    },
    RequirementStatus.PAUSED.value: {RequirementStatus.PUBLISHED.value, RequirementStatus.CLOSED.value},
    RequirementStatus.CLOSED.value: set(),
    RequirementStatus.EXPIRED.value: set(),
}


def _validate_category(db: Session, category_id: uuid.UUID) -> Category:
    category = db.scalar(
        select(Category).where(Category.id == category_id, Category.is_active.is_(True))
    )
    if category is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid category.")
    return category


def _validate_skills(db: Session, skill_ids: list[uuid.UUID]) -> list[uuid.UUID]:
    unique_ids = list(dict.fromkeys(skill_ids))
    if not unique_ids:
        return []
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
    return unique_ids


def _get_expert_for_user(db: Session, user: User) -> ExpertProfile:
    expert = db.scalar(
        select(ExpertProfile).where(
            ExpertProfile.user_id == user.id,
            ExpertProfile.deleted_at.is_(None),
        )
    )
    if expert is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Create your expert profile before managing services.",
        )
    return expert


def _has_verified_org_claim(db: Session, org: Organization) -> bool:
    required_claim = (
        VerificationClaimType.INSTITUTION.value
        if org.org_kind == OrgKind.INSTITUTION.value
        else VerificationClaimType.COMMUNITY.value
    )
    verified = db.scalar(
        select(VerificationClaim.id).where(
            VerificationClaim.organization_id == org.id,
            VerificationClaim.claim_type == required_claim,
            VerificationClaim.status == VerificationStatus.VERIFIED.value,
        )
    )
    return verified is not None


def _ensure_org_can_publish(db: Session, org: Organization) -> None:
    if not _has_verified_org_claim(db, org):
        required_claim = (
            VerificationClaimType.INSTITUTION.value
            if org.org_kind == OrgKind.INSTITUTION.value
            else VerificationClaimType.COMMUNITY.value
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                f"Your organization must have a VERIFIED {required_claim} claim "
                "before publishing requirements. You can save it as DRAFT until verified."
            ),
        )


def serialize_services_batch(db: Session, services: list[ExpertService]) -> list[ServiceResponse]:
    """Batch-serialize services using O(1) queries regardless of list length."""
    if not services:
        return []

    service_ids = [s.id for s in services]
    expert_ids = list({s.expert_profile_id for s in services})
    category_ids = list({s.category_id for s in services})

    experts = {
        e.id: e
        for e in db.scalars(select(ExpertProfile).where(ExpertProfile.id.in_(expert_ids))).all()
    }
    user_ids = list({e.user_id for e in experts.values()})
    users = (
        {u.id: u for u in db.scalars(select(User).where(User.id.in_(user_ids))).all()}
        if user_ids
        else {}
    )
    categories = {
        c.id: c
        for c in db.scalars(select(Category).where(Category.id.in_(category_ids))).all()
    }

    skills_by_service: dict[uuid.UUID, list[SkillResponse]] = {sid: [] for sid in service_ids}
    for sid, skill in db.execute(
        select(ServiceSkill.service_id, Skill)
        .join(Skill, Skill.id == ServiceSkill.skill_id)
        .where(ServiceSkill.service_id.in_(service_ids))
        .order_by(Skill.name)
    ).all():
        skills_by_service[sid].append(SkillResponse.model_validate(skill))

    claims_by_expert: dict[uuid.UUID, list[VerificationClaim]] = {eid: [] for eid in expert_ids}
    email_claims_by_user: dict[uuid.UUID, list[VerificationClaim]] = {uid: [] for uid in user_ids}
    claim_pred = VerificationClaim.expert_profile_id.in_(expert_ids)
    if user_ids:
        claim_pred = claim_pred | (
            VerificationClaim.subject_user_id.in_(user_ids)
            & (VerificationClaim.claim_type == "EMAIL")
        )
    for claim in db.scalars(
        select(VerificationClaim)
        .where(claim_pred, VerificationClaim.status == VerificationStatus.VERIFIED.value)
        .order_by(VerificationClaim.claim_type)
    ).all():
        if claim.expert_profile_id in claims_by_expert:
            claims_by_expert[claim.expert_profile_id].append(claim)
        if claim.claim_type == "EMAIL" and claim.subject_user_id in email_claims_by_user:
            email_claims_by_user[claim.subject_user_id].append(claim)

    results: list[ServiceResponse] = []
    for service in services:
        expert = experts.get(service.expert_profile_id)
        owner = users.get(expert.user_id) if expert else None
        category = categories.get(service.category_id)
        merged_claims: list[VerificationClaim] = []
        if expert:
            seen_ids: set[uuid.UUID] = set()
            candidates = claims_by_expert.get(expert.id, []) + email_claims_by_user.get(
                expert.user_id, []
            )
            for c in candidates:
                if c.id not in seen_ids:
                    seen_ids.add(c.id)
                    merged_claims.append(c)
            merged_claims.sort(key=lambda c: c.claim_type)

        results.append(
            ServiceResponse(
                id=service.id,
                expert_profile_id=service.expert_profile_id,
                expert_slug=expert.slug if expert else "",
                expert_name=owner.full_name if owner else "",
                expert_verification_claims=[
                    VerificationClaimSummary.model_validate(c) for c in merged_claims
                ],
                category_id=service.category_id,
                category_name=category.name if category else "",
                title=service.title,
                description=service.description,
                duration_text=service.duration_text,
                expected_fee=service.expected_fee,
                fee_type=service.fee_type,
                city=service.city,
                state=service.state,
                work_mode=service.work_mode,
                availability_note=service.availability_note,
                status=service.status,
                skills=skills_by_service[service.id],
                created_at=service.created_at,
                updated_at=service.updated_at,
            )
        )
    return results


def serialize_service(db: Session, service: ExpertService) -> ServiceResponse:
    return serialize_services_batch(db, [service])[0]


def serialize_requirements_batch(db: Session, reqs: list[Requirement]) -> list[RequirementResponse]:
    """Batch-serialize requirements using O(1) queries regardless of page size."""
    if not reqs:
        return []

    req_ids = [r.id for r in reqs]
    org_ids = list({r.organization_id for r in reqs})
    cat_ids = list({r.category_id for r in reqs})

    orgs = {
        o.id: o
        for o in db.scalars(select(Organization).where(Organization.id.in_(org_ids))).all()
    }
    categories = {
        c.id: c
        for c in db.scalars(select(Category).where(Category.id.in_(cat_ids))).all()
    }

    skills_by_req: dict[uuid.UUID, list[SkillResponse]] = {rid: [] for rid in req_ids}
    for rid, skill in db.execute(
        select(RequirementSkill.requirement_id, Skill)
        .join(Skill, Skill.id == RequirementSkill.skill_id)
        .where(RequirementSkill.requirement_id.in_(req_ids))
        .order_by(Skill.name)
    ).all():
        skills_by_req[rid].append(SkillResponse.model_validate(skill))

    claims_by_org: dict[uuid.UUID, list[VerificationClaimSummary]] = {oid: [] for oid in org_ids}
    for claim in db.scalars(
        select(VerificationClaim)
        .where(
            VerificationClaim.organization_id.in_(org_ids),
            VerificationClaim.status == VerificationStatus.VERIFIED.value,
        )
        .order_by(VerificationClaim.claim_type)
    ).all():
        if claim.organization_id in claims_by_org:
            claims_by_org[claim.organization_id].append(
                VerificationClaimSummary.model_validate(claim)
            )

    results: list[RequirementResponse] = []
    for req in reqs:
        org = orgs.get(req.organization_id)
        category = categories.get(req.category_id)
        results.append(
            RequirementResponse(
                id=req.id,
                organization_id=req.organization_id,
                organization_name=org.name if org else "",
                organization_kind=org.org_kind if org else "",
                organization_type=org.org_type if org else "",
                organization_verification_claims=claims_by_org[req.organization_id],
                category_id=req.category_id,
                category_name=category.name if category else "",
                title=req.title,
                subject=req.subject,
                description=req.description,
                qualification_required=req.qualification_required,
                min_experience_years=req.min_experience_years,
                budget_min=req.budget_min,
                budget_max=req.budget_max,
                fee_type=req.fee_type,
                city=req.city,
                state=req.state,
                work_mode=req.work_mode,
                start_date=req.start_date,
                end_date=req.end_date,
                application_deadline=req.application_deadline,
                positions_count=req.positions_count,
                status=req.status,
                published_at=req.published_at,
                skills=skills_by_req[req.id],
                created_at=req.created_at,
                updated_at=req.updated_at,
            )
        )
    return results


def serialize_requirement(db: Session, req: Requirement) -> RequirementResponse:
    return serialize_requirements_batch(db, [req])[0]


# ---- Expert Services ----


def create_service(
    db: Session,
    *,
    user: User,
    payload: ServiceCreateRequest,
    settings: Settings,
    client_ip: str | None,
    request_id: str | None,
) -> ServiceResponse:
    expert = _get_expert_for_user(db, user)
    _validate_category(db, payload.category_id)
    valid_skills = _validate_skills(db, payload.skill_ids)

    data = payload.model_dump(exclude={"skill_ids"}, mode="json")
    service = ExpertService(expert_profile_id=expert.id, **data)
    db.add(service)
    db.flush()

    for skill_id in valid_skills:
        db.add(ServiceSkill(service_id=service.id, skill_id=skill_id))

    record_audit_event(
        db,
        actor_user_id=user.id,
        action="SERVICE_CREATED",
        target_type="EXPERT_SERVICE",
        target_id=service.id,
        metadata={"status": service.status},
        ip_hash=hash_ip(client_ip, settings.jwt_secret_key),
        request_id=request_id,
    )
    db.commit()
    db.refresh(service)
    return serialize_service(db, service)


def list_my_services(db: Session, user: User) -> list[ServiceResponse]:
    expert = db.scalar(
        select(ExpertProfile).where(ExpertProfile.user_id == user.id, ExpertProfile.deleted_at.is_(None))
    )
    if expert is None:
        return []
    rows = db.scalars(
        select(ExpertService)
        .where(
            ExpertService.expert_profile_id == expert.id,
            ExpertService.deleted_at.is_(None),
        )
        .order_by(ExpertService.created_at.desc())
    ).all()
    return serialize_services_batch(db, list(rows))


def _get_owned_service(db: Session, service_id: uuid.UUID, user: User) -> ExpertService:
    service = db.scalar(
        select(ExpertService).where(ExpertService.id == service_id, ExpertService.deleted_at.is_(None))
    )
    if service is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Service not found.")
    expert = db.get(ExpertProfile, service.expert_profile_id)
    if expert is None or expert.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Forbidden.")
    return service


def update_service(
    db: Session,
    *,
    service_id: uuid.UUID,
    user: User,
    payload: ServiceUpdateRequest,
) -> ServiceResponse:
    service = _get_owned_service(db, service_id, user)
    updates = payload.model_dump(exclude_unset=True, exclude={"skill_ids"}, mode="json")
    if "category_id" in updates and updates["category_id"] is not None:
        _validate_category(db, uuid.UUID(str(updates["category_id"])))
    for field, value in updates.items():
        setattr(service, field, value)

    if payload.skill_ids is not None:
        valid_skills = _validate_skills(db, payload.skill_ids)
        db.execute(delete(ServiceSkill).where(ServiceSkill.service_id == service.id))
        for skill_id in valid_skills:
            db.add(ServiceSkill(service_id=service.id, skill_id=skill_id))

    db.commit()
    db.refresh(service)
    return serialize_service(db, service)


def update_service_status(
    db: Session,
    *,
    service_id: uuid.UUID,
    user: User,
    new_status: ServiceStatus,
) -> ServiceResponse:
    service = _get_owned_service(db, service_id, user)
    if new_status.value != service.status:
        allowed = ALLOWED_SERVICE_TRANSITIONS.get(service.status, set())
        if new_status.value not in allowed:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Cannot transition service from {service.status} to {new_status.value}.",
            )
        service.status = new_status.value
        db.commit()
        db.refresh(service)
    return serialize_service(db, service)


def delete_service(db: Session, *, service_id: uuid.UUID, user: User) -> None:
    service = _get_owned_service(db, service_id, user)
    service.deleted_at = datetime.now(timezone.utc)
    db.commit()


# ---- Institutional Requirements ----


def create_requirement(
    db: Session,
    *,
    user: User,
    payload: RequirementCreateRequest,
    settings: Settings,
    client_ip: str | None,
    request_id: str | None,
) -> RequirementResponse:
    org = require_org_role(
        db,
        payload.organization_id,
        user,
        {OrgMemberRole.OWNER.value, OrgMemberRole.ADMIN.value},
    )
    _validate_category(db, payload.category_id)
    valid_skills = _validate_skills(db, payload.skill_ids)

    published_at: datetime | None = None
    if payload.status == RequirementStatus.PUBLISHED:
        if settings.email_verification_required_for_sensitive_actions and not user.is_email_verified:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Please verify your email address before publishing requirements.",
            )
        _ensure_org_can_publish(db, org)
        published_at = datetime.now(timezone.utc)

    data = payload.model_dump(exclude={"skill_ids"}, mode="python")
    data["fee_type"] = payload.fee_type.value
    data["work_mode"] = payload.work_mode.value
    data["status"] = payload.status.value
    req = Requirement(
        created_by_user_id=user.id,
        published_at=published_at,
        **data,
    )
    db.add(req)
    db.flush()

    for skill_id in valid_skills:
        db.add(RequirementSkill(requirement_id=req.id, skill_id=skill_id))

    record_audit_event(
        db,
        actor_user_id=user.id,
        action="REQUIREMENT_CREATED",
        target_type="REQUIREMENT",
        target_id=req.id,
        metadata={"organization_id": str(org.id), "status": req.status},
        ip_hash=hash_ip(client_ip, settings.jwt_secret_key),
        request_id=request_id,
    )
    db.commit()
    db.refresh(req)
    return serialize_requirement(db, req)


def list_my_requirements(db: Session, user: User) -> list[RequirementResponse]:
    org_ids = list(
        db.scalars(
            select(OrganizationMember.organization_id).where(
                OrganizationMember.user_id == user.id,
                OrganizationMember.status == OrgMemberStatus.ACTIVE.value,
            )
        ).all()
    )
    if not org_ids:
        return []
    rows = db.scalars(
        select(Requirement)
        .where(
            Requirement.organization_id.in_(org_ids),
            Requirement.deleted_at.is_(None),
        )
        .order_by(Requirement.created_at.desc())
    ).all()
    return serialize_requirements_batch(db, list(rows))


def update_requirement(
    db: Session,
    *,
    req_id: uuid.UUID,
    user: User,
    payload: RequirementUpdateRequest,
) -> RequirementResponse:
    req = db.scalar(
        select(Requirement).where(Requirement.id == req_id, Requirement.deleted_at.is_(None))
    )
    if req is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Requirement not found.")
    require_org_role(
        db,
        req.organization_id,
        user,
        {OrgMemberRole.OWNER.value, OrgMemberRole.ADMIN.value},
    )

    updates = payload.model_dump(exclude_unset=True, exclude={"skill_ids"}, mode="python")
    if "category_id" in updates and updates["category_id"] is not None:
        _validate_category(db, updates["category_id"])
    for key in ("fee_type", "work_mode"):
        if key in updates and updates[key] is not None:
            updates[key] = updates[key].value

    new_min = updates.get("budget_min", req.budget_min)
    new_max = updates.get("budget_max", req.budget_max)
    if new_min is not None and new_max is not None and new_max < new_min:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="budget_max must be greater than or equal to budget_min.",
        )

    new_start = updates.get("start_date", req.start_date)
    new_end = updates.get("end_date", req.end_date)
    if new_start is not None and new_end is not None and new_end < new_start:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="end_date must be on or after start_date.",
        )

    for field, value in updates.items():
        setattr(req, field, value)

    if payload.skill_ids is not None:
        valid_skills = _validate_skills(db, payload.skill_ids)
        db.execute(delete(RequirementSkill).where(RequirementSkill.requirement_id == req.id))
        for skill_id in valid_skills:
            db.add(RequirementSkill(requirement_id=req.id, skill_id=skill_id))

    db.commit()
    db.refresh(req)
    return serialize_requirement(db, req)


def update_requirement_status(
    db: Session,
    *,
    req_id: uuid.UUID,
    user: User,
    new_status: RequirementStatus,
    settings: Settings,
    client_ip: str | None,
    request_id: str | None,
) -> RequirementResponse:
    req = db.scalar(
        select(Requirement).where(Requirement.id == req_id, Requirement.deleted_at.is_(None))
    )
    if req is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Requirement not found.")
    org = require_org_role(
        db,
        req.organization_id,
        user,
        {OrgMemberRole.OWNER.value, OrgMemberRole.ADMIN.value},
    )

    if new_status.value != req.status:
        allowed = ALLOWED_REQUIREMENT_TRANSITIONS.get(req.status, set())
        if new_status.value not in allowed:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Cannot transition requirement from {req.status} to {new_status.value}.",
            )
        if new_status == RequirementStatus.PUBLISHED:
            if settings.email_verification_required_for_sensitive_actions and not user.is_email_verified:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Please verify your email address before publishing requirements.",
                )
            _ensure_org_can_publish(db, org)
            req.published_at = req.published_at or datetime.now(timezone.utc)
        old_status = req.status
        req.status = new_status.value
        record_audit_event(
            db,
            actor_user_id=user.id,
            action="REQUIREMENT_STATUS_CHANGED",
            target_type="REQUIREMENT",
            target_id=req.id,
            metadata={"from": old_status, "to": new_status.value},
            ip_hash=hash_ip(client_ip, settings.jwt_secret_key),
            request_id=request_id,
        )
        db.commit()
        db.refresh(req)
    return serialize_requirement(db, req)


def delete_requirement(
    db: Session,
    *,
    req_id: uuid.UUID,
    user: User,
    settings: Settings,
    client_ip: str | None,
    request_id: str | None,
) -> None:
    req = db.scalar(
        select(Requirement).where(Requirement.id == req_id, Requirement.deleted_at.is_(None))
    )
    if req is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Requirement not found.")
    require_org_role(
        db,
        req.organization_id,
        user,
        {OrgMemberRole.OWNER.value, OrgMemberRole.ADMIN.value},
    )
    req.deleted_at = datetime.now(timezone.utc)
    record_audit_event(
        db,
        actor_user_id=user.id,
        action="REQUIREMENT_DELETED",
        target_type="REQUIREMENT",
        target_id=req.id,
        ip_hash=hash_ip(client_ip, settings.jwt_secret_key),
        request_id=request_id,
    )
    db.commit()


def get_requirement_detail(
    db: Session, *, req_id: uuid.UUID, viewer: User | None
) -> RequirementResponse:
    req = db.scalar(
        select(Requirement).where(Requirement.id == req_id, Requirement.deleted_at.is_(None))
    )
    if req is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Requirement not found.")

    is_org_member_or_admin = False
    if viewer is not None:
        roles = set(get_active_roles(db, viewer.id))
        membership = get_active_membership(db, req.organization_id, viewer.id)
        is_org_member_or_admin = UserRole.PLATFORM_ADMIN.value in roles or membership is not None

    if req.status != RequirementStatus.PUBLISHED.value and not is_org_member_or_admin:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Requirement not found.")

    if req.status == RequirementStatus.PUBLISHED.value and not is_org_member_or_admin:
        org = db.get(Organization, req.organization_id)
        if org is None or org.deleted_at is not None or not _has_verified_org_claim(db, org):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Requirement not found.")

    return serialize_requirement(db, req)
