import uuid

from datetime import datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.deps import get_active_roles
from app.core.security import hash_ip
from app.core.slug import build_unique_slug
from app.models.enums import (
    OrgKind,
    OrgMemberRole,
    OrgMemberStatus,
    UserRole,
    VerificationStatus,
)
from app.models.organization import Organization, OrganizationMember
from app.models.user import User, UserRoleGrant
from app.models.verification import VerificationClaim
from app.schemas.auth import VerificationClaimSummary
from app.schemas.organization import (
    OrganizationCreateRequest,
    OrganizationMemberAddRequest,
    OrganizationMemberResponse,
    OrganizationPrivateResponse,
    OrganizationPublicResponse,
    OrganizationUpdateRequest,
)
from app.services.audit_service import record_audit_event


_SENSITIVE_ORG_IDENTITY_FIELDS = ("name", "org_type", "website", "official_email")


def _load_org_claims(
    db: Session, org_id: uuid.UUID, *, public_only: bool = False
) -> list[VerificationClaimSummary]:
    stmt = select(VerificationClaim).where(VerificationClaim.organization_id == org_id)
    if public_only:
        stmt = stmt.where(VerificationClaim.status == VerificationStatus.VERIFIED.value)
    rows = db.scalars(stmt.order_by(VerificationClaim.claim_type)).all()
    return [VerificationClaimSummary.model_validate(c) for c in rows]


def get_active_membership(
    db: Session, org_id: uuid.UUID, user_id: uuid.UUID
) -> OrganizationMember | None:
    return db.scalar(
        select(OrganizationMember).where(
            OrganizationMember.organization_id == org_id,
            OrganizationMember.user_id == user_id,
            OrganizationMember.status == OrgMemberStatus.ACTIVE.value,
        )
    )


def require_org_role(
    db: Session,
    org_id: uuid.UUID,
    user: User,
    allowed_roles: set[str],
) -> Organization:
    org = db.scalar(
        select(Organization).where(Organization.id == org_id, Organization.deleted_at.is_(None))
    )
    if org is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Organization not found.")

    user_roles = set(get_active_roles(db, user.id))
    if UserRole.PLATFORM_ADMIN.value in user_roles:
        return org

    membership = get_active_membership(db, org.id, user.id)
    if membership is None or membership.member_role not in allowed_roles:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to manage this organization.",
        )
    return org


def serialize_org_private(
    db: Session, org: Organization, my_role: str | None
) -> OrganizationPrivateResponse:
    return OrganizationPrivateResponse(
        id=org.id,
        slug=org.slug,
        org_kind=org.org_kind,
        org_type=org.org_type,
        name=org.name,
        description=org.description,
        website=org.website,
        official_email=org.official_email,
        phone=org.phone,
        address=org.address,
        city=org.city,
        state=org.state,
        pin_code=org.pin_code,
        logo_document_id=org.logo_document_id,
        contact_person_name=org.contact_person_name,
        contact_designation=org.contact_designation,
        is_public=org.is_public,
        my_member_role=my_role,
        verification_claims=_load_org_claims(db, org.id),
        created_at=org.created_at,
        updated_at=org.updated_at,
    )


def serialize_org_public(db: Session, org: Organization) -> OrganizationPublicResponse:
    return OrganizationPublicResponse(
        id=org.id,
        slug=org.slug,
        org_kind=org.org_kind,
        org_type=org.org_type,
        name=org.name,
        description=org.description,
        website=org.website,
        city=org.city,
        state=org.state,
        is_public=org.is_public,
        verification_claims=_load_org_claims(db, org.id, public_only=True),
        created_at=org.created_at,
        updated_at=org.updated_at,
    )


def create_organization(
    db: Session,
    *,
    user: User,
    payload: OrganizationCreateRequest,
    settings: Settings,
    client_ip: str | None,
    request_id: str | None,
) -> OrganizationPrivateResponse:
    org = Organization(
        created_by_user_id=user.id,
        slug=build_unique_slug(payload.name),
        **payload.model_dump(mode="json"),
    )
    db.add(org)
    db.flush()

    db.add(
        OrganizationMember(
            organization_id=org.id,
            user_id=user.id,
            member_role=OrgMemberRole.OWNER.value,
            status=OrgMemberStatus.ACTIVE.value,
            invited_by=user.id,
        )
    )

    # Ensure matching user capability is activated on the same account.
    needed_role = (
        UserRole.INSTITUTION.value
        if payload.org_kind == OrgKind.INSTITUTION
        else UserRole.COMMUNITY.value
    )
    if needed_role not in get_active_roles(db, user.id):
        db.add(UserRoleGrant(user_id=user.id, role=needed_role, granted_by=user.id))

    record_audit_event(
        db,
        actor_user_id=user.id,
        action="ORGANIZATION_CREATED",
        target_type="ORGANIZATION",
        target_id=org.id,
        metadata={"org_kind": org.org_kind},
        ip_hash=hash_ip(client_ip, settings.jwt_secret_key),
        request_id=request_id,
    )
    db.commit()
    db.refresh(org)
    return serialize_org_private(db, org, OrgMemberRole.OWNER.value)


