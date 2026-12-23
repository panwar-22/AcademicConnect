import uuid
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models.enums import ApplicationStatus, ConnectionStatus, InvitationStatus


class ApplicationCreateRequest(BaseModel):
    proposal: str = Field(min_length=15, max_length=4000)
    proposed_fee: int | None = Field(default=None, ge=0, le=50_000_000)
    availability_confirmed: bool = True


class ApplicationStatusUpdateRequest(BaseModel):
    status: ApplicationStatus


class ApplicationResponse(BaseModel):
    id: uuid.UUID
    requirement_id: uuid.UUID
    requirement_title: str
    organization_name: str
    expert_profile_id: uuid.UUID
    expert_slug: str
    expert_name: str
    attempt_number: int
    previous_application_id: uuid.UUID | None = None
    proposal: str
    proposed_fee: int | None = None
    availability_confirmed: bool
    status: str
    status_changed_at: datetime
    withdrawn_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class InvitationCreateRequest(BaseModel):
    organization_id: uuid.UUID
    expert_profile_id: uuid.UUID
    requirement_id: uuid.UUID | None = None
    message: str = Field(min_length=10, max_length=3000)
    proposed_budget: int | None = Field(default=None, ge=0, le=50_000_000)
    proposed_start_date: date | None = None
    proposed_end_date: date | None = None

    @model_validator(mode="after")
    def validate_dates(self) -> "InvitationCreateRequest":
        if (
            self.proposed_start_date is not None
            and self.proposed_end_date is not None
            and self.proposed_end_date < self.proposed_start_date
        ):
            raise ValueError("proposed_end_date must be on or after proposed_start_date.")
        return self


class InvitationRespondRequest(BaseModel):
    status: InvitationStatus


class InvitationResponse(BaseModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    organization_name: str
    expert_profile_id: uuid.UUID
    expert_slug: str
    expert_name: str
    requirement_id: uuid.UUID | None = None
    requirement_title: str | None = None
    message: str
    proposed_budget: int | None = None
    proposed_start_date: date | None = None
    proposed_end_date: date | None = None
    status: str
    responded_at: datetime | None = None
    created_at: datetime


class ConnectionCreateRequest(BaseModel):
    recipient_user_id: uuid.UUID
    note: str | None = Field(default=None, max_length=500)


class ConnectionRespondRequest(BaseModel):
    status: ConnectionStatus


class ConnectionResponse(BaseModel):
    id: uuid.UUID
    requester_user_id: uuid.UUID
    recipient_user_id: uuid.UUID
    peer_user_id: uuid.UUID
    peer_name: str
    # Contact email is strictly None until status == 'ACCEPTED'.
    peer_email: str | None = None
    status: str
    note: str | None = None
    direction: str  # "SENT" | "RECEIVED"
    responded_at: datetime | None = None
    created_at: datetime


class NotificationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    notification_type: str
    title: str
    body: str
    entity_type: str | None = None
    entity_id: uuid.UUID | None = None
    is_read: bool
    read_at: datetime | None = None
    created_at: datetime


class NotificationListResponse(BaseModel):
    items: list[NotificationResponse]
    unread_count: int
