import uuid

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.adapters.email import EmailProvider
from app.core.config import Settings, get_settings
from app.core.deps import (
    get_client_ip,
    get_current_user,
    get_email_provider,
    get_request_id,
    require_roles,
    require_verified_email,
)
from app.database.session import get_db
from app.models.enums import SkillStatus, UserRole
from app.models.marketplace import Requirement
from app.models.trust import Report, Review
from app.models.user import User
from app.models.verification import VerificationClaim
from app.schemas.marketplace import RequirementResponse
from app.schemas.taxonomy import (
    AdminSkillReviewRequest,
    CategoryResponse,
    SkillResponse,
    SkillSuggestionResponse,
)
from app.schemas.trust import (
    AdminAuditLogItem,
    AdminCategoryCreateRequest,
    AdminDashboardMetrics,
    AdminReportUpdateRequest,
    AdminRequirementModerateRequest,
    AdminSkillCreateRequest,
    AdminUserItem,
    AdminUserStatusUpdateRequest,
    AdminVerificationDecisionRequest,
    ReportCreateRequest,
    ReportResponse,
    ReviewCreateRequest,
    ReviewResponse,
)
from app.schemas.verification import DocumentResponse, VerificationClaimResponse
from app.services import marketplace_service, taxonomy_service, trust_service

trust_router = APIRouter(tags=["Trust & Reviews"])
admin_router = APIRouter(
    prefix="/admin",
    tags=["Administration"],
    dependencies=[Depends(require_roles(UserRole.PLATFORM_ADMIN.value))],
)


# ---- Public / Authenticated Reviews & Reports ----


@trust_router.post("/reviews", response_model=ReviewResponse, status_code=status.HTTP_201_CREATED)
def create_review(
    payload: ReviewCreateRequest,
    current_user: User = Depends(require_verified_email),
    db: Session = Depends(get_db),
) -> ReviewResponse:
    return trust_service.create_review(db, reviewer=current_user, payload=payload)


@trust_router.get("/experts/{expert_id}/reviews", response_model=list[ReviewResponse])
def list_expert_reviews(expert_id: uuid.UUID, db: Session = Depends(get_db)) -> list[ReviewResponse]:
    rows = db.execute(
        select(Review, User.full_name)
        .join(User, User.id == Review.reviewer_user_id)
        .where(
            Review.expert_profile_id == expert_id,
            Review.is_public.is_(True),
            Review.deleted_at.is_(None),
        )
        .order_by(Review.created_at.desc())
    ).all()
    return [
        ReviewResponse(
            id=r.id,
            reviewer_user_id=r.reviewer_user_id,
            reviewer_name=name,
            expert_profile_id=r.expert_profile_id,
            organization_id=r.organization_id,
            rating=r.rating,
            comment=r.comment,
            created_at=r.created_at,
        )
        for r, name in rows
    ]


