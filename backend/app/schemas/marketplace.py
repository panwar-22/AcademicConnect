import uuid
from datetime import date, datetime

from pydantic import BaseModel, Field, field_validator, model_validator

from app.models.enums import FeeType, RequirementStatus, ServiceStatus, WorkMode
from app.schemas.auth import VerificationClaimSummary
from app.schemas.taxonomy import SkillResponse


class ServiceCreateRequest(BaseModel):
    category_id: uuid.UUID
    title: str = Field(min_length=4, max_length=200)
    description: str = Field(min_length=10, max_length=4000)
    duration_text: str | None = Field(default=None, max_length=120)
    expected_fee: int | None = Field(default=None, ge=0, le=10_000_000)
    fee_type: FeeType = FeeType.NEGOTIABLE
    city: str | None = Field(default=None, max_length=100)
    state: str | None = Field(default=None, max_length=100)
    work_mode: WorkMode = WorkMode.HYBRID
    availability_note: str | None = Field(default=None, max_length=200)
    skill_ids: list[uuid.UUID] = Field(default_factory=list, max_length=20)
    status: ServiceStatus = ServiceStatus.DRAFT

    @field_validator("title", "description")
    @classmethod
    def strip_text(cls, value: str) -> str:
        return value.strip()


class ServiceUpdateRequest(BaseModel):
    category_id: uuid.UUID | None = None
    title: str | None = Field(default=None, min_length=4, max_length=200)
    description: str | None = Field(default=None, min_length=10, max_length=4000)
    duration_text: str | None = Field(default=None, max_length=120)
    expected_fee: int | None = Field(default=None, ge=0, le=10_000_000)
    fee_type: FeeType | None = None
    city: str | None = Field(default=None, max_length=100)
    state: str | None = Field(default=None, max_length=100)
    work_mode: WorkMode | None = None
    availability_note: str | None = Field(default=None, max_length=200)
    skill_ids: list[uuid.UUID] | None = Field(default=None, max_length=20)


class ServiceStatusRequest(BaseModel):
    status: ServiceStatus


class ServiceResponse(BaseModel):
    id: uuid.UUID
    expert_profile_id: uuid.UUID
    expert_slug: str
    expert_name: str
    expert_verification_claims: list[VerificationClaimSummary]
    category_id: uuid.UUID
    category_name: str
    title: str
    description: str
    duration_text: str | None = None
    expected_fee: int | None = None
    fee_type: str
    city: str | None = None
    state: str | None = None
    work_mode: str
    availability_note: str | None = None
    status: str
    skills: list[SkillResponse]
    created_at: datetime
    updated_at: datetime


class RequirementCreateRequest(BaseModel):
    organization_id: uuid.UUID
    category_id: uuid.UUID
    title: str = Field(min_length=5, max_length=220)
    subject: str = Field(min_length=2, max_length=160)
    description: str = Field(min_length=15, max_length=6000)
    qualification_required: str | None = Field(default=None, max_length=200)
    min_experience_years: int = Field(default=0, ge=0, le=50)
    budget_min: int | None = Field(default=None, ge=0, le=50_000_000)
    budget_max: int | None = Field(default=None, ge=0, le=50_000_000)
    fee_type: FeeType = FeeType.FIXED
    city: str = Field(min_length=2, max_length=100)
    state: str = Field(min_length=2, max_length=100)
    work_mode: WorkMode = WorkMode.OFFLINE
    start_date: date | None = None
    end_date: date | None = None
    application_deadline: date | None = None
    positions_count: int = Field(default=1, ge=1, le=100)
    skill_ids: list[uuid.UUID] = Field(default_factory=list, max_length=20)
    status: RequirementStatus = RequirementStatus.DRAFT

    @model_validator(mode="after")
    def validate_ranges(self) -> "RequirementCreateRequest":
        if self.budget_min is not None and self.budget_max is not None and self.budget_max < self.budget_min:
            raise ValueError("budget_max must be greater than or equal to budget_min.")
        if self.start_date is not None and self.end_date is not None and self.end_date < self.start_date:
            raise ValueError("end_date must be on or after start_date.")
        if self.status not in (RequirementStatus.DRAFT, RequirementStatus.PUBLISHED):
            raise ValueError("New requirements can only start as DRAFT or PUBLISHED.")
        return self


class RequirementUpdateRequest(BaseModel):
    category_id: uuid.UUID | None = None
    title: str | None = Field(default=None, min_length=5, max_length=220)
    subject: str | None = Field(default=None, min_length=2, max_length=160)
    description: str | None = Field(default=None, min_length=15, max_length=6000)
    qualification_required: str | None = Field(default=None, max_length=200)
    min_experience_years: int | None = Field(default=None, ge=0, le=50)
    budget_min: int | None = Field(default=None, ge=0, le=50_000_000)
    budget_max: int | None = Field(default=None, ge=0, le=50_000_000)
    fee_type: FeeType | None = None
    city: str | None = Field(default=None, min_length=2, max_length=100)
    state: str | None = Field(default=None, min_length=2, max_length=100)
    work_mode: WorkMode | None = None
    start_date: date | None = None
    end_date: date | None = None
    application_deadline: date | None = None
    positions_count: int | None = Field(default=None, ge=1, le=100)
    skill_ids: list[uuid.UUID] | None = Field(default=None, max_length=20)


class RequirementStatusRequest(BaseModel):
    status: RequirementStatus


class RequirementResponse(BaseModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    organization_name: str
    organization_kind: str
    organization_type: str
    organization_verification_claims: list[VerificationClaimSummary]
    category_id: uuid.UUID
    category_name: str
    title: str
    subject: str
    description: str
    qualification_required: str | None = None
    min_experience_years: int
    budget_min: int | None = None
    budget_max: int | None = None
    fee_type: str
    city: str
    state: str
    work_mode: str
    start_date: date | None = None
    end_date: date | None = None
    application_deadline: date | None = None
    positions_count: int
    status: str
    published_at: datetime | None = None
    skills: list[SkillResponse]
    created_at: datetime
    updated_at: datetime
