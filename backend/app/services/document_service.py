import uuid
from datetime import datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.adapters.storage import StorageProvider
from app.core.config import Settings
from app.core.deps import get_active_roles
from app.core.security import hash_ip
from app.models.enums import (
    DocumentPurpose,
    DocumentScanStatus,
    DocumentVisibility,
    OrgKind,
    OrgMemberRole,
    UserRole,
    VerificationClaimType,
    VerificationStatus,
)
from app.models.expert import ExpertProfile
from app.models.organization import Organization
from app.models.user import User
from app.models.verification import VerificationClaim, VerificationDocument
from app.schemas.verification import VerificationClaimCreateRequest
from app.services.audit_service import record_audit_event
from app.services.organization_service import require_org_role
from app.services.upload_validation import validate_uploaded_file

EXPERT_CLAIMS = {
    VerificationClaimType.IDENTITY.value,
    VerificationClaimType.QUALIFICATION.value,
    VerificationClaimType.AFFILIATION.value,
}
ORG_CLAIMS = {
    VerificationClaimType.INSTITUTION.value,
    VerificationClaimType.COMMUNITY.value,
}


def upload_private_document(
    db: Session,
    *,
    user: User,
    purpose: str,
    filename: str | None,
    data: bytes,
    expert_profile_id: uuid.UUID | None,
    organization_id: uuid.UUID | None,
    settings: Settings,
    storage: StorageProvider,
    client_ip: str | None,
    request_id: str | None,
) -> VerificationDocument:
    validated = validate_uploaded_file(filename=filename, data=data, purpose=purpose)

    if expert_profile_id is not None and organization_id is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Attach a document to either an expert profile or an organization, not both.",
        )

    if expert_profile_id is not None:
        expert = db.scalar(
            select(ExpertProfile).where(
                ExpertProfile.id == expert_profile_id,
                ExpertProfile.deleted_at.is_(None),
            )
        )
        if expert is None or expert.user_id != user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You cannot upload documents for another user's expert profile.",
            )

    if organization_id is not None:
        require_org_role(
            db,
            organization_id,
            user,
            {OrgMemberRole.OWNER.value, OrgMemberRole.ADMIN.value},
        )

    stored = storage.put_private(validated.storage_key, data, validated.detected_mime)
    visibility = (
        DocumentVisibility.PRIVATE.value
        if purpose != DocumentPurpose.LOGO.value and purpose != DocumentPurpose.AVATAR.value
        else DocumentVisibility.PUBLIC_ASSET.value
    )
    scan_status = (
        DocumentScanStatus.SKIPPED_DEV.value
        if settings.app_env == "development"
        else DocumentScanStatus.PENDING.value
    )

    doc = VerificationDocument(
        owner_user_id=user.id,
        expert_profile_id=expert_profile_id,
        organization_id=organization_id,
        doc_purpose=purpose,
        storage_provider=stored.provider,
        storage_key=stored.storage_key,
        original_filename=validated.sanitized_filename,
        mime_type=validated.detected_mime,
        size_bytes=stored.size_bytes,
        sha256_checksum=stored.sha256_checksum,
        scan_status=scan_status,
        visibility=visibility,
    )
    db.add(doc)
    db.flush()

    # Link convenience pointers on profiles — NEVER marks any verification claim as VERIFIED.
    if purpose == DocumentPurpose.CV.value and expert_profile_id is not None:
        expert = db.get(ExpertProfile, expert_profile_id)
        if expert is not None:
            expert.cv_document_id = doc.id
    elif purpose == DocumentPurpose.AVATAR.value and expert_profile_id is not None:
        expert = db.get(ExpertProfile, expert_profile_id)
        if expert is not None:
            expert.avatar_document_id = doc.id
    elif purpose == DocumentPurpose.LOGO.value and organization_id is not None:
        org = db.get(Organization, organization_id)
        if org is not None:
            org.logo_document_id = doc.id

    record_audit_event(
        db,
        actor_user_id=user.id,
        action="DOCUMENT_UPLOADED",
        target_type="DOCUMENT",
        target_id=doc.id,
        metadata={"purpose": purpose, "mime_type": doc.mime_type, "size_bytes": doc.size_bytes},
        ip_hash=hash_ip(client_ip, settings.jwt_secret_key),
        request_id=request_id,
    )
    db.commit()
    db.refresh(doc)
    return doc


def can_access_document(db: Session, user: User, doc: VerificationDocument) -> bool:
    if doc.owner_user_id == user.id:
        return True
    if UserRole.PLATFORM_ADMIN.value in get_active_roles(db, user.id):
        return True
    if doc.organization_id is not None:
        try:
            require_org_role(
                db,
                doc.organization_id,
                user,
                {OrgMemberRole.OWNER.value, OrgMemberRole.ADMIN.value},
            )
            return True
        except HTTPException:
            return False
    return False


