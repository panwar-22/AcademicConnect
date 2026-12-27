import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, SoftDeleteMixin, TimestampMixin, UUIDPrimaryKeyMixin


class Review(Base, UUIDPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin):
    """Collaboration feedback unlocked only by an ACCEPTED application or invitation."""

    __tablename__ = "reviews"
    __table_args__ = (
        CheckConstraint("rating >= 1 AND rating <= 5", name="ck_reviews_rating_range"),
        CheckConstraint(
            "(expert_profile_id IS NOT NULL) <> (organization_id IS NOT NULL)",
            name="ck_reviews_one_subject",
        ),
        CheckConstraint(
            "(application_id IS NOT NULL) <> (invitation_id IS NOT NULL)",
            name="ck_reviews_one_source",
        ),
        Index("ix_reviews_expert", "expert_profile_id"),
        Index("ix_reviews_org", "organization_id"),
        Index(
            "uq_reviews_application_id_expert_profile_id",
            "application_id",
            "expert_profile_id",
            unique=True,
            postgresql_where=text(
                "application_id IS NOT NULL AND expert_profile_id IS NOT NULL AND deleted_at IS NULL"
            ),
        ),
        Index(
            "uq_reviews_application_id_organization_id",
            "application_id",
            "organization_id",
            unique=True,
            postgresql_where=text(
                "application_id IS NOT NULL AND organization_id IS NOT NULL AND deleted_at IS NULL"
            ),
        ),
        Index(
            "uq_reviews_invitation_id_expert_profile_id",
            "invitation_id",
            "expert_profile_id",
            unique=True,
            postgresql_where=text(
                "invitation_id IS NOT NULL AND expert_profile_id IS NOT NULL AND deleted_at IS NULL"
            ),
        ),
        Index(
            "uq_reviews_invitation_id_organization_id",
            "invitation_id",
            "organization_id",
            unique=True,
            postgresql_where=text(
                "invitation_id IS NOT NULL AND organization_id IS NOT NULL AND deleted_at IS NULL"
            ),
        ),
    )

    reviewer_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    expert_profile_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("expert_profiles.id", ondelete="CASCADE"), nullable=True
    )
    organization_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=True
    )
    application_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("applications.id", ondelete="SET NULL"), nullable=True
    )
    invitation_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("invitations.id", ondelete="SET NULL"), nullable=True
    )

    rating: Mapped[int] = mapped_column(Integer, nullable=False)
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_public: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=text("true"))


class Report(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """User-submitted abuse/content reports handled in the admin moderation queue."""

    __tablename__ = "reports"
    __table_args__ = (
        CheckConstraint(
            "target_type IN ('USER', 'EXPERT', 'ORGANIZATION', 'REQUIREMENT', 'SERVICE', 'REVIEW')",
            name="ck_reports_target_type",
        ),
        CheckConstraint(
            "status IN ('OPEN', 'REVIEWING', 'RESOLVED', 'DISMISSED')",
            name="ck_reports_status",
        ),
        Index("ix_reports_status_created", "status", "created_at"),
    )

    reporter_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    target_type: Mapped[str] = mapped_column(String(32), nullable=False)
    target_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    reason: Mapped[str] = mapped_column(String(160), nullable=False)
    details: Mapped[str | None] = mapped_column(Text, nullable=True)

    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="OPEN", server_default="OPEN"
    )
    resolved_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    resolution_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