@trust_router.post("/reports", response_model=ReportResponse, status_code=status.HTTP_201_CREATED)
def submit_report(
    payload: ReportCreateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ReportResponse:
    report = trust_service.create_report(
        db,
        reporter=current_user,
        payload=payload,
        settings=settings,
        client_ip=get_client_ip(request),
        request_id=get_request_id(request),
    )
    return ReportResponse.model_validate(report)


# ---- Administration (PLATFORM_ADMIN only) ----


@admin_router.get("/dashboard", response_model=AdminDashboardMetrics)
def admin_dashboard(db: Session = Depends(get_db)) -> AdminDashboardMetrics:
    return trust_service.get_dashboard_metrics(db)


@admin_router.get("/users", response_model=list[AdminUserItem])
def admin_users(db: Session = Depends(get_db)) -> list[AdminUserItem]:
    return trust_service.list_admin_users(db)


@admin_router.patch("/users/{user_id}/status", response_model=AdminUserItem)
def admin_user_status(
    user_id: uuid.UUID,
    payload: AdminUserStatusUpdateRequest,
    request: Request,
    admin: User = Depends(require_roles(UserRole.PLATFORM_ADMIN.value)),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AdminUserItem:
    return trust_service.update_user_status(
        db,
        admin=admin,
        target_user_id=user_id,
        payload=payload,
        settings=settings,
        client_ip=get_client_ip(request),
        request_id=get_request_id(request),
    )


@admin_router.get("/verifications", response_model=list[VerificationClaimResponse])
def admin_verifications(db: Session = Depends(get_db)) -> list[VerificationClaimResponse]:
    from sqlalchemy import case, func

    from app.models.enums import VerificationStatus

    status_priority = case(
        (VerificationClaim.status == VerificationStatus.PENDING.value, 0),
        (VerificationClaim.status == VerificationStatus.UNDER_REVIEW.value, 1),
        else_=2,
    )
    claims = db.scalars(
        select(VerificationClaim)
        .order_by(
            status_priority.asc(),
            func.coalesce(VerificationClaim.submitted_at, VerificationClaim.created_at).asc(),
        )
        .limit(100)
    ).all()
    return [VerificationClaimResponse.model_validate(c) for c in claims]


@admin_router.get(
    "/verifications/{claim_id}/documents",
    response_model=list[DocumentResponse],
)
def admin_claim_documents(
    claim_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> list[DocumentResponse]:
    docs = trust_service.list_claim_documents(db, claim_id)
    return [DocumentResponse.model_validate(d) for d in docs]


@admin_router.patch("/verifications/{claim_id}", response_model=VerificationClaimResponse)
def admin_decide_verification(
    claim_id: uuid.UUID,
    payload: AdminVerificationDecisionRequest,
    request: Request,
    admin: User = Depends(require_roles(UserRole.PLATFORM_ADMIN.value)),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    email_provider: EmailProvider = Depends(get_email_provider),
) -> VerificationClaimResponse:
    claim = trust_service.decide_verification_claim(
        db,
        admin=admin,
        claim_id=claim_id,
        payload=payload,
        settings=settings,
        email_provider=email_provider,
        client_ip=get_client_ip(request),
        request_id=get_request_id(request),
    )
    return VerificationClaimResponse.model_validate(claim)


@admin_router.get("/requirements", response_model=list[RequirementResponse])
def admin_requirements(db: Session = Depends(get_db)) -> list[RequirementResponse]:
    rows = db.scalars(
        select(Requirement)
        .where(Requirement.deleted_at.is_(None))
        .order_by(Requirement.created_at.desc())
        .limit(100)
    ).all()
    return [marketplace_service.serialize_requirement(db, r) for r in rows]


@admin_router.patch("/requirements/{req_id}/moderate", response_model=RequirementResponse)
def admin_moderate_requirement(
    req_id: uuid.UUID,
    payload: AdminRequirementModerateRequest,
    request: Request,
    admin: User = Depends(require_roles(UserRole.PLATFORM_ADMIN.value)),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> RequirementResponse:
    req = trust_service.moderate_requirement(
        db,
        admin=admin,
        req_id=req_id,
        payload=payload,
        settings=settings,
        client_ip=get_client_ip(request),
        request_id=get_request_id(request),
    )
    return marketplace_service.serialize_requirement(db, req)


@admin_router.get("/reports", response_model=list[ReportResponse])
def admin_reports(db: Session = Depends(get_db)) -> list[ReportResponse]:
    rows = db.scalars(select(Report).order_by(Report.created_at.desc()).limit(100)).all()
    return [ReportResponse.model_validate(r) for r in rows]


@admin_router.patch("/reports/{report_id}", response_model=ReportResponse)
def admin_update_report(
    report_id: uuid.UUID,
    payload: AdminReportUpdateRequest,
    request: Request,
    admin: User = Depends(require_roles(UserRole.PLATFORM_ADMIN.value)),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ReportResponse:
    report = trust_service.update_report_status(
        db,
        admin=admin,
        report_id=report_id,
        payload=payload,
        settings=settings,
        client_ip=get_client_ip(request),
        request_id=get_request_id(request),
    )
    return ReportResponse.model_validate(report)


@admin_router.get("/audit-logs", response_model=list[AdminAuditLogItem])
def admin_audit_logs(db: Session = Depends(get_db)) -> list[AdminAuditLogItem]:
    rows = trust_service.list_recent_audit_logs(db)
    return [AdminAuditLogItem.model_validate(r) for r in rows]


@admin_router.get("/jobs/summary")
def admin_jobs_summary(db: Session = Depends(get_db)) -> dict:
    """Observability endpoint for email outbox and deferred orphan-storage cleanup jobs."""
    from sqlalchemy import func

    from app.models.enums import EmailOutboxStatus
    from app.models.outbox import EmailOutbox
    from app.models.verification import VerificationDocument

    outbox_counts = {
        status_val: int(
            db.scalar(select(func.count(EmailOutbox.id)).where(EmailOutbox.status == status_val)) or 0
        )
        for status_val in (
            EmailOutboxStatus.PENDING.value,
            EmailOutboxStatus.FAILED.value,
            EmailOutboxStatus.DEAD_LETTER.value,
            EmailOutboxStatus.SENT.value,
        )
    }
    pending_orphan_deletes = int(
        db.scalar(
            select(func.count(VerificationDocument.id)).where(
                VerificationDocument.deleted_at.is_not(None),
                VerificationDocument.storage_deleted_at.is_(None),
            )
        )
        or 0
    )
    return {
        "email_outbox": outbox_counts,
        "pending_orphan_deletes": pending_orphan_deletes,
    }


@admin_router.post("/categories", response_model=CategoryResponse, status_code=status.HTTP_201_CREATED)
def admin_create_category(
    payload: AdminCategoryCreateRequest,
    admin: User = Depends(require_roles(UserRole.PLATFORM_ADMIN.value)),
    db: Session = Depends(get_db),
) -> CategoryResponse:
    return CategoryResponse.model_validate(
        trust_service.create_admin_category(db, admin=admin, payload=payload)
    )


@admin_router.get("/skills", response_model=list[SkillSuggestionResponse])
def admin_list_skills(
    status_filter: SkillStatus | None = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
) -> list[SkillSuggestionResponse]:
    rows = taxonomy_service.list_admin_skills(db, status_filter=status_filter)
    return [SkillSuggestionResponse.model_validate(s) for s in rows]


@admin_router.post("/skills", response_model=SkillResponse, status_code=status.HTTP_201_CREATED)
def admin_create_skill(
    payload: AdminSkillCreateRequest,
    admin: User = Depends(require_roles(UserRole.PLATFORM_ADMIN.value)),
    db: Session = Depends(get_db),
) -> SkillResponse:
    return SkillResponse.model_validate(
        trust_service.create_admin_skill(db, admin=admin, payload=payload)
    )


@admin_router.patch("/skills/{skill_id}", response_model=SkillSuggestionResponse)
def admin_review_skill(
    skill_id: uuid.UUID,
    payload: AdminSkillReviewRequest,
    request: Request,
    admin: User = Depends(require_roles(UserRole.PLATFORM_ADMIN.value)),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> SkillSuggestionResponse:
    skill = taxonomy_service.review_admin_skill(
        db,
        admin=admin,
        skill_id=skill_id,
        payload=payload,
        settings=settings,
        client_ip=get_client_ip(request),
        request_id=get_request_id(request),
    )
    return SkillSuggestionResponse.model_validate(skill)