def get_authorized_document_bytes(
    db: Session,
    *,
    document_id: uuid.UUID,
    user: User,
    storage: StorageProvider,
    settings: Settings,
    client_ip: str | None,
    request_id: str | None,
) -> tuple[VerificationDocument, bytes]:
    doc = db.scalar(
        select(VerificationDocument).where(
            VerificationDocument.id == document_id,
            VerificationDocument.deleted_at.is_(None),
        )
    )
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")

    if not can_access_document(db, user, doc):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")

    if doc.scan_status == DocumentScanStatus.INFECTED.value:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Document is quarantined and cannot be downloaded.",
        )

    try:
        content = storage.read_private(doc.storage_key)
    except FileNotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document file missing.")

    record_audit_event(
        db,
        actor_user_id=user.id,
        action="DOCUMENT_DOWNLOADED",
        target_type="DOCUMENT",
        target_id=doc.id,
        ip_hash=hash_ip(client_ip, settings.jwt_secret_key),
        request_id=request_id,
    )
    db.commit()
    return doc, content


def submit_verification_claim(
    db: Session,
    *,
    user: User,
    payload: VerificationClaimCreateRequest,
    settings: Settings,
    client_ip: str | None,
    request_id: str | None,
) -> VerificationClaim:
    claim_type = payload.claim_type
    expert_id = payload.expert_profile_id
    org_id = payload.organization_id

    if claim_type in EXPERT_CLAIMS:
        if expert_id is None or org_id is not None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"{claim_type} claim requires expert_profile_id only.",
            )
        expert = db.scalar(
            select(ExpertProfile).where(
                ExpertProfile.id == expert_id,
                ExpertProfile.deleted_at.is_(None),
            )
        )
        if expert is None or expert.user_id != user.id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Forbidden expert profile.")

    elif claim_type in ORG_CLAIMS:
        if org_id is None or expert_id is not None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"{claim_type} claim requires organization_id only.",
            )
        org = require_org_role(
            db,
            org_id,
            user,
            {OrgMemberRole.OWNER.value, OrgMemberRole.ADMIN.value},
        )
        if claim_type == VerificationClaimType.INSTITUTION.value and org.org_kind != OrgKind.INSTITUTION.value:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="INSTITUTION claim can only be submitted for an INSTITUTION organization.",
            )
        if claim_type == VerificationClaimType.COMMUNITY.value and org.org_kind != OrgKind.COMMUNITY.value:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="COMMUNITY claim can only be submitted for a COMMUNITY organization.",
            )

    docs = list(
        db.scalars(
            select(VerificationDocument).where(
                VerificationDocument.id.in_(payload.document_ids),
                VerificationDocument.deleted_at.is_(None),
            )
        ).all()
    )
    if len(docs) != len(set(payload.document_ids)):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid document IDs.")
    for doc in docs:
        if not can_access_document(db, user, doc):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You cannot attach documents you do not own or manage.",
            )

    now = datetime.now(timezone.utc)
    # Submitting a claim ALWAYS sets status=PENDING — never VERIFIED automatically.
    claim = VerificationClaim(
        claim_type=claim_type,
        subject_user_id=user.id if claim_type == VerificationClaimType.IDENTITY.value else None,
        expert_profile_id=expert_id,
        organization_id=org_id,
        status=VerificationStatus.PENDING.value,
        submitted_at=now,
        evidence_summary={
            "document_count": len(docs),
            "note": payload.evidence_note,
        },
    )
    db.add(claim)
    db.flush()

    for doc in docs:
        doc.claim_id = claim.id

    record_audit_event(
        db,
        actor_user_id=user.id,
        action="VERIFICATION_CLAIM_SUBMITTED",
        target_type="VERIFICATION_CLAIM",
        target_id=claim.id,
        metadata={"claim_type": claim.claim_type, "document_count": len(docs)},
        ip_hash=hash_ip(client_ip, settings.jwt_secret_key),
        request_id=request_id,
    )
    db.commit()
    db.refresh(claim)
    return claim


def list_my_verification_claims(db: Session, user: User) -> list[VerificationClaim]:
    expert = db.scalar(
        select(ExpertProfile.id).where(ExpertProfile.user_id == user.id, ExpertProfile.deleted_at.is_(None))
    )
    owned_org_ids = list(
        db.scalars(
            select(Organization.id)
            .where(Organization.created_by_user_id == user.id, Organization.deleted_at.is_(None))
        ).all()
    )

    conditions = [VerificationClaim.subject_user_id == user.id]
    if expert is not None:
        conditions.append(VerificationClaim.expert_profile_id == expert)
    if owned_org_ids:
        conditions.append(VerificationClaim.organization_id.in_(owned_org_ids))

    from sqlalchemy import or_

    return list(
        db.scalars(
            select(VerificationClaim).where(or_(*conditions)).order_by(VerificationClaim.created_at.desc())
        ).all()
    )
