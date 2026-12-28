import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class CategoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    slug: str
    description: str | None = None
    sort_order: int


class SkillResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    slug: str
    category_id: uuid.UUID | None = None


class SkillSuggestionCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=2, max_length=80)
    category_id: uuid.UUID | None = None

    @field_validator("name")
    @classmethod
    def validate_skill_name(cls, value: str) -> str:
        if any(ord(ch) < 32 or ord(ch) == 127 for ch in value):
            raise ValueError("Skill name cannot contain control characters.")
        cleaned = " ".join(value.split())
        if len(cleaned) < 2:
            raise ValueError("Skill name must be at least 2 characters.")
        if not any(ch.isalnum() for ch in cleaned):
            raise ValueError("Skill name must include letters or numbers.")
        return cleaned


class SkillSuggestionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    normalized_name: str
    slug: str
    category_id: uuid.UUID | None = None
    status: str
    is_active: bool
    suggested_by_user_id: uuid.UUID | None = None
    reviewed_by_user_id: uuid.UUID | None = None
    reviewed_at: datetime | None = None
    review_note: str | None = None
    created_at: datetime


class AdminSkillReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["APPROVED", "REJECTED"]
    category_id: uuid.UUID | None = None
    review_note: str | None = Field(default=None, max_length=500)
