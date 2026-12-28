import re
import uuid
from datetime import datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.adapters.email import EmailProvider
from app.adapters.email_templates import render_notification_email
from app.services.email_outbox_service import dispatch_outbox_ids, enqueue_email
from app.core.config import Settings
from app.core.deps import get_active_roles
from app.core.security import hash_ip
from app.models.audit import AuditLog
from app.models.auth import AuthToken
from app.models.collaboration import Application, Invitation, Notification
from app.models.enums import (
    ApplicationStatus,
    InvitationStatus,
    OrgKind,
    OrgMemberRole,
    ReportStatus,
    RequirementStatus,
    SkillStatus,
    TokenType,
    VerificationStatus,
)
from app.models.expert import ExpertProfile
from app.models.marketplace import Requirement
from app.models.organization import Organization
from app.models.taxonomy import Category, Skill
from app.models.trust import Report, Review
from app.models.user import User
from app.models.verification import VerificationClaim, VerificationDocument
from app.schemas.trust import (
    AdminCategoryCreateRequest,
    AdminDashboardMetrics,
    AdminReportUpdateRequest,
    AdminRequirementModerateRequest,
    AdminSkillCreateRequest,
    AdminUserItem,
    AdminUserStatusUpdateRequest,
    AdminVerificationDecisionRequest,
    ReportCreateRequest,
    ReviewCreateRequest,
    ReviewResponse,
)
from app.services.audit_service import record_audit_event
from app.services.organization_service import get_active_membership


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:110] or "item"


def create_review(
    db: Session,
    *,
    reviewer: User,
    payload: ReviewCreateRequest,
) -> ReviewResponse:
    if payload.application_id is not None:
        app_row = db.scalar(
            select(Application).where(
                Application.id == payload.application_id,
                Application.deleted_at.is_(None),
            )
        )
        if app_row is None or app_row.status != ApplicationStatus.ACCEPTED.value:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Reviews are allowed only after an ACCEPTED collaboration.",
            )
        req = db.get(Requirement, app_row.requirement_id)
        exp = db.get(ExpertProfile, app_row.expert_profile_id)
        if req is None or exp is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Collaboration missing.")
        org_id = req.organization_id
        expert_id = exp.id
    else:
        inv = db.scalar(
            select(Invitation).where(
                Invitation.id == payload.invitation_id,
                Invitation.deleted_at.is_(None),
            )
        )
        if inv is None or inv.status != InvitationStatus.ACCEPTED.value:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Reviews are allowed only after an ACCEPTED collaboration.",
            )
        exp = db.get(ExpertProfile, inv.expert_profile_id)
        if exp is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Collaboration missing.")
        org_id = inv.organization_id
        expert_id = exp.id

    member = get_active_membership(db, org_id, reviewer.id)
    is_expert = exp.user_id == reviewer.id
    is_org = member is not None and member.member_role in {
        OrgMemberRole.OWNER.value,
        OrgMemberRole.ADMIN.value,
    }
    if is_expert == is_org:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You cannot review this collaboration.",
        )

    subject_expert_id = None if is_expert else expert_id
    subject_org_id = org_id if is_expert else None

    review = Review(
        reviewer_user_id=reviewer.id,
        expert_profile_id=subject_expert_id,
        organization_id=subject_org_id,
        application_id=payload.application_id,
        invitation_id=payload.invitation_id,
        rating=payload.rating,
        comment=payload.comment.strip() if payload.comment else None,
        is_public=True,
    )
    db.add(review)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="You have already reviewed this collaboration.",
        )
    db.refresh(review)
    return ReviewResponse(
        id=review.id,
        reviewer_user_id=reviewer.id,
        reviewer_name=reviewer.full_name,
        expert_profile_id=review.expert_profile_id,
        organization_id=review.organization_id,
        rating=review.rating,
        comment=review.comment,
        created_at=review.created_at,
    )


