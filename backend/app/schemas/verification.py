import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import DocumentPurpose


class DocumentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    doc_purpose: str
    original_filename: str
    mime_type: str
    size_bytes: int
    sha256_checksum: str
    scan_status: str
    scan_engine: str | None = None
    scan_detail: str | None = None
    visibility: str
    expert_profile_id: uuid.UUID | None = None
    organization_id: uuid.UUID | None = None
    claim_id: uuid.UUID | None = None
    created_at: datetime


class DocumentDownloadUrlResponse(BaseModel):
    document_id: uuid.UUID
    original_filename: str
    mime_type: str
    mode: str  # "signed_url" | "proxy_stream"
    url: str
    expires_in_seconds: int | None = None


class VerificationClaimCreateRequest(BaseModel):
    claim_type: str = Field(
        pattern="^(IDENTITY|QUALIFICATION|AFFILIATION|INSTITUTION|COMMUNITY)$"
    )
    expert_profile_id: uuid.UUID | None = None
    organization_id: uuid.UUID | None = None
    document_ids: list[uuid.UUID] = Field(default_factory=list, min_length=1, max_length=5)
    evidence_note: str | None = Field(default=None, max_length=1000)


class VerificationClaimResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    claim_type: str
    status: str
    subject_user_id: uuid.UUID | None = None
    expert_profile_id: uuid.UUID | None = None
    organization_id: uuid.UUID | None = None
    submitted_at: datetime | None = None
    reviewed_at: datetime | None = None
    review_note: str | None = None
    evidence_summary: dict | None = None
    created_at: datetime


class UploadPurposeInfo(BaseModel):
    purpose: DocumentPurpose
