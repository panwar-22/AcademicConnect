import uuid
from datetime import datetime

from pydantic import BaseModel, EmailStr, Field, field_validator

from app.models.enums import OrgKind, OrgMemberRole
from app.schemas.auth import VerificationClaimSummary


class OrganizationCreateRequest(BaseModel):
    org_kind: OrgKind
    org_type: str = Field(min_length=2, max_length=64)
    name: str = Field(min_length=2, max_length=200)
    description: str | None = Field(default=None, max_length=4000)
    website: str | None = Field(default=None, max_length=300)
    official_email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=32)
    address: str | None = Field(default=None, max_length=500)
    city: str = Field(min_length=2, max_length=100)
    state: str = Field(min_length=2, max_length=100)
    pin_code: str | None = Field(default=None, max_length=12)
    contact_person_name: str | None = Field(default=None, max_length=150)
    contact_designation: str | None = Field(default=None, max_length=120)
    is_public: bool = True

    @field_validator("name", "org_type", "city", "state")
    @classmethod
    def strip_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be blank.")
        return cleaned

    @field_validator("website")
    @classmethod
    def validate_website(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        cleaned = value.strip()
        if not cleaned.startswith(("https://", "http://")):
            raise ValueError("Website URL must start with https:// or http://.")
        return cleaned


class OrganizationUpdateRequest(BaseModel):
    org_type: str | None = Field(default=None, min_length=2, max_length=64)
    name: str | None = Field(default=None, min_length=2, max_length=200)
    description: str | None = Field(default=None, max_length=4000)
    website: str | None = Field(default=None, max_length=300)
    official_email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=32)
    address: str | None = Field(default=None, max_length=500)
    city: str | None = Field(default=None, min_length=2, max_length=100)
    state: str | None = Field(default=None, min_length=2, max_length=100)
    pin_code: str | None = Field(default=None, max_length=12)
    contact_person_name: str | None = Field(default=None, max_length=150)
    contact_designation: str | None = Field(default=None, max_length=120)
    is_public: bool | None = None

    @field_validator("website")
    @classmethod
    def validate_website(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        cleaned = value.strip()
        if not cleaned.startswith(("https://", "http://")):
            raise ValueError("Website URL must start with https:// or http://.")
        return cleaned


class OrganizationMemberAddRequest(BaseModel):
    email: EmailStr
    member_role: OrgMemberRole = OrgMemberRole.MEMBER


class OrganizationMemberUpdateRequest(BaseModel):
    member_role: OrgMemberRole


class OrganizationMemberResponse(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    full_name: str
    email: str
    member_role: str
    status: str
    joined_at: datetime | None = None


class OrganizationPublicResponse(BaseModel):
    """Public profile masks official_email, phone, address, and contact person details."""

    id: uuid.UUID
    slug: str
    org_kind: str
    org_type: str
    name: str
    description: str | None = None
    website: str | None = None
    city: str
    state: str
    is_public: bool
    verification_claims: list[VerificationClaimSummary]
    created_at: datetime
    updated_at: datetime


class OrganizationPrivateResponse(OrganizationPublicResponse):
    official_email: str | None = None
    phone: str | None = None
    address: str | None = None
    pin_code: str | None = None
    logo_document_id: uuid.UUID | None = None
    contact_person_name: str | None = None
    contact_designation: str | None = None
    my_member_role: str | None = None