def create_report(
    db: Session,
    *,
    reporter: User,
    payload: ReportCreateRequest,
    settings: Settings,
    client_ip: str | None,
    request_id: str | None,
) -> Report:
    report = Report(
        reporter_user_id=reporter.id,
        target_type=payload.target_type.value,
        target_id=payload.target_id,
        reason=payload.reason.strip(),
        details=payload.details.strip() if payload.details else None,
        status=ReportStatus.OPEN.value,
    )
    db.add(report)
    db.flush()
    record_audit_event(
        db,
        actor_user_id=reporter.id,
        action="REPORT_SUBMITTED",
        target_type="REPORT",
        target_id=report.id,
        metadata={"reported_type": report.target_type, "reported_id": str(report.target_id)},
        ip_hash=hash_ip(client_ip, settings.jwt_secret_key),
        request_id=request_id,
    )
    db.commit()
    db.refresh(report)
    return report


# ---- Admin Operations (PLATFORM_ADMIN only) ----


def get_dashboard_metrics(db: Session) -> AdminDashboardMetrics:
    total_users = int(db.scalar(select(func.count(User.id)).where(User.deleted_at.is_(None))) or 0)
    total_institutions = int(
        db.scalar(
            select(func.count(Organization.id)).where(
                Organization.org_kind == OrgKind.INSTITUTION.value,
                Organization.deleted_at.is_(None),
            )
        )
        or 0
    )
    total_communities = int(
        db.scalar(
            select(func.count(Organization.id)).where(
                Organization.org_kind == OrgKind.COMMUNITY.value,
                Organization.deleted_at.is_(None),
            )
        )
        or 0
    )
    total_experts = int(
        db.scalar(select(func.count(ExpertProfile.id)).where(ExpertProfile.deleted_at.is_(None))) or 0
    )
    pending_verifications = int(
        db.scalar(
            select(func.count(VerificationClaim.id)).where(
                VerificationClaim.status.in_(
                    [VerificationStatus.PENDING.value, VerificationStatus.UNDER_REVIEW.value]
                )
            )
        )
        or 0
    )
    published_requirements = int(
        db.scalar(
            select(func.count(Requirement.id)).where(
                Requirement.status == RequirementStatus.PUBLISHED.value,
                Requirement.deleted_at.is_(None),
            )
        )
        or 0
    )
    active_applications = int(
        db.scalar(
            select(func.count(Application.id)).where(
                Application.status.in_(
                    [
                        ApplicationStatus.PENDING.value,
                        ApplicationStatus.VIEWED.value,
                        ApplicationStatus.SHORTLISTED.value,
                    ]
                ),
                Application.deleted_at.is_(None),
            )
        )
        or 0
    )
    open_reports = int(
        db.scalar(
            select(func.count(Report.id)).where(
                Report.status.in_([ReportStatus.OPEN.value, ReportStatus.REVIEWING.value])
            )
        )
        or 0
    )
    return AdminDashboardMetrics(
        total_users=total_users,
        total_institutions=total_institutions,
        total_communities=total_communities,
        total_experts=total_experts,
        pending_verifications=pending_verifications,
        published_requirements=published_requirements,
        active_applications=active_applications,
        open_reports=open_reports,
    )


def list_admin_users(db: Session) -> list[AdminUserItem]:
    users = db.scalars(
        select(User).where(User.deleted_at.is_(None)).order_by(User.created_at.desc()).limit(100)
    ).all()
    return [
        AdminUserItem(
            id=u.id,
            email=u.email,
            full_name=u.full_name,
            is_active=u.is_active,
            is_email_verified=u.is_email_verified,
            suspended_at=u.suspended_at,
            suspension_reason=u.suspension_reason,
            roles=get_active_roles(db, u.id),
            created_at=u.created_at,
        )
        for u in users
    ]


