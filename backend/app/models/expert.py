import uuid

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, SoftDeleteMixin, TimestampMixin, UUIDPrimaryKeyMixin


class ExpertProfile(Base, UUIDPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin):
    """Comprehensive professional profile (1:1 optional per user with EXPERT capability)."""

    __tablename__ = "expert_profiles"
    __table_args__ = (
        CheckConstraint(
            "work_mode IN ('ONLINE', 'OFFLINE', 'HYBRID')",
            name="ck_expert_profiles_work_mode",
        ),
        CheckConstraint(
            "fee_type IN ('FIXED', 'PER_HOUR', 'PER_DAY', 'PER_SESSION', 'NEGOTIABLE')",
            name="ck_expert_profiles_fee_type",
        ),
        CheckConstraint(
            "availability_status IN ('AVAILABLE', 'LIMITED', 'UNAVAILABLE')",
            name="ck_expert_profiles_availability",
        ),
        CheckConstraint("years_experience >= 0", name="ck_expert_profiles_exp_nonneg"),
        CheckConstraint(
            "expected_fee IS NULL OR expected_fee >= 0",
            name="ck_expert_profiles_fee_nonneg",
        ),
        Index("ix_expert_profiles_location", "state", "city", "work_mode"),
        Index("ix_expert_search", "search_vector", postgresql_using="gin"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    slug: Mapped[str] = mapped_column(String(220), nullable=False, unique=True, index=True)
    headline: Mapped[str] = mapped_column(String(200), nullable=False)
    bio: Mapped[str | None] = mapped_column(Text, nullable=True)
    qualification: Mapped[str] = mapped_column(String(200), nullable=False)
    current_organization: Mapped[str | None] = mapped_column(String(200), nullable=True)
    years_experience: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    areas_of_expertise: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)

    city: Mapped[str] = mapped_column(String(100), nullable=False)
    state: Mapped[str] = mapped_column(String(100), nullable=False)
    pin_code: Mapped[str | None] = mapped_column(String(12), nullable=True)

    work_mode: Mapped[str] = mapped_column(
        String(20), nullable=False, default="HYBRID", server_default="HYBRID"
    )
    expected_fee: Mapped[int | None] = mapped_column(Integer, nullable=True)
    fee_type: Mapped[str] = mapped_column(
        String(24), nullable=False, default="NEGOTIABLE", server_default="NEGOTIABLE"
    )
    availability_status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="AVAILABLE", server_default="AVAILABLE"
    )

    linkedin_url: Mapped[str | None] = mapped_column(String(300), nullable=True)
    portfolio_urls: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)

    avatar_document_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("verification_documents.id", ondelete="SET NULL", use_alter=True, name="fk_expert_avatar_doc"),
        nullable=True,
    )
    cv_document_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("verification_documents.id", ondelete="SET NULL", use_alter=True, name="fk_expert_cv_doc"),
        nullable=True,
    )
    is_public: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=text("true"))
    search_vector: Mapped[str | None] = mapped_column(TSVECTOR, nullable=True)

    skill_links: Mapped[list["ExpertSkill"]] = relationship(
        back_populates="expert_profile",
        cascade="all, delete-orphan",
    )


class ExpertSkill(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "expert_skills"
    __table_args__ = (
        UniqueConstraint("expert_profile_id", "skill_id", name="uq_expert_skills_pair"),
    )

    expert_profile_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("expert_profiles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    skill_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("skills.id", ondelete="CASCADE"), nullable=False, index=True
    )

    expert_profile: Mapped[ExpertProfile] = relationship(back_populates="skill_links")
