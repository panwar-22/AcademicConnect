import uuid
from datetime import datetime

from sqlalchemy import BigInteger, CheckConstraint, DateTime, ForeignKey, Index, String, Text, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, SoftDeleteMixin, TimestampMixin, UUIDPrimaryKeyMixin


class VerificationClaim(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Independent verification claim — never collapsed into one boolean."""

    __tablename__ = "verification_claims"
    __table_args__ = (
        CheckConstraint(
            "claim_type IN ('EMAIL', 'IDENTITY', 'QUALIFICATION', 'AFFILIATION', 'INSTITUTION', 'COMMUNITY')",
            name="ck_verification_claims_type",
        ),
        CheckConstraint(
            "status IN ('UNVERIFIED', 'PENDING', 'UNDER_REVIEW', 'VERIFIED', 'REJECTED')",
            name="ck_verification_claims_status",
        ),
        Index(
            "uq_verification_claims_user_email",
            "subject_user_id",
            "claim_type",
            unique=True,
            postgresql_where=text("claim_type = 'EMAIL' AND subject_user_id IS NOT NULL"),
        ),
        Index("ix_verification_claims_status", "status", "claim_type"),
    )

    claim_type: Mapped[str] = mapped_column(String(32), nullable=False)
    subject_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True
    )
    expert_profile_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("expert_profiles.id", ondelete="CASCADE"), nullable=True, index=True
    )
    organization_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=True, index=True
    )

    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="UNVERIFIED", server_default="UNVERIFIED"
    )
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    review_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    evidence_summary: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class VerificationDocument(Base, UUIDPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin):
    """Metadata & access control for private uploaded documents (bytes live in private storage).

    Uploading a document NEVER marks a VerificationClaim as VERIFIED.
    """

    __tablename__ = "verification_documents"
    __table_args__ = (
        CheckConstraint(
            "doc_purpose IN ('CV', 'DEGREE', 'ID_PROOF', 'AFFILIATION_LETTER', "
            "'INSTITUTION_REG', 'COMMUNITY_REG', 'LOGO', 'AVATAR', 'OTHER')",
            name="ck_verification_docs_purpose",
        ),
        CheckConstraint(
            "scan_status IN ('PENDING', 'CLEAN', 'INFECTED', 'ERROR', 'SKIPPED_DEV')",
            name="ck_verification_docs_scan_status",
        ),
        CheckConstraint(
            "visibility IN ('PRIVATE', 'ADMIN_ONLY', 'CONSENT_SHARED', 'PUBLIC_ASSET')",
            name="ck_verification_docs_visibility",
        ),
        CheckConstraint("size_bytes > 0", name="ck_verification_docs_size_pos"),
    )

    owner_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    claim_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("verification_claims.id", ondelete="SET NULL"), nullable=True, index=True
    )
    expert_profile_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("expert_profiles.id", ondelete="CASCADE"), nullable=True, index=True
    )
    organization_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=True, index=True
    )

    doc_purpose: Mapped[str] = mapped_column(String(32), nullable=False)
    storage_provider: Mapped[str] = mapped_column(String(32), nullable=False)
    storage_key: Mapped[str] = mapped_column(String(500), nullable=False, unique=True)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(120), nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    sha256_checksum: Mapped[str] = mapped_column(String(64), nullable=False, index=True)

    scan_status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="PENDING", server_default="PENDING"
    )
    visibility: Mapped[str] = mapped_column(
        String(24), nullable=False, default="PRIVATE", server_default="PRIVATE"
    )
    storage_deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    scan_engine: Mapped[str | None] = mapped_column(String(64), nullable=True)
    scan_detail: Mapped[str | None] = mapped_column(String(255), nullable=True)
