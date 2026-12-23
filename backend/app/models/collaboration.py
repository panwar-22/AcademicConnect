import uuid
from datetime import date, datetime, timezone

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, SoftDeleteMixin, TimestampMixin, UUIDPrimaryKeyMixin


class Application(Base, UUIDPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin):
    """History-preserving applications.

    Withdrawn/rejected attempts are retained. A partial unique index enforces at most
    one ACTIVE application per (requirement_id, expert_profile_id).
    """

    __tablename__ = "applications"
    __table_args__ = (
        CheckConstraint(
            "status IN ('PENDING', 'VIEWED', 'SHORTLISTED', 'ACCEPTED', 'REJECTED', 'WITHDRAWN')",
            name="ck_applications_status",
        ),
        CheckConstraint("attempt_number >= 1", name="ck_applications_attempt_pos"),
        CheckConstraint(
            "proposed_fee IS NULL OR proposed_fee >= 0",
            name="ck_applications_fee_nonneg",
        ),
        Index(
            "uq_applications_active",
            "requirement_id",
            "expert_profile_id",
            unique=True,
            postgresql_where=text(
                "status IN ('PENDING', 'VIEWED', 'SHORTLISTED', 'ACCEPTED') AND deleted_at IS NULL"
            ),
        ),
        Index("ix_applications_req_status", "requirement_id", "status"),
        Index("ix_applications_expert_status", "expert_profile_id", "status"),
    )

    requirement_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("requirements.id", ondelete="CASCADE"), nullable=False
    )
    expert_profile_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("expert_profiles.id", ondelete="CASCADE"), nullable=False
    )
    attempt_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    previous_application_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("applications.id", ondelete="SET NULL"), nullable=True
    )

    proposal: Mapped[str] = mapped_column(Text, nullable=False)
    proposed_fee: Mapped[int | None] = mapped_column(Integer, nullable=True)
    availability_confirmed: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="PENDING", server_default="PENDING"
    )
    status_changed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
    )
    withdrawn_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Invitation(Base, UUIDPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin):
    """Direct invitations from institutions/communities to individual experts."""

    __tablename__ = "invitations"
    __table_args__ = (
        CheckConstraint(
            "status IN ('PENDING', 'ACCEPTED', 'DECLINED', 'WITHDRAWN')",
            name="ck_invitations_status",
        ),
        CheckConstraint(
            "proposed_budget IS NULL OR proposed_budget >= 0",
            name="ck_invitations_budget_nonneg",
        ),
        CheckConstraint(
            "proposed_start_date IS NULL OR proposed_end_date IS NULL OR proposed_end_date >= proposed_start_date",
            name="ck_invitations_date_range",
        ),
        Index("ix_invitations_expert_status", "expert_profile_id", "status"),
        Index("ix_invitations_org_status", "organization_id", "status"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    sent_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    expert_profile_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("expert_profiles.id", ondelete="CASCADE"), nullable=False
    )
    requirement_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("requirements.id", ondelete="SET NULL"), nullable=True
    )

    message: Mapped[str] = mapped_column(Text, nullable=False)
    proposed_budget: Mapped[int | None] = mapped_column(Integer, nullable=True)
    proposed_start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    proposed_end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="PENDING", server_default="PENDING"
    )
    responded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Connection(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Consent-based peer connections. Contact email is revealed only when status='ACCEPTED'."""

    __tablename__ = "connections"
    __table_args__ = (
        CheckConstraint(
            "status IN ('PENDING', 'ACCEPTED', 'REJECTED')",
            name="ck_connections_status",
        ),
        CheckConstraint("requester_user_id <> recipient_user_id", name="ck_connections_no_self"),
        Index(
            "uq_connections_pair",
            func.least(text("requester_user_id"), text("recipient_user_id")),
            func.greatest(text("requester_user_id"), text("recipient_user_id")),
            unique=True,
        ),
    )

    requester_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    recipient_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="PENDING", server_default="PENDING"
    )
    note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    responded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Notification(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "notifications"
    __table_args__ = (
        Index("ix_notifications_user_unread", "user_id", "is_read", "created_at"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    notification_type: Mapped[str] = mapped_column(String(64), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    entity_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    entity_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    is_read: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("false"))
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
    )
