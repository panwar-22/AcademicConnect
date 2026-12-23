import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, Response, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.adapters.malware import MalwareScanner
from app.adapters.storage import StorageProvider
from app.core.config import Settings, get_settings
from app.core.deps import (
    get_client_ip,
    get_current_user,
    get_malware_scanner,
    get_request_id,
    get_storage_provider,
    require_verified_email,
)
from app.core.rate_limit import rate_limit
from app.database.session import get_db
from app.models.enums import DocumentPurpose
from app.models.user import User
from app.models.verification import VerificationDocument
from app.schemas.auth import MessageResponse
from app.schemas.verification import (
    DocumentDownloadUrlResponse,
    DocumentResponse,
    VerificationClaimCreateRequest,
    VerificationClaimResponse,
)
from app.services import document_service
from app.services.audit_service import record_audit_event
from app.core.security import hash_ip

documents_router = APIRouter(prefix="/documents", tags=["Documents"])
verifications_router = APIRouter(prefix="/verifications", tags=["Verifications"])


@documents_router.post(
    "",
    response_model=DocumentResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit("document_upload", max_requests=20, window_seconds=300))],
)
async def upload_document(
    request: Request,
    file: UploadFile = File(...),
    purpose: DocumentPurpose = Form(...),
    expert_profile_id: uuid.UUID | None = Form(default=None),
    organization_id: uuid.UUID | None = Form(default=None),
    current_user: User = Depends(require_verified_email),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    storage: StorageProvider = Depends(get_storage_provider),
    scanner: MalwareScanner = Depends(get_malware_scanner),
) -> DocumentResponse:
    # Read with an explicit upper bound (+1 byte above max 10MB) to prevent memory exhaustion.
    data = await file.read(10 * 1024 * 1024 + 1)
    doc = document_service.upload_private_document(
        db,
        user=current_user,
        purpose=purpose.value,
        filename=file.filename,
        data=data,
        expert_profile_id=expert_profile_id,
        organization_id=organization_id,
        settings=settings,
        storage=storage,
        scanner=scanner,
        client_ip=get_client_ip(request),
        request_id=get_request_id(request),
    )
    return DocumentResponse.model_validate(doc)


@documents_router.get("/me", response_model=list[DocumentResponse])
def list_my_documents(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[DocumentResponse]:
    docs = db.scalars(
        select(VerificationDocument)
        .where(
            VerificationDocument.owner_user_id == current_user.id,
            VerificationDocument.deleted_at.is_(None),
        )
        .order_by(VerificationDocument.created_at.desc())
    ).all()
    return [DocumentResponse.model_validate(d) for d in docs]


@documents_router.get("/{document_id}/download")
def download_document(
    document_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    storage: StorageProvider = Depends(get_storage_provider),
) -> Response:
    doc, content = document_service.get_authorized_document_bytes(
        db,
        document_id=document_id,
        user=current_user,
        storage=storage,
        settings=settings,
        client_ip=get_client_ip(request),
        request_id=get_request_id(request),
    )
    return Response(
        content=content,
        media_type=doc.mime_type,
        headers={
            "Content-Disposition": f'attachment; filename="{doc.original_filename}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


@documents_router.get("/{document_id}/download-url", response_model=DocumentDownloadUrlResponse)
def get_document_download_url(
    document_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    storage: StorageProvider = Depends(get_storage_provider),
) -> DocumentDownloadUrlResponse:
    info = document_service.build_authorized_download_url(
        db,
        document_id=document_id,
        user=current_user,
        storage=storage,
        settings=settings,
        client_ip=get_client_ip(request),
        request_id=get_request_id(request),
    )
    return DocumentDownloadUrlResponse(**info)


@documents_router.delete("/{document_id}", response_model=MessageResponse)
def delete_document(
    document_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    storage: StorageProvider = Depends(get_storage_provider),
) -> MessageResponse:
    document_service.delete_document_safely(
        db,
        document_id=document_id,
        user=current_user,
        storage=storage,
        settings=settings,
        client_ip=get_client_ip(request),
        request_id=get_request_id(request),
    )
    return MessageResponse(message="Document removed.")


@verifications_router.post(
    "/claims",
    response_model=VerificationClaimResponse,
    status_code=status.HTTP_201_CREATED,
)
def submit_claim(
    payload: VerificationClaimCreateRequest,
    request: Request,
    current_user: User = Depends(require_verified_email),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> VerificationClaimResponse:
    claim = document_service.submit_verification_claim(
        db,
        user=current_user,
        payload=payload,
        settings=settings,
        client_ip=get_client_ip(request),
        request_id=get_request_id(request),
    )
    return VerificationClaimResponse.model_validate(claim)


@verifications_router.get("/me", response_model=list[VerificationClaimResponse])
def list_my_claims(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[VerificationClaimResponse]:
    claims = document_service.list_my_verification_claims(db, current_user)
    return [VerificationClaimResponse.model_validate(c) for c in claims]