def list_my_organizations(db: Session, user: User) -> list[OrganizationPrivateResponse]:
    rows = db.execute(
        select(Organization, OrganizationMember.member_role)
        .join(OrganizationMember, OrganizationMember.organization_id == Organization.id)
        .where(
            OrganizationMember.user_id == user.id,
            OrganizationMember.status == OrgMemberStatus.ACTIVE.value,
            Organization.deleted_at.is_(None),
        )
        .order_by(Organization.created_at.desc())
    ).all()
    return [serialize_org_private(db, org, role) for org, role in rows]


def update_organization(
    db: Session,
    *,
    org_id: uuid.UUID,
    user: User,
    payload: OrganizationUpdateRequest,
    settings: Settings,
    client_ip: str | None,
    request_id: str | None,
) -> OrganizationPrivateResponse:
    org = require_org_role(
        db,
        org_id,
        user,
        {OrgMemberRole.OWNER.value, OrgMemberRole.ADMIN.value},
    )
    updates = payload.model_dump(exclude_unset=True, mode="json")
    identity_changed = any(
        field in updates and updates[field] != getattr(org, field)
        for field in _SENSITIVE_ORG_IDENTITY_FIELDS
    )
    for field, value in updates.items():
        setattr(org, field, value)

    reopened_claims = 0
    if identity_changed:
        now = datetime.now(timezone.utc)
        res = db.execute(
            update(VerificationClaim)
            .where(
                VerificationClaim.organization_id == org.id,
                VerificationClaim.status == VerificationStatus.VERIFIED.value,
            )
            .values(
                status=VerificationStatus.PENDING.value,
                submitted_at=now,
                reviewed_at=None,
                reviewed_by=None,
                review_note="Identity details changed",
            )
        )
        reopened_claims = int(res.rowcount or 0)

    record_audit_event(
        db,
        actor_user_id=user.id,
        action="ORGANIZATION_UPDATED",
        target_type="ORGANIZATION",
        target_id=org.id,
        metadata={"reopened_claims": reopened_claims} if reopened_claims else None,
        ip_hash=hash_ip(client_ip, settings.jwt_secret_key),
        request_id=request_id,
    )
    db.commit()
    db.refresh(org)
    membership = get_active_membership(db, org.id, user.id)
    return serialize_org_private(db, org, membership.member_role if membership else None)


def get_organization_public(db: Session, identifier: str) -> OrganizationPublicResponse:
    query = select(Organization).where(
        Organization.deleted_at.is_(None),
        Organization.is_public.is_(True),
    )
    try:
        parsed_id = uuid.UUID(identifier)
        query = query.where(Organization.id == parsed_id)
    except ValueError:
        query = query.where(Organization.slug == identifier)

    org = db.scalar(query)
    if org is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Organization not found.")
    return serialize_org_public(db, org)


def list_organization_members(
    db: Session, *, org_id: uuid.UUID, user: User
) -> list[OrganizationMemberResponse]:
    require_org_role(
        db,
        org_id,
        user,
        {OrgMemberRole.OWNER.value, OrgMemberRole.ADMIN.value, OrgMemberRole.MEMBER.value},
    )
    rows = db.execute(
        select(OrganizationMember, User)
        .join(User, User.id == OrganizationMember.user_id)
        .where(
            OrganizationMember.organization_id == org_id,
            OrganizationMember.status != OrgMemberStatus.REMOVED.value,
        )
        .order_by(OrganizationMember.created_at)
    ).all()
    return [
        OrganizationMemberResponse(
            id=member.id,
            user_id=u.id,
            full_name=u.full_name,
            email=u.email,
            member_role=member.member_role,
            status=member.status,
            joined_at=member.joined_at,
        )
        for member, u in rows
    ]


def add_organization_member(
    db: Session,
    *,
    org_id: uuid.UUID,
    actor: User,
    payload: OrganizationMemberAddRequest,
    settings: Settings,
    client_ip: str | None,
    request_id: str | None,
) -> OrganizationMemberResponse:
    require_org_role(db, org_id, actor, {OrgMemberRole.OWNER.value, OrgMemberRole.ADMIN.value})
    target_user = db.scalar(
        select(User).where(User.email == str(payload.email).strip().lower(), User.deleted_at.is_(None))
    )
    if target_user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No AcademicConnect user found with that email.",
        )

    existing = db.scalar(
        select(OrganizationMember).where(
            OrganizationMember.organization_id == org_id,
            OrganizationMember.user_id == target_user.id,
            OrganizationMember.status != OrgMemberStatus.REMOVED.value,
        )
    )
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="User is already a member of this organization.",
        )

    member = OrganizationMember(
        organization_id=org_id,
        user_id=target_user.id,
        member_role=payload.member_role.value,
        status=OrgMemberStatus.ACTIVE.value,
        invited_by=actor.id,
    )
    db.add(member)
    record_audit_event(
        db,
        actor_user_id=actor.id,
        action="ORGANIZATION_MEMBER_ADDED",
        target_type="ORGANIZATION",
        target_id=org_id,
        metadata={"member_user_id": str(target_user.id), "member_role": member.member_role},
        ip_hash=hash_ip(client_ip, settings.jwt_secret_key),
        request_id=request_id,
    )
    db.commit()
    db.refresh(member)
    return OrganizationMemberResponse(
        id=member.id,
        user_id=target_user.id,
        full_name=target_user.full_name,
        email=target_user.email,
        member_role=member.member_role,
        status=member.status,
        joined_at=member.joined_at,
    )