def update_user_status(
    db: Session,
    *,
    admin: User,
    target_user_id: uuid.UUID,
    payload: AdminUserStatusUpdateRequest,
    settings: Settings,
    client_ip: str | None,
    request_id: str | None,
) -> AdminUserItem:
    if admin.id == target_user_id and payload.action == "SUSPEND":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Administrators cannot suspend their own account.",
        )

    target = db.scalar(select(User).where(User.id == target_user_id, User.deleted_at.is_(None)))
    if target is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")

    now = datetime.now(timezone.utc)
    if payload.action == "SUSPEND":
        target.suspended_at = now
        target.suspension_reason = payload.reason
        # Immediately revoke all active refresh sessions.
        db.execute(
            update(AuthToken)
            .where(
                AuthToken.user_id == target.id,
                AuthToken.token_type == TokenType.REFRESH.value,
                AuthToken.revoked_at.is_(None),
            )
            .values(revoked_at=now)
        )
        action_name = "USER_SUSPENDED"
    else:
        if target.deletion_requested_at is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Cannot reactivate an account with a pending deletion request.",
            )
        target.suspended_at = None
        target.suspension_reason = None
        target.is_active = True
        action_name = "USER_REACTIVATED"

    record_audit_event(
        db,
        actor_user_id=admin.id,
        action=action_name,
        target_type="USER",
        target_id=target.id,
        metadata={"reason": payload.reason},
        ip_hash=hash_ip(client_ip, settings.jwt_secret_key),
        request_id=request_id,
    )
    db.commit()
    db.refresh(target)
    return AdminUserItem(
        id=target.id,
        email=target.email,
        full_name=target.full_name,
        is_active=target.is_active,
        is_email_verified=target.is_email_verified,
        suspended_at=target.suspended_at,
        suspension_reason=target.suspension_reason,
        roles=get_active_roles(db, target.id),
        created_at=target.created_at,
    )


def decide_verification_claim(
    db: Session,
    *,
    admin: User,
    claim_id: uuid.UUID,
    payload: AdminVerificationDecisionRequest,
    settings: Settings,
    email_provider: EmailProvider,
    client_ip: str | None,
    request_id: str | None,
) -> VerificationClaim:
    claim = db.get(VerificationClaim, claim_id)
    if claim is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Verification claim not found.")

    now = datetime.now(timezone.utc)
    old_status = claim.status
    claim.status = payload.status.value
    claim.reviewed_by = admin.id
    claim.reviewed_at = now
    claim.review_note = payload.review_note

    # Determine notification target.
    target_user_id: uuid.UUID | None = claim.subject_user_id
    if target_user_id is None and claim.expert_profile_id is not None:
        exp = db.get(ExpertProfile, claim.expert_profile_id)
        target_user_id = exp.user_id if exp else None
    if target_user_id is None and claim.organization_id is not None:
        org = db.get(Organization, claim.organization_id)
        target_user_id = org.created_by_user_id if org else None

    outbox_ids: list[uuid.UUID] = []
    if target_user_id is not None:
        title = f"{claim.claim_type} verification: {claim.status}"
        body = payload.review_note or f"Your {claim.claim_type} verification claim is now {claim.status}."
        db.add(
            Notification(
                user_id=target_user_id,
                notification_type="VERIFICATION_UPDATED",
                title=title,
                body=body,
                entity_type="VERIFICATION_CLAIM",
                entity_id=claim.id,
            )
        )
        recipient = db.get(User, target_user_id)
        if recipient is not None:
            subject, text_body, html_body = render_notification_email(title, body)
            outbox = enqueue_email(
                db,
                to=recipient.email,
                subject=subject,
                text_body=text_body,
                html_body=html_body,
                template_name="verification_updated",
                max_attempts=settings.email_outbox_max_attempts,
            )
            outbox_ids.append(outbox.id)

    record_audit_event(
        db,
        actor_user_id=admin.id,
        action="VERIFICATION_CLAIM_REVIEWED",
        target_type="VERIFICATION_CLAIM",
        target_id=claim.id,
        metadata={"claim_type": claim.claim_type, "from": old_status, "to": claim.status},
        ip_hash=hash_ip(client_ip, settings.jwt_secret_key),
        request_id=request_id,
    )
    db.commit()
    if outbox_ids:
        dispatch_outbox_ids(db, outbox_ids, email_provider)
    db.refresh(claim)
    return claim


