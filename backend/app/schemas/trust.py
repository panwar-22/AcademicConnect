import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models.enums import ReportStatus, ReportTargetType, VerificationStatus


class ReviewCreateRequest(BaseModel):
    expert_profile_id: uuid.UUID | None = None
    organization_id: uuid.UUID | None = None
    application_id: uuid.UUID | None = None
    invitation_id: uuid.UUID | None = None
    rating: int = Field(ge=1, le=5)
    comment: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def check_xor(self) -> "ReviewCreateRequest":
        if (self.expert_profile_id is not None) == (self.organization_id is not None):
            raise ValueError("Provide exactly one of expert_profile_id or organization_id.")
        if (self.application_id is not None) == (self.invitation_id is not None):
            raise ValueError("Provide exactly one of application_id or invitation_id.")
        return self


class ReviewResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    reviewer_user_id: uuid.UUID
    reviewer_name: str
    expert_profile_id: uuid.UUID | None = None
    organization_id: uuid.UUID | None = None
    rating: int
    comment: str | None = None
    created_at: datetime


class ReportCreateRequest(BaseModel):
    target_type: ReportTargetType
    target_id: uuid.UUID
    reason: str = Field(min_length=4, max_length=160)
    details: str | None = Field(default=None, max_length=2000)


class ReportResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    reporter_user_id: uuid.UUID
    target_type: str
    target_id: uuid.UUID
    reason: str
    details: str | None = None
    status: str
    resolved_by: uuid.UUID | None = None
    resolution_note: str | None = None
    resolved_at: datetime | None = None
    created_at: datetime


class AdminDashboardMetrics(BaseModel):
    total_users: int
    total_institutions: int
    total_communities: int
    total_experts: int
    pending_verifications: int
    published_requirements: int
    active_applications: int
    open_reports: int


class AdminUserItem(BaseModel):
    id: uuid.UUID
    email: str
    full_name: str
    is_active: bool
    is_email_verified: bool
    suspended_at: datetime | None = None
    suspension_reason: str | None = None
    roles: list[str]
    created_at: datetime


class AdminUserStatusUpdateRequest(BaseModel):
    action: str = Field(pattern="^(SUSPEND|ACTIVATE)$")
    reason: str | None = Field(default=None, max_length=500)


class AdminVerificationDecisionRequest(BaseModel):
    status: VerificationStatus
    review_note: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def validate_decision(self) -> "AdminVerificationDecisionRequest":
        if self.status not in (
            VerificationStatus.UNDER_REVIEW,
            VerificationStatus.VERIFIED,
            VerificationStatus.REJECTED,
        ):
            raise ValueError("Status must be UNDER_REVIEW, VERIFIED, or REJECTED.")
        return self


class AdminRequirementModerateRequest(BaseModel):
    action: str = Field(pattern="^(PAUSE|CLOSE)$")
    note: str | None = Field(default=None, max_length=500)


class AdminReportUpdateRequest(BaseModel):
    status: ReportStatus
    resolution_note: str | None = Field(default=None, max_length=1000)


class AdminAuditLogItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    actor_user_id: uuid.UUID | None = None
    action: str
    target_type: str
    target_id: uuid.UUID | None = None
    metadata_json: dict | None = None
    request_id: str | None = None
    created_at: datetime


class AdminCategoryCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=500)
    sort_order: int = 0


class AdminSkillCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    category_id: uuid.UUID | None = None
