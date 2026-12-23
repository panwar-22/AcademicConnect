import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, SoftDeleteMixin, TimestampMixin, UUIDPrimaryKeyMixin


class Organization(Base, UUIDPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin):
    """Institutions (universities, colleges, schools) and communities/associations."""

    __tablename__ = "organizations"
    __table_args__ = (
        CheckConstraint(
            "org_kind IN ('INSTITUTION', 'COMMUNITY')",
            name="ck_organizations_kind",
        ),
        Index("ix_organizations_location", "state", "city", "org_kind"),
    )

    created_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    org_kind: Mapped[str] = mapped_column(String(24), nullable=False)
    org_type: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    slug: Mapped[str] = mapped_column(String(220), nullable=False, unique=True, index=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    website: Mapped[str | None] = mapped_column(String(300), nullable=True)

    # Private contact details — hidden from public responses until consent/connection.
    official_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    address: Mapped[str | None] = mapped_column(Text, nullable=True)

    city: Mapped[str] = mapped_column(String(100), nullable=False)
    state: Mapped[str] = mapped_column(String(100), nullable=False)
    pin_code: Mapped[str | None] = mapped_column(String(12), nullable=True)

    logo_document_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("verification_documents.id", ondelete="SET NULL", use_alter=True, name="fk_org_logo_doc"),
        nullable=True,
    )
    contact_person_name: Mapped[str | None] = mapped_column(String(150), nullable=True)
    contact_designation: Mapped[str | None] = mapped_column(String(120), nullable=True)
    is_public: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=text("true"))

    members: Mapped[list["OrganizationMember"]] = relationship(
        back_populates="organization",
        cascade="all, delete-orphan",
    )


class OrganizationMember(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Multi-user membership with org-level RBAC (OWNER, ADMIN, MEMBER, AFFILIATE)."""

    __tablename__ = "organization_members"
    __table_args__ = (
        CheckConstraint(
            "member_role IN ('OWNER', 'ADMIN', 'MEMBER', 'AFFILIATE')",
            name="ck_org_members_role",
        ),
        CheckConstraint(
            "status IN ('INVITED', 'ACTIVE', 'REMOVED')",
            name="ck_org_members_status",
        ),
        Index(
            "uq_org_members_active",
            "organization_id",
            "user_id",
            unique=True,
            postgresql_where=text("status <> 'REMOVED'"),
        ),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    member_role: Mapped[str] = mapped_column(String(24), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="ACTIVE", server_default="ACTIVE")
    invited_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    joined_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        default=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
    )

    organization: Mapped[Organization] = relationship(back_populates="members")