def list_claim_documents(db: Session, claim_id: uuid.UUID) -> list[VerificationDocument]:
    claim = db.get(VerificationClaim, claim_id)
    if claim is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Verification claim not found.")
    return list(
        db.scalars(
            select(VerificationDocument)
            .where(
                VerificationDocument.claim_id == claim_id,
                VerificationDocument.deleted_at.is_(None),
            )
            .order_by(VerificationDocument.created_at.desc())
        ).all()
    )


def moderate_requirement(
    db: Session,
    *,
    admin: User,
    req_id: uuid.UUID,
    payload: AdminRequirementModerateRequest,
    settings: Settings,
    client_ip: str | None,
    request_id: str | None,
) -> Requirement:
    req = db.scalar(select(Requirement).where(Requirement.id == req_id, Requirement.deleted_at.is_(None)))
    if req is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Requirement not found.")

    old_status = req.status
    req.status = RequirementStatus.PAUSED.value if payload.action == "PAUSE" else RequirementStatus.CLOSED.value
    record_audit_event(
        db,
        actor_user_id=admin.id,
        action="REQUIREMENT_MODERATED",
        target_type="REQUIREMENT",
        target_id=req.id,
        metadata={"from": old_status, "to": req.status, "note": payload.note},
        ip_hash=hash_ip(client_ip, settings.jwt_secret_key),
        request_id=request_id,
    )
    db.commit()
    db.refresh(req)
    return req


def update_report_status(
    db: Session,
    *,
    admin: User,
    report_id: uuid.UUID,
    payload: AdminReportUpdateRequest,
    settings: Settings,
    client_ip: str | None,
    request_id: str | None,
) -> Report:
    report = db.get(Report, report_id)
    if report is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found.")

    report.status = payload.status.value
    report.resolution_note = payload.resolution_note
    if payload.status in (ReportStatus.RESOLVED, ReportStatus.DISMISSED):
        report.resolved_by = admin.id
        report.resolved_at = datetime.now(timezone.utc)

    record_audit_event(
        db,
        actor_user_id=admin.id,
        action="REPORT_UPDATED",
        target_type="REPORT",
        target_id=report.id,
        metadata={"to": report.status},
        ip_hash=hash_ip(client_ip, settings.jwt_secret_key),
        request_id=request_id,
    )
    db.commit()
    db.refresh(report)
    return report


def create_admin_category(db: Session, *, admin: User, payload: AdminCategoryCreateRequest) -> Category:
    slug = _slug(payload.name)
    if db.scalar(select(Category).where((Category.name == payload.name.strip()) | (Category.slug == slug))):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Category already exists.")
    cat = Category(
        name=payload.name.strip(),
        slug=slug,
        description=payload.description,
        sort_order=payload.sort_order,
        is_active=True,
    )
    db.add(cat)
    db.flush()
    record_audit_event(
        db, actor_user_id=admin.id, action="CATEGORY_CREATED", target_type="CATEGORY", target_id=cat.id
    )
    db.commit()
    db.refresh(cat)
    return cat


def create_admin_skill(db: Session, *, admin: User, payload: AdminSkillCreateRequest) -> Skill:
    from app.services.taxonomy_service import normalize_skill_name

    cleaned_name = " ".join(payload.name.split())
    normalized = normalize_skill_name(cleaned_name)
    slug = _slug(cleaned_name)
    if db.scalar(
        select(Skill).where((Skill.normalized_name == normalized) | (Skill.slug == slug))
    ):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Skill already exists.")
    skill = Skill(
        name=cleaned_name,
        normalized_name=normalized,
        slug=slug,
        category_id=payload.category_id,
        status=SkillStatus.APPROVED.value,
        is_active=True,
        reviewed_by_user_id=admin.id,
        reviewed_at=datetime.now(timezone.utc),
    )
    db.add(skill)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Skill already exists.")
    record_audit_event(
        db, actor_user_id=admin.id, action="SKILL_CREATED", target_type="SKILL", target_id=skill.id
    )
    db.commit()
    db.refresh(skill)
    return skill


def list_recent_audit_logs(db: Session) -> list[AuditLog]:
    return list(db.scalars(select(AuditLog).order_by(AuditLog.created_at.desc()).limit(100)).all())
