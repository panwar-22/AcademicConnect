import uuid
from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from app.models.enums import AvailabilityStatus, FeeType, WorkMode
from app.schemas.auth import VerificationClaimSummary
from app.schemas.taxonomy import SkillResponse


def _validate_http_url(value: str | None) -> str | None:
    if value is None or not value.strip():
        return None
    cleaned = value.strip()
    if not cleaned.startswith(("https://", "http://")):
        raise ValueError("URL must start with https:// or http://.")
    return cleaned


class ExpertProfileUpsertRequest(BaseModel):
    headline: str = Field(min_length=4, max_length=200)
    bio: str | None = Field(default=None, max_length=4000)
    qualification: str = Field(min_length=2, max_length=200)
    current_organization: str | None = Field(default=None, max_length=200)
    years_experience: int = Field(default=0, ge=0, le=70)
    areas_of_expertise: list[str] = Field(default_factory=list, max_length=20)
    city: str = Field(min_length=2, max_length=100)
    state: str = Field(min_length=2, max_length=100)
    pin_code: str | None = Field(default=None, max_length=12)
    work_mode: WorkMode = WorkMode.HYBRID
    expected_fee: int | None = Field(default=None, ge=0, le=10_000_000)
    fee_type: FeeType = FeeType.NEGOTIABLE
    availability_status: AvailabilityStatus = AvailabilityStatus.AVAILABLE
    linkedin_url: str | None = Field(default=None, max_length=300)
    portfolio_urls: list[str] = Field(default_factory=list, max_length=10)
    is_public: bool = True

    @field_validator("headline", "qualification", "city", "state")
    @classmethod
    def strip_required(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be blank.")
        return cleaned

    @field_validator("linkedin_url")
    @classmethod
    def validate_linkedin(cls, value: str | None) -> str | None:
        return _validate_http_url(value)

    @field_validator("portfolio_urls")
    @classmethod
    def validate_portfolios(cls, values: list[str]) -> list[str]:
        cleaned: list[str] = []
        for item in values:
            valid = _validate_http_url(item)
            if valid:
                cleaned.append(valid)
        return cleaned

    @field_validator("areas_of_expertise")
    @classmethod
    def clean_areas(cls, values: list[str]) -> list[str]:
        return [v.strip() for v in values if v and v.strip()][:20]


class ExpertSkillsUpdateRequest(BaseModel):
    skill_ids: list[uuid.UUID] = Field(default_factory=list, max_length=30)


class ExpertProfilePublicResponse(BaseModel):
    id: uuid.UUID
    slug: str
    full_name: str
    headline: str
    bio: str | None = None
    qualification: str
    current_organization: str | None = None
    years_experience: int
    areas_of_expertise: list[str]
    skills: list[SkillResponse]
    city: str
    state: str
    work_mode: str
    expected_fee: int | None = None
    fee_type: str
    availability_status: str
    linkedin_url: str | None = None
    portfolio_urls: list[str]
    is_public: bool
    verification_claims: list[VerificationClaimSummary]
    created_at: datetime
    updated_at: datetime


class ExpertProfilePrivateResponse(ExpertProfilePublicResponse):
    """Owner/admin view includes private fields (pin_code, document refs, contact email)."""

    user_id: uuid.UUID
    email: str
    pin_code: str | None = None
    avatar_document_id: uuid.UUID | None = None
    cv_document_id: uuid.UUID | None = None
