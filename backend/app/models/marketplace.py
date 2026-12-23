import uuid
from datetime import date, datetime

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, SoftDeleteMixin, TimestampMixin, UUIDPrimaryKeyMixin


class ExpertService(Base, UUIDPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin):
    """Professional service offerings published by experts (workshops, lectures, FDPs)."""

    __tablename__ = "expert_services"
    __table_args__ = (
        CheckConstraint(
            "work_mode IN ('ONLINE', 'OFFLINE', 'HYBRID')",
            name="ck_expert_services_work_mode",
        ),
        CheckConstraint(
            "fee_type IN ('FIXED', 'PER_HOUR', 'PER_DAY', 'PER_SESSION', 'NEGOTIABLE')",
            name="ck_expert_services_fee_type",
        ),
        CheckConstraint(
            "status IN ('DRAFT', 'PUBLISHED', 'UNPUBLISHED')",
            name="ck_expert_services_status",
        ),
        CheckConstraint(
            "expected_fee IS NULL OR expected_fee >= 0",
            name="ck_expert_services_fee_nonneg",
        ),
        Index("ix_expert_services_filter", "status", "category_id", "work_mode"),
    )

    expert_profile_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("expert_profiles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    category_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("categories.id", ondelete="RESTRICT"), nullable=False, index=True
    )

    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    duration_text: Mapped[str | None] = mapped_column(String(120), nullable=True)
    expected_fee: Mapped[int | None] = mapped_column(Integer, nullable=True)
    fee_type: Mapped[str] = mapped_column(
        String(24), nullable=False, default="NEGOTIABLE", server_default="NEGOTIABLE"
    )
    city: Mapped[str | None] = mapped_column(String(100), nullable=True)
    state: Mapped[str | None] = mapped_column(String(100), nullable=True)
    work_mode: Mapped[str] = mapped_column(
        String(20), nullable=False, default="HYBRID", server_default="HYBRID"
    )
    availability_note: Mapped[str | None] = mapped_column(String(200), nullable=True)
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="DRAFT", server_default="DRAFT"
    )

    skill_links: Mapped[list["ServiceSkill"]] = relationship(
        back_populates="service",
        cascade="all, delete-orphan",
    )


class ServiceSkill(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "service_skills"
    __table_args__ = (
        UniqueConstraint("service_id", "skill_id", name="uq_service_skills_pair"),
    )

    service_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("expert_services.id", ondelete="CASCADE"), nullable=False, index=True
    )
    skill_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("skills.id", ondelete="CASCADE"), nullable=False, index=True
    )

    service: Mapped[ExpertService] = relationship(back_populates="skill_links")


class Requirement(Base, UUIDPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin):
    """Academic collaboration requirements published by verified institutions/communities."""

    __tablename__ = "requirements"
    __table_args__ = (
        CheckConstraint(
            "work_mode IN ('ONLINE', 'OFFLINE', 'HYBRID')",
            name="ck_requirements_work_mode",
        ),
        CheckConstraint(
            "fee_type IN ('FIXED', 'PER_HOUR', 'PER_DAY', 'PER_SESSION', 'NEGOTIABLE')",
            name="ck_requirements_fee_type",
        ),
        CheckConstraint(
            "status IN ('DRAFT', 'PUBLISHED', 'PAUSED', 'CLOSED', 'EXPIRED')",
            name="ck_requirements_status",
        ),
        CheckConstraint("min_experience_years >= 0", name="ck_requirements_exp_nonneg"),
        CheckConstraint("positions_count >= 1", name="ck_requirements_positions_pos"),
        CheckConstraint(
            "budget_min IS NULL OR budget_min >= 0",
            name="ck_requirements_budget_min_nonneg",
        ),
        CheckConstraint(
            "budget_max IS NULL OR budget_max >= 0",
            name="ck_requirements_budget_max_nonneg",
        ),
        CheckConstraint(
            "budget_min IS NULL OR budget_max IS NULL OR budget_max >= budget_min",
            name="ck_requirements_budget_range",
        ),
        CheckConstraint(
            "start_date IS NULL OR end_date IS NULL OR end_date >= start_date",
            name="ck_requirements_date_range",
        ),
        Index("ix_requirements_feed", "status", "state", "city", "work_mode"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    category_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("categories.id", ondelete="RESTRICT"), nullable=False, index=True
    )

    title: Mapped[str] = mapped_column(String(220), nullable=False)
    subject: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    qualification_required: Mapped[str | None] = mapped_column(String(200), nullable=True)
    min_experience_years: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    budget_min: Mapped[int | None] = mapped_column(Integer, nullable=True)
    budget_max: Mapped[int | None] = mapped_column(Integer, nullable=True)
    fee_type: Mapped[str] = mapped_column(
        String(24), nullable=False, default="FIXED", server_default="FIXED"
    )
    city: Mapped[str] = mapped_column(String(100), nullable=False)
    state: Mapped[str] = mapped_column(String(100), nullable=False)
    work_mode: Mapped[str] = mapped_column(
        String(20), nullable=False, default="OFFLINE", server_default="OFFLINE"
    )
    start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    application_deadline: Mapped[date | None] = mapped_column(Date, nullable=True)
    positions_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")

    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="DRAFT", server_default="DRAFT"
    )
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    skill_links: Mapped[list["RequirementSkill"]] = relationship(
        back_populates="requirement",
        cascade="all, delete-orphan",
    )


class RequirementSkill(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "requirement_skills"
    __table_args__ = (
        UniqueConstraint("requirement_id", "skill_id", name="uq_requirement_skills_pair"),
    )

    requirement_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("requirements.id", ondelete="CASCADE"), nullable=False, index=True
    )
    skill_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("skills.id", ondelete="CASCADE"), nullable=False, index=True
    )

    requirement: Mapped[Requirement] = relationship(back_populates="skill_links")
